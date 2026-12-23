"""Who gains when a player is out: his minutes handed to teammates, and what they do with them.

1. Every team game this season is compared with each player's usual minutes. The minutes of whoever was missing go to
   the teammates in proportion to their usual minutes and their room to play more, mostly at a nearby position.
2. Where a teammate really got more or less than that in the games the player missed, the estimate moves toward what
   happened, more so the more games there are.
3. Teammates also do a little more per minute without a player who has the ball a lot (`BOOST`).
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import RAW_STATS

# more per minute for the teammates, per share of the team's shots and turnovers that is missing (measured on 2026-27
# games; rebounds, steals and blocks per minute don't change)
BOOST = {"PTS": 0.38, "AST": 0.38, "TO": 0.36, "3PM": 0.17}
RATE_PRIOR = 100.0  # minutes of his position's average mixed into each player's production

TEAM_MINUTES = 240.0


@dataclass
class Params:
    decay: float = 0.95      # weight of each older game in the usual minutes
    near: float = 0.5        # how strongly minutes stay at the same position (per position away)
    cap: float = 38.0        # nobody is given more than this
    room: float = 1.0        # how much the room left under the cap matters
    star: float = 4.0        # how safe the longest minutes are when everyone is fit (lower: safer)
    trim: float = 0.3        # 1: everyone gives up minutes in proportion, 0: the end of the bench gives up most
    keep: float = 4.0        # games it takes to trust what really happened half way
    known: float = 1.0       # games' worth of a small role mixed into everyone's usual minutes


class TeamMinutes:
    """One NBA team's minutes. y: games x players (nan = not available), other: minutes of players since gone."""

    def __init__(self, players, pos, y, other, params=None):
        self.p, self.players = params or Params(), list(players)
        self.pos, self.y, self.other = np.asarray(pos, float), np.asarray(y, float), np.asarray(other, float)
        n = len(self.y)
        self.w = self.p.decay ** np.arange(n)[::-1]
        self.on = ~np.isnan(self.y)
        y0, w = np.nan_to_num(self.y), self.w[:, None] * self.on
        self.base = self.full((w * y0).sum(0) / (w.sum(0) + self.p.known))
        played = self.y > 0
        for _ in range(4):  # usual minutes = what he plays once extra minutes for missing teammates are taken off
            gain = np.array([self.hand_out(~played[g], self.other[g]) for g in range(n)]).reshape(n, -1)
            fit = np.maximum(y0 - gain, 0)
            self.base = self.full(0.5 * self.base + 0.5 * (w * fit).sum(0) / (w.sum(0) + self.p.known))
        self.gone = ~played & (self.base >= 8)
        self.rest = np.where(self.on, y0 - self.base - np.array([self.hand_out(~played[g], self.other[g]) for g in range(n)]).reshape(n, -1), 0)

    def full(self, m):
        """Brought to the 240 minutes of a game. The bench gives and takes more than those who play nearly all game."""
        m = np.clip(m, 0, self.p.cap)
        for _ in range(12):
            gap = TEAM_MINUTES - m.sum()
            want = np.where(m > 0, m ** self.p.trim * (1 - m / (self.p.cap + self.p.star)), 0)
            if abs(gap) < 0.05 or want.sum() <= 0:
                break
            m = np.clip(m + gap * want / want.sum(), 0, self.p.cap)
        return m

    def hand_out(self, out, other=0.0):
        """Extra minutes for each player when the players in `out` (mask) don't play."""
        p, b = self.p, self.base
        room = np.clip(p.cap - b, 0, None)
        want = np.where(out, 0, b * (room / p.cap) ** p.room)
        gain = np.zeros(len(b))
        missing = [(self.pos[x], b[x]) for x in np.flatnonzero(out) if b[x] >= 1]
        spare = TEAM_MINUTES - b.sum() - other  # taken by players who have left since
        for at, minutes in [*missing, (None, spare)]:
            k = want * (1 if at is None else np.exp(-p.near * np.abs(self.pos - at)))
            if k.sum() > 0:
                gain += minutes * k / k.sum()
        for _ in range(4):  # what doesn't fit under the cap goes to the others
            over = np.clip(gain - room, 0, None)
            if over.sum() < 0.01:
                break
            gain -= over
            k = np.where(gain < room - 0.01, want, 0)
            if k.sum() > 0:
                gain += over.sum() * k / k.sum()
        return np.where(out, -b, np.maximum(gain, -b))

    def minutes(self, out):
        """Expected minutes per player when the players in `out` (mask) are missing and everyone else is fit."""
        m = self.base + self.hand_out(out)
        for x in np.flatnonzero(out & (self.base >= 8)):
            games = self.gone[:, x]
            # a game with several players missing says less about each of them
            share = np.where(games, self.base[x] / np.maximum((self.gone * self.base).sum(1), 1e-9), 0)[:, None] * self.on
            m = m + (share * self.rest).sum(0) / (share.sum(0) + self.p.keep)
        return self.full(np.where(out, 0, np.clip(m, 0, self.p.cap)))

    def rotation(self, out, extra=0):
        """`out` plus the fit players a coach would leave on the bench: as many play as in a usual game."""
        size = int(round((self.y > 0).sum(1).mean() + (self.other > 0).mean()))
        fit = np.flatnonzero(~out)
        bench = fit[np.argsort(-self.base[fit])][size + extra:]
        return out | np.isin(np.arange(len(out)), bench)

    def missed(self, x):
        return int(self.gone[:, x].sum())


def team_logs(snap: dict, status: dict, team: int, before: int | None = None):
    """(players, positions, y, other) for `TeamMinutes`: the players listed on the team now (or on day `before`)."""
    logs = snap["nba_game_logs"]
    logs = logs[(logs["season"] == snap["meta"]["season"]) & (logs["MIN"] > 0)]
    days = sorted(d for d in status if before is None or d <= before)
    listed = status[days[-1]]
    ids = list(listed.index[listed["team"] == team])
    logs = logs[(logs["team"] == team) & ((logs["scoring_period"] < before) if before else True)]
    ids = [i for i in ids if i in set(logs["player_id"])]
    grid = logs.pivot_table(index="scoring_period", columns="player_id", values="MIN", aggfunc="sum")
    y = grid.reindex(columns=ids).to_numpy(float).copy()
    # someone who always plays a lot and suddenly doesn't was rested or hurt late, whatever the morning's list said
    often = grid.reindex(columns=ids).mean().to_numpy() >= 15
    for r, d in enumerate(grid.index):
        known = [k for k in days if k <= d]
        if known:  # listed as fit on this team but not used: zero minutes, not missing
            s = status[known[-1]].reindex(ids)
            fit = ((s["injury_status"] == "ACTIVE") & (s["team"] == team)).to_numpy()
            y[r, fit & ~often & np.isnan(y[r])] = 0
    other = grid.drop(columns=[i for i in ids if i in grid]).sum(axis=1).to_numpy()
    pos = snap["nba_players"].drop_duplicates("player_id").set_index("player_id")["position"].reindex(ids).fillna(3)
    return ids, pos.to_numpy(), y, other


class Absences:
    """Every NBA team's minutes, and what teammates do when a player is out."""

    def __init__(self, snap: dict, status: dict, params: Params | None = None):
        self.teams, self.at = [], {}
        for team in sorted(t for t in snap["nba_players"]["pro_team_id"].unique() if t):
            ids, pos, y, other = team_logs(snap, status, team)
            if len(y) >= 5:
                self.at |= {int(p): (len(self.teams), k) for k, p in enumerate(ids)}
                self.teams.append(TeamMinutes(ids, pos, y, other, params))
        logs = snap["nba_game_logs"]
        logs = logs[(logs["season"] == snap["meta"]["season"]) & (logs["MIN"] > 0)]
        total = logs.groupby("player_id")[RAW_STATS].sum()
        pos = snap["nba_players"].drop_duplicates("player_id").set_index("player_id")["position"].reindex(total.index).fillna(3)
        typical = total.groupby(pos).transform("sum")
        typical = typical.div(typical["MIN"], axis=0)
        self.rate = (total + RATE_PRIOR * typical).div(total["MIN"] + RATE_PRIOR, axis=0)

    def usual(self, player: int) -> float:
        """His minutes when everyone is fit; 0 for a player we know nothing about."""
        team, k = self.at.get(int(player), (None, None))
        if team is None:
            return 0.0
        t = self.teams[team]
        return float(t.minutes(t.rotation(np.zeros(len(t.players), bool), 1))[k])

    def missed(self, player: int) -> int:
        """Games his team played without him this season."""
        team, k = self.at[int(player)]
        return self.teams[team].missed(k)

    def without(self, hurt: list[int], member: int | None = None) -> pd.DataFrame:
        """Teammates' expected MIN and stats without the `hurt` players of one team, and the change (<stat>_gain).
        With nobody hurt, `member` (any player of the team) says which team."""
        t = self.teams[self.at[int(hurt[0] if hurt else member)][0]]
        after = np.isin(t.players, list(hurt))
        before = np.zeros_like(after)
        n = int(after.sum())
        size = max(n, 1)
        rate = self.rate.loc[t.players]
        load = t.base * (rate["FGA"] + 0.44 * rate["FTA"] + rate["TO"]).to_numpy()
        box = []
        for out, extra in ((before, size), (after, size - n)):  # the same teammates both times
            m, gone = t.minutes(t.rotation(out, extra)), (load * out).sum() / load.sum()
            box.append(pd.DataFrame({s: m if s == "MIN" else m * rate[s].to_numpy() * (1 + BOOST.get(s, 0) * gone) for s in RAW_STATS}))
        res = box[1].join((box[1] - box[0]).add_suffix("_gain"))
        res.insert(0, "player_id", t.players)
        return res[~after & (res["MIN"] >= 1)].reset_index(drop=True)
