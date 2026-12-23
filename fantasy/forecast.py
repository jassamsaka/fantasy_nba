"""NBA game forecasts: score, winner and every player's box score.

Each game is forecast only from what was known before its day, so past games are an honest test.
A forecast is built bottom up:
  1. who plays: the day's injury status and how often he played his team's recent games;
  2. minutes: recent games count most; an absent player's minutes go to his teammates (240 per team);
  3. per-minute production: recent form, pulled toward last season (or his position) while games are few;
  4. opponent: what that team has been giving up in every stat;
  5. schedule: regulars play about 3% less on a back-to-back and 2% more after three days off, and 9% less
     in the first game after two weeks out; the team pays for back-to-backs and crowded weeks too;
  6. team strength: ratings from every score so far, corrected for who is missing today.
Every constant was measured on the full 2025-26 season, never on the games it is judged by here.
"""
from dataclasses import dataclass
from math import erf, exp, lgamma, log, sqrt

import numpy as np
import pandas as pd

from .config import RAW_STATS

K = {s: i for i, s in enumerate(RAW_STATS)}
PTS, MIN = K["PTS"], K["MIN"]
TEAM_MINUTES, MAX_MINUTES = 240.0, 38.0
VOLUME = [K[s] for s in ("PTS", "3PM", "FGM", "FGA", "FTM", "FTA")]  # these move together with the score
# Hollinger's game score: one number for a box score, used to value who is missing
GAME_SCORE = np.zeros(len(RAW_STATS))
for _s, _v in dict(PTS=1, FGM=0.4, FGA=-0.7, FTA=-0.4, FTM=0.4, REB=0.45, STL=1, AST=0.7, BLK=0.7, TO=-1).items():
    GAME_SCORE[K[_s]] = _v


@dataclass
class Params:
    minutes_decay: float = 0.85     # weight of each older game when estimating minutes
    rate_decay: float = 0.985       # same, for per-minute production
    prior_minutes: float = 120.0    # minutes of last season's (or the position's) rates mixed in
    team_decay: float = 0.98        # same, for team ratings and what opponents give up
    team_prior: float = 6.0         # league-average games mixed into every team rating
    allowed_prior: float = 8.0
    # points of winning margin
    rating: float = 1.10            # per point of rating difference
    lineup: float = 0.39            # per game-score point of a stronger or weaker lineup than usual
    home: float = 1.3
    b2b: float = -0.8               # played yesterday
    busy: float = -1.0              # per extra game in the last six days
    margin_sd: float = 14.2
    total_sd: float = 18.5
    day_to_day: float = 0.55        # chance that a day-to-day player plays
    days_out: float = 30.0          # half of the players listed out are back after this many days


# variance of a player's stat around its forecast: a * mean + b * mean^2
SPREAD = {"PTS": (3.28, -0.021), "REB": (1.04, 0.051), "AST": (1.01, 0.055), "STL": (1.17, 0.0),
          "BLK": (1.0, 0.151), "3PM": (1.0, 0.1), "TO": (1.0, 0.011)}


def normal_cdf(z: float) -> float:
    return 0.5 * (1 + erf(z / sqrt(2)))


def chance_over(stat: str, mean: float, line: float) -> float:
    """Chance that a player with this forecast finishes above the line (negative binomial)."""
    if mean <= 0:
        return 0.0
    a, b = SPREAD[stat]
    var = max(a * mean + b * mean ** 2, mean * 1.02)
    n = mean ** 2 / (var - mean)
    q = mean / (mean + n)
    return 1 - sum(exp(lgamma(k + n) - lgamma(n) - lgamma(k + 1) + n * log(1 - q) + k * log(q))
                   for k in range(int(line) + 1))


def likely_range(stat: str, mean: float) -> tuple[int, int]:
    """The middle 80%: he finishes below or above it about one time in ten each."""
    low = high = 0
    while chance_over(stat, mean, low) > 0.9:
        low += 1
    while chance_over(stat, mean, high) > 0.1:
        high += 1
    return low, high


class Forecaster:
    """Walks through the season day by day; `run` returns (games, players) forecasts."""

    def __init__(self, games, logs, players, status=None, params=None):
        """games: game_id, period, home, away. logs: player_id, game_id, team, period, RAW_STATS.
        players: player_id, position, team, prev_<stat> per game (last season, may be NaN).
        status: {period: DataFrame(player_id index; injury_status, team)} as known that morning."""
        self.p = params or Params()
        self.games = games.sort_values(["period", "game_id"]).reset_index(drop=True)
        self.status = status or {}
        ids = pd.Index(sorted(set(players["player_id"]) | set(logs["player_id"])))
        self.ids, n = ids, len(ids)
        info = players.drop_duplicates("player_id").set_index("player_id").reindex(ids)
        self.pos = info["position"].fillna(0).astype(int).to_numpy()
        self.home_team = info["team"].fillna(0).astype(int).to_numpy()
        logs = logs[logs["MIN"] > 0]
        self.days = {int(d): g for d, g in logs.groupby("period")}
        self.last_day = max(self.days, default=0)
        # last season's rates
        prev = np.stack([info.get(f"prev_{s}", pd.Series(np.nan, ids)).to_numpy(float) for s in RAW_STATS], 1)
        self.prev_min = np.where(prev[:, MIN] > 0, prev[:, MIN], np.nan)
        known = self.prev_min > 8
        league = np.nansum(prev[known], 0) / np.nansum(prev[known, MIN]) if known.any() else None
        if league is None:
            league = logs[RAW_STATS].sum().to_numpy(float) / logs["MIN"].sum()
        self.prior = np.tile(league, (n, 1))
        for q in range(1, 6):
            rows = known & (self.pos == q)
            if rows.sum() > 10:
                self.prior[self.pos == q] = prev[rows].sum(0) / prev[rows, MIN].sum()
        self.prior[:, [PTS, K["FGM"], K["AST"]]] *= 0.92  # newcomers start a little below their position
        self.prior[known] = prev[known] / prev[known, MIN][:, None]
        self.prior[:, MIN] = 1
        # state
        self.w, self.m = np.zeros(n), np.zeros(n)            # decayed games, minutes
        self.S, self.SM = np.zeros((n, len(RAW_STATS))), np.zeros(n)  # decayed totals, minutes
        self.share, self.team = np.full(n, np.nan), self.home_team.copy()
        self.last = np.full(n, -99)
        self.gp = np.zeros(n, int)
        self.allowed = np.zeros((31, len(RAW_STATS)))
        self.allowed_w = np.zeros(31)
        self.league = np.zeros(len(RAW_STATS))
        self.league_w = 0.0
        self.level = np.ones((2, len(RAW_STATS))) * 1e-9   # actual and forecast team totals so far
        self.level += 3 * league * TEAM_MINUTES
        self.waiting = {}                                    # today's forecast totals, until the scores are in
        self.lineups = {t: [] for t in range(1, 31)}         # minutes actually played, per game
        self.results = []                                    # home, away, home pts, away pts, period
        self.team_days = {t: sorted(self.games.loc[(self.games["home"] == t) | (self.games["away"] == t),
                                                   "period"]) for t in range(1, 31)}

    # ------------------------------------------------------------ learning
    def learn(self, day):
        g = self.days.get(day)
        if g is None:
            return
        p, idx = self.p, self.ids.get_indexer(g["player_id"])
        x = g[RAW_STATS].to_numpy(float)
        self.w[idx] = self.w[idx] * p.minutes_decay + 1
        self.m[idx] = self.m[idx] * p.minutes_decay + x[:, MIN]
        self.S[idx] = self.S[idx] * p.rate_decay + x
        self.SM[idx] = self.SM[idx] * p.rate_decay + x[:, MIN]
        self.team[idx] = g["team"].to_numpy()
        self.last[idx], self.gp[idx] = day, self.gp[idx] + 1
        played = np.zeros(len(self.ids), bool)
        played[idx] = True
        for t, at in g.groupby("team").indices.items():
            self.lineups[t].append((idx[at], x[at, MIN]))
        box = g.groupby(["game_id", "team"])[RAW_STATS].sum()
        for r in self.games[self.games["period"] == day].itertuples():
            if (r.game_id, r.home) not in box.index or (r.game_id, r.away) not in box.index:
                continue
            h, a = box.loc[(r.game_id, r.home)].to_numpy(float), box.loc[(r.game_id, r.away)].to_numpy(float)
            for t, real in ((r.home, h), (r.away, a)):
                if (r.game_id, t) in self.waiting:
                    self.level = self.level * 0.995 + np.stack([real, self.waiting.pop((r.game_id, t))])
            self.results.append((r.home, r.away, h[PTS], a[PTS], day))
            for d, o in ((r.home, a), (r.away, h)):
                self.allowed[d] = self.allowed[d] * p.team_decay + o
                self.allowed_w[d] = self.allowed_w[d] * p.team_decay + 1
                self.league, self.league_w = self.league + o, self.league_w + 1
            for t in (r.home, r.away):
                own = self.team == t
                old = np.where(np.isnan(self.share), played, self.share)
                self.share = np.where(own, 0.75 * old + 0.25 * played, self.share)

    def ratings(self, day):
        """Points each team scores / allows above average (home court removed), from all results so far."""
        if not self.results:
            return np.zeros(31), np.zeros(31), 113.0
        r = np.array(self.results, float)
        h, a = r[:, 0].astype(int), r[:, 1].astype(int)
        w = np.tile(self.p.team_decay ** ((day - r[:, 4]) / 2), 2)
        home = self.p.home
        y = np.concatenate([r[:, 2] - home / 2, r[:, 3] + home / 2])
        mean = (np.average(y, weights=w) * w.sum() + 113.0 * 20) / (w.sum() + 20)
        n = len(r)
        X = np.zeros((2 * n, 62))
        i = np.arange(n)
        X[i, h], X[i, 31 + a], X[n + i, a], X[n + i, 31 + h] = 1, 1, 1, 1
        A = X.T @ (X * w[:, None]) + np.eye(62) * self.p.team_prior
        b = np.linalg.solve(A, X.T @ (w * (y - mean)))
        return b[:31], b[31:], mean

    # ------------------------------------------------------------ forecasting
    def schedule_facts(self, team, day):
        """Days off before the game, and how crowded the team's last six days were."""
        before = [d for d in self.team_days[team] if d < day]
        rest = day - before[-1] - 1 if before else 7
        return {"rest": rest, "b2b": rest == 0, "rested": rest >= 3 and bool(before),
                "busy": sum(d >= day - 6 for d in before) - 2.5}  # games in the last 6 days, 2.5 is usual

    def chance_to_play(self, day):
        """Chance that each player appears, given the injury status known for that day."""
        known = [d for d in self.status if d <= day]
        share = np.nan_to_num(self.share, nan=0.0)
        fit = self.m / np.maximum(self.w, 1e-9)
        regular = np.clip((fit - 8) / 14, 0, 1)  # 0: end of the bench, 1: plays whenever he is healthy
        healthy = regular * 0.97 + (1 - regular) * (0.12 + 0.72 * share)
        healthy = np.where(self.gp > 0, healthy, np.where(np.nan_to_num(self.prev_min) >= 20, 0.87, 0.1))
        if not known:
            return healthy
        st = self.status[max(known)]["injury_status"].reindex(self.ids)
        ahead = max(0, day - max(known))
        # no return dates are published: the chance that an absent player is back grows with time
        back = 1 - 0.5 ** (ahead / self.p.days_out)
        return np.select([st == "ACTIVE", st == "DAY_TO_DAY", st.isna()],
                         [healthy, healthy * (self.p.day_to_day + (1 - self.p.day_to_day) * (1 - 0.5 ** (ahead / 4))),
                          0.75 * share], default=healthy * back)

    def missing_value(self, team, rows, exp, value):
        """How much better (+) or worse (-) today's expected lineup is than the ones behind the team's rating."""
        past = self.lineups[team]
        if not past:
            return 0.0
        w = self.p.team_decay ** np.arange(len(past))[::-1]
        usual = np.array([value[i] @ m * TEAM_MINUTES / m.sum() for i, m in past])
        return float(value[rows] @ exp - np.average(usual, weights=w))

    def condition(self, day, facts):
        """Share of his usual minutes that each player's rest and recent absence leave him (by team)."""
        regular = np.clip((self.m / np.maximum(self.w, 1e-9) - 8) / 14, 0, 1)
        gap = day - self.last
        tired, fresh = -0.03 * regular * (gap == 1), 0.02 * regular
        back = np.where((self.gp > 0) & (gap >= 12), -0.09, 0.0)
        return {t: 1 + tired + back + (fresh if f["rested"] else 0) for t, f in facts.items()}

    def lineup(self, team, chance, condition):
        """Player rows of a team with the minutes they get if they play and on average."""
        rows = np.flatnonzero((self.team == team) & (chance > 0.02))
        seen = self.w[rows]
        prev = np.nan_to_num(self.prev_min[rows], nan=12.0)
        mins = (self.m[rows] + 1.5 * prev) / (seen + 1.5) * condition[rows]
        exp = mins * chance[rows]
        if exp.sum() <= 0:
            return rows, mins, exp
        scale = np.ones(len(rows))
        for _ in range(6):  # hand out (or take back) minutes until the team has 240, nobody above the cap
            f = TEAM_MINUTES / (exp * scale).sum()
            scale = np.minimum(scale * f, np.maximum(MAX_MINUTES / mins, 1))
        return rows, mins * scale, exp * scale

    def forecast_day(self, day):
        games = self.games[self.games["period"] == day]
        if games.empty:
            return [], []
        p = self.p
        off, dfn, mean = self.ratings(day)
        chance = self.chance_to_play(day)
        rates = (self.S + p.prior_minutes * self.prior) / (self.SM + p.prior_minutes)[:, None]
        st = self.status_teams(day)
        value = rates @ GAME_SCORE
        league = self.league / self.league_w if self.league_w else None
        g_out, p_out = [], []
        for r in games.itertuples():
            facts = {t: self.schedule_facts(t, day) for t in (r.home, r.away)}
            fit = self.condition(day, facts)
            side = {}
            for t, o in ((r.home, r.away), (r.away, r.home)):
                rows, mins, exp = self.lineup(t, chance if st is None else np.where(st == 0, 0, chance), fit[t])
                box = rates[rows] * exp[:, None]
                if league is not None:
                    ratio = (self.allowed[o] + p.allowed_prior * league) / (
                        (self.allowed_w[o] + p.allowed_prior) * league)
                    ratio[MIN] = 1
                    box = box * ratio
                self.waiting[(r.game_id, t)] = box.sum(0)
                level = self.level[0] / self.level[1]
                level[MIN] = 1
                box = box * level
                side[t] = dict(rows=rows, box=box, points=box[:, PTS].sum(), rating=mean + off[t] + dfn[o],
                               net=off[t] - dfn[t], lineup=self.missing_value(t, rows, exp, value))
            h, a = side[r.home], side[r.away]
            why = {"strength": p.rating * (h["net"] - a["net"]), "lineup": p.lineup * (h["lineup"] - a["lineup"]),
                   "home": p.home, "b2b": p.b2b * (float(facts[r.home]["b2b"]) - float(facts[r.away]["b2b"])),
                   "busy": p.busy * (facts[r.home]["busy"] - facts[r.away]["busy"])}
            margin = sum(why.values())
            total = (h["points"] + a["points"] + h["rating"] + a["rating"]) / 2
            row = {"game_id": r.game_id, "period": day, "home": r.home, "away": r.away, "margin": margin,
                   "total": total, "home_win": normal_cdf(margin / p.margin_sd),
                   **{f"why_{k}": v for k, v in why.items()}}
            for tag, t, pts in (("home", r.home, (total + margin) / 2), ("away", r.away, (total - margin) / 2)):
                box = side[t]["box"].copy()
                box[:, VOLUME] *= pts / max(box[:, PTS].sum(), 1)
                row |= {f"{tag}_{k}": v for k, v in zip(RAW_STATS, box.sum(0))}
                row |= {f"{tag}_rest": facts[t]["rest"], f"{tag}_recent": int(facts[t]["busy"] + 2.5)}
                for j, i in enumerate(side[t]["rows"]):
                    p_out.append((r.game_id, day, t, self.ids[i], chance[i], *(box[j] / chance[i])))
            g_out.append(row)
        return g_out, p_out

    def status_teams(self, day):
        """Move players to the team listed that day (trades, signings); returns today's team ids."""
        known = [d for d in self.status if d <= day]
        if not known:
            return None
        listed = self.status[max(known)]["team"].reindex(self.ids)
        self.team = np.where(listed.notna(), listed.fillna(0), self.team).astype(int)
        return self.team

    def run(self, periods=None):
        wanted = set(self.games["period"]) if periods is None else set(periods)
        g_all, p_all = [], []
        for day in range(1, max(wanted) + 1):
            if day in wanted or day <= self.last_day:  # every past day: the level correction learns from it
                self.status_teams(day)
                g, p = self.forecast_day(day)
                if day in wanted:
                    g_all += g
                    p_all += p
            self.learn(day)
        cols = ["game_id", "period", "team", "player_id", "chance", *RAW_STATS]
        return pd.DataFrame(g_all), pd.DataFrame(p_all, columns=cols)


def season_forecast(snap: dict, status: dict, periods=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Forecasts for the season's games from a loaded snapshot and `store.injury_history`."""
    pool, everyone = snap["players"], snap["nba_players"]
    players = pd.concat([everyone, pool[~pool["player_id"].isin(everyone["player_id"])]], ignore_index=True)
    prev = [c for c in pool if c.startswith("prev_")]
    players = players[["player_id", "position", "pro_team_id"]].merge(pool[["player_id", *prev]], "left", "player_id")
    logs = snap["nba_game_logs"]
    logs = logs[logs["season"] == snap["meta"]["season"]].rename(columns={"scoring_period": "period"})
    return Forecaster(snap["nba_games"], logs, players.rename(columns={"pro_team_id": "team"}), status).run(periods)


def results(snap: dict) -> pd.DataFrame:
    """Real team box scores: one row per (game_id, team)."""
    logs = snap["nba_game_logs"]
    return logs[logs["season"] == snap["meta"]["season"]].groupby(["game_id", "team"])[RAW_STATS].sum()


def record(games: pd.DataFrame, box: pd.DataFrame) -> pd.DataFrame:
    """Forecasts of finished games with the real points and whether the winner was right."""
    pts = box["PTS"]
    done = games[[(g, h) in pts.index and (g, a) in pts.index
                  for g, h, a in zip(games["game_id"], games["home"], games["away"])]].copy()
    done["home_real"] = [pts[(g, h)] for g, h in zip(done["game_id"], done["home"])]
    done["away_real"] = [pts[(g, a)] for g, a in zip(done["game_id"], done["away"])]
    done["right"] = (done["home_win"] >= 0.5) == (done["home_real"] > done["away_real"])
    return done
