"""Who wins the league: the rest of the season, the seeding and the playoff bracket, played out many times.

A playoff round is won by taking more of the nine categories than the opponent; how far the others are lost doesn't
matter. Seeds go by all categories won over the regular season, so the best seed isn't always the best playoff team.

Weekly totals come from `outlook.SeasonOutlook`. Two things are added, both measured by replaying weeks 2-9 of 2026-27
from the snapshots taken before them:
- a team drifts away from its forecast for good (injuries, pickups, form), not only from week to week;
- categories move together: a week with many points tends to have many threes, rebounds and turnovers too.
An injury today says little about March, so the chance that a hurt player is back grows with the days in between, more
slowly the longer he has been out (`returns`, measured on the injury lists and box scores of Oct-Dec 2026).
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .live import live_matchup
from .outlook import SeasonOutlook
from .trades import _phi

SIMS = 20000
DRIFT = 0.35            # variance of a team's lasting error, as a share of the variance of one week
# games missed so far (at most) -> how often he plays later compared with a healthy player, days until most of that is reached
OUT_RETURNS = [(1, 0.74, 7), (9, 0.63, 10), (999, 0.35, 10)]
DAY_TO_DAY = (0.67, 0.92, 7)    # share today, share later, days
PLAYOFF_TEAMS = 8       # for snapshots from before the league's own number was stored

# correlation of the errors in the replay, pulled 20% toward zero
ORDER = ["FG%", "FT%", "3PM", "REB", "AST", "STL", "BLK", "TO", "PTS"]
TOGETHER = np.array([
    [1.00, -.14, 0.21, 0.17, 0.05, 0.07, 0.07, 0.10, 0.33],
    [-.14, 1.00, -.04, -.08, 0.06, -.06, -.18, -.08, 0.00],
    [0.21, -.04, 1.00, 0.32, 0.30, 0.22, 0.25, 0.23, 0.62],
    [0.17, -.08, 0.32, 1.00, 0.38, 0.18, 0.27, 0.47, 0.47],
    [0.05, 0.06, 0.30, 0.38, 1.00, 0.18, 0.19, 0.38, 0.41],
    [0.07, -.06, 0.22, 0.18, 0.18, 1.00, 0.14, 0.08, 0.26],
    [0.07, -.18, 0.25, 0.27, 0.19, 0.14, 1.00, 0.12, 0.25],
    [0.10, -.08, 0.23, 0.47, 0.38, 0.08, 0.12, 1.00, 0.40],
    [0.33, 0.00, 0.62, 0.47, 0.41, 0.26, 0.25, 0.40, 1.00]])


def returns(status: str, missed: int, days: int) -> float:
    """Chance that a player with today's status plays `days` from now, compared with a healthy one."""
    if status in ("OUT", "SUSPENSION", "INJURY_RESERVE"):
        later, pace = next((later, pace) for most, later, pace in OUT_RETURNS if missed <= most)
        return later * (1 - np.exp(-days / pace))
    if status == "DAY_TO_DAY":
        today, later, pace = DAY_TO_DAY
        return later - (later - today) * np.exp(-days / pace)
    return 1.0


class LongOutlook(SeasonOutlook):
    """The season forecast with injuries that heal. `gone`: players out for the season."""

    def __init__(self, sim, weeks, gone=()):
        self.today, self.gone = sim.first_open_period(), set(gone)
        logs = sim.snap["game_logs"]
        logs = logs[(logs["season"] == sim.meta["season"]) & (logs["MIN"] > 0)]
        self.last_game = logs.groupby("player_id")["scoring_period"].max().to_dict()
        self.team_days = sim.pro.groupby("pro_team_id")["scoring_period"].unique().to_dict()
        self._games_missed = {}
        super().__init__(sim, weeks)

    def _missed(self, pid) -> int:
        if pid not in self._games_missed:
            self._games_missed[pid] = self._count_missed(pid)
        return self._games_missed[pid]

    def _count_missed(self, pid) -> int:
        days = np.asarray(self.team_days.get(self.sim.players.at[pid, "pro_team_id"], []))
        return int(((days > self.last_game.get(pid, 0)) & (days < self.today)).sum())

    def _plays(self, pid, day):
        if pid in self.gone:
            return 0.0
        status, back = self.status[pid]
        if back is not None and status != "ACTIVE":
            return super()._plays(pid, day)
        return 1.0 if status == "ACTIVE" else returns(status, self._missed(pid), day - self.today)


@dataclass
class TitleOdds:
    table: pd.DataFrame     # by team_id, best first: title, final, playoffs, round (chance to win one), seed (average)
    versus: dict            # (team, opponent) -> (chance to win a playoff round, {category: chance})
    playoff_teams: int


def bracket(n: int) -> list[int]:
    """Seeds (from 0) in bracket order: neighbours meet, and the best two can only meet in the final."""
    order = [0]
    while len(order) < n:
        order = [s for a in order for s in (a, 2 * len(order) - 1 - a)]
    return order


def title_odds(sim, snap: dict, gone=(), n_sims: int = SIMS, seed: int = 11) -> TitleOdds | None:
    """`gone`: players out for the season. None when there is no season left to play out."""
    meta = snap["meta"]
    periods = {int(w): d for w, d in meta["matchup_periods"].items() if d}
    regular = meta.get("regular_matchups") or sum(len(d) <= 7 for d in periods.values())
    games = snap["matchups"].drop_duplicates(["matchup_period", "team_id"])
    done = games[games["winner"] != "UNDECIDED"]
    current = meta.get("current_matchup_period")
    finished = set(done["matchup_period"].astype(int))
    ahead = [w for w in sorted(periods) if w not in finished and w != current and w > (current or 0)]
    rounds = [w for w in sorted(periods) if w > regular]
    if not rounds or set(rounds) <= finished:
        return None
    # the live week is also forecast in full, for playoff pairs ESPN hasn't published yet
    model = LongOutlook(sim, sorted({*ahead, *(w for w in rounds if w not in finished)}), gone)
    teams = model.teams
    at, n, cats = {t: i for i, t in enumerate(teams)}, len(teams), [c["name"] for c in model.cats]
    lower = np.array([bool(c.get("lower_is_better")) for c in model.cats])
    ratio = np.array(["ratio" in c for c in model.cats])
    pick = [ORDER.index(c) for c in cats]
    mix = np.linalg.cholesky(TOGETHER[np.ix_(pick, pick)]).T
    rng = np.random.default_rng(seed)
    dists = {t: model._dist(t, model.base[t]) for t in teams}
    drift = rng.standard_normal((n_sims, n, len(cats))) @ mix * np.sqrt(DRIFT)

    def totals(week):
        """Category totals of every team in one week: (sims, teams, categories), higher is better."""
        i = model.weeks.index(week)
        mu, sd = (np.stack([dists[t][k][i] for t in teams]) for k in (0, 1))
        noise = rng.standard_normal((n_sims, n, len(cats))) @ mix
        x = mu + sd * (noise + drift * np.sqrt(len(periods[week]) / 7))
        return np.where(ratio, x, np.round(np.maximum(x, 0))) * np.where(lower, -1, 1)

    live = {}

    def live_margin(a, b):
        """Categories team a wins minus those it loses in the matchup being played now."""
        if (a, b) not in live:
            p = live_matchup(sim, snap, a)["cats"].set_index("category")["p_win"][cats].to_numpy(float)
            z = rng.standard_normal((n_sims, len(cats))) @ mix * np.where(lower, -1, 1)
            m = np.where(_phi(z) > 1 - p, 1, -1)
            if not sim.periods_for(current):    # played but not closed by ESPN yet: a tie stays a tie
                m = np.where(p == 0.5, 0, m)
            live[a, b], live[b, a] = m.sum(1), -m.sum(1)
        return live[a, b]

    # ---------------------------------------------------- regular season
    points = np.zeros((n_sims, n))      # categories won, ties count half
    for g in done[done["matchup_period"] <= regular].itertuples():
        if g.team_id in at:
            points[:, at[g.team_id]] += g.cat_wins + g.cat_ties / 2
    for week in [w for w in sorted(periods) if w <= regular and w not in finished and (w == current or w in ahead)]:
        x = None if week == current else totals(week)
        for g in games[games["matchup_period"] == week].itertuples():
            if pd.isna(g.opponent_id) or g.team_id not in at or g.opponent_id not in at or g.team_id > g.opponent_id:
                continue
            a, b = int(g.team_id), int(g.opponent_id)
            margin = live_margin(a, b) if x is None else np.sign(x[:, at[a]] - x[:, at[b]]).sum(1)
            points[:, at[a]] += (len(cats) + margin) / 2
            points[:, at[b]] += (len(cats) - margin) / 2
    official = snap["teams"].set_index("team_id").get("playoff_seed")
    if set(range(1, regular + 1)) <= finished and official is not None and (official.reindex(teams) > 0).all():
        points = np.tile(-official.reindex(teams).to_numpy(float), (n_sims, 1))   # ESPN has settled the ties
    order = np.argsort(-(points + rng.random(points.shape) * 0.01), axis=1)
    seeds = np.argsort(order, axis=1)

    # ---------------------------------------------------------- playoffs
    size = min(int(meta.get("playoff_teams") or PLAYOFF_TEAMS), n)
    size = 2 ** int(np.log2(size))
    rounds = rounds[-int(np.log2(size)):]
    alive, rows, finalists = order[:, bracket(size)], np.arange(n_sims), None
    wins = {(int(g.matchup_period), int(g.team_id)): g.cat_wins - g.cat_losses for g in done.itertuples()}
    real = {(int(g.matchup_period), int(g.team_id)): int(g.opponent_id) for g in games.itertuples() if pd.notna(g.opponent_id)}
    met = np.zeros((n, n))
    met_cats = np.zeros((n, n, len(cats)))
    simulated = 0
    for week in rounds:
        x = None if week in finished else totals(week)
        if x is not None:
            simulated += 1
            for a in range(n):
                side = np.sign(x[:, a, None] - x)
                met_cats[a] += ((side + 1) / 2).mean(0)
                m = side.sum(2)
                met[a] += ((m > 0) + (m == 0) / 2).mean(0)
        if alive.shape[1] == 2:
            finalists = alive
        a, b = alive[:, ::2], alive[:, 1::2]
        margin = (np.zeros(a.shape) if x is None else
                  np.sign(x[rows[:, None], a] - x[rows[:, None], b]).sum(2))
        for (w, t), o in real.items():      # pairs ESPN has published: the real result, or the live score
            if w == week and t in at and o in at and (week in finished or week == current):
                here = (a == at[t]) & (b == at[o])
                if here.any():
                    m = np.full(n_sims, wins.get((w, t), 0)) if week in finished else live_margin(t, o)
                    margin = np.where(here, m[:, None], margin)
        better_seed = np.take_along_axis(seeds, a, 1) < np.take_along_axis(seeds, b, 1)
        alive = np.where((margin > 0) | ((margin == 0) & better_seed), a, b)    # a tie goes to the better seed

    share = lambda who: np.bincount(who.ravel(), minlength=n) / n_sims
    out = pd.DataFrame({"title": share(alive), "final": share(finalists), "playoffs": share(order[:, :size]),
                        "seed": seeds.mean(0) + 1}, index=pd.Index(teams, name="team_id"))
    met, met_cats = met / simulated, met_cats / simulated
    # against the teams likely to be there
    weight = np.tile(out["playoffs"].to_numpy(), (n, 1))
    np.fill_diagonal(weight, 0)
    out["round"] = (met * weight).sum(1) / weight.sum(1)
    versus = {(a, b): (float(met[at[a], at[b]]), dict(zip(cats, met_cats[at[a], at[b]].tolist())))
              for a in teams for b in teams if a != b}
    return TitleOdds(out.sort_values(["title", "round"], ascending=False), versus, size)
