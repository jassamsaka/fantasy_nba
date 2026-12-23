"""Halves and quarters of an NBA game, worked out from the forecast margin and total of the whole game.

Measured on the 1,231 games of 2025-26 with ESPN's quarter scores: how much of the expected margin and of the points
falls in each quarter, and how the surprises of the four quarters go together. Checked on the first 437 games of 2026-27
with forecasts made before each game.
"""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests

SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"

# The better team builds most of its lead early; starters rest in the fourth quarter when a game is decided.
MARGIN = np.array([0.329, 0.277, 0.221, 0.173])
POINTS = np.array([0.254, 0.249, 0.253, 0.239])  # the rest is overtime
# covariance of the four quarters' margins around their forecast: a big quarter is partly given back later
COV = np.array([[68.4, -6.8, -1.9, -5.2], [-6.8, 71.2, -4.6, -6.1], [-1.9, -4.6, 71.4, -10.3], [-5.2, -6.1, -10.3, 65.3]])
# the same for the points both teams score in each quarter
COV_POINTS = np.array([[71.2, 7.8, 4.7, 4.0], [7.8, 71.6, 3.9, 1.9], [4.7, 3.9, 75.3, 10.1], [4.0, 1.9, 10.1, 83.2]])
# spread around the forecast (margin, total points) for the whole game, the first half and the quarters
SD = {"game": (14.2, 18.5), "h1": (11.3, 12.3), "q1": (8.3, 8.4), "q2": (8.4, 8.5), "q3": (8.4, 8.7), "q4": (8.1, 9.1)}
OVERTIME_SD = 6.0

_half = np.random.default_rng(7).multivariate_normal(np.zeros(4), COV, 10000)
DRAWS = np.vstack([_half, -_half])  # mirrored, so that an even game comes out exactly even
_half = np.random.default_rng(9).multivariate_normal(np.zeros(4), COV_POINTS, 10000)
POINT_DRAWS = np.vstack([_half, -_half])
_ot = np.random.default_rng(8).normal(0, OVERTIME_SD, 10000)
OVERTIME = np.concatenate([_ot, -_ot])


def expected(margin: float, total: float) -> dict[str, list[float]]:
    """Part of the game -> [home margin, total points, spread of the margin, spread of the total]."""
    out = {"game": [margin, total, *SD["game"]], "h1": [margin * MARGIN[:2].sum(), total * POINTS[:2].sum(), *SD["h1"]]}
    for i in range(4):
        out[f"q{i + 1}"] = [margin * MARGIN[i], total * POINTS[i], *SD[f"q{i + 1}"]]
    return out


def together(margin: float) -> dict:
    """Chances that depend on several parts of the game at once.

    `double`: half-time leader / winner, first letter for the half (H home, D level, A away), second for the game.
    `sweep`: chance that the home and the away team win all four quarters."""
    q = np.rint(DRAWS + margin * MARGIN)
    half, end = q[:, :2].sum(1), q.sum(1)
    end = np.where(end == 0, np.where(OVERTIME + 0.1 * margin > 0, 1, -1), end)
    lead = np.sign(half)
    return {"double": {a + b: float(((lead == x) & (np.sign(end) == y)).mean())
                       for a, x in (("H", 1), ("D", 0), ("A", -1)) for b, y in (("H", 1), ("A", -1))},
            "sweep": [float((q > 0).all(1).mean()), float((q < 0).all(1).mean())]}


def quarters_ranked(total: float) -> dict[str, list[float]]:
    """Chance that each quarter has the most and the fewest points; the fifth number is a tie for that place."""
    t = np.rint(POINT_DRAWS + total * POINTS)
    out = {}
    for name, best in (("most", t.max(1)), ("fewest", t.min(1))):
        hit = t == best[:, None]
        alone = hit.sum(1) == 1
        out[name] = [*(float((hit[:, i] & alone).mean()) for i in range(4)), float((~alone).mean())]
    return out


def quarter_scores(starts) -> dict[int, list[list[int]]]:
    """Real [away, home] points by quarter of the finished games in these months; a month that can't be read is left out."""
    def month(m):
        try:
            r = requests.get(SCOREBOARD, params={"dates": m, "limit": 1000}, headers={"User-Agent": "fantasy-nba-sim/0.1"}, timeout=40)
            r.raise_for_status()
            out = {}
            for e in r.json().get("events", []):
                side = {c["homeAway"]: [int(q["value"]) for q in c.get("linescores", [])] for c in e["competitions"][0]["competitors"]}
                if e["status"]["type"]["completed"] and min(map(len, side.values())) >= 4:
                    out[int(e["id"])] = [side["away"], side["home"]]
            return out
        except (requests.RequestException, ValueError, KeyError):
            return {}
    with ThreadPoolExecutor(3) as pool:
        return {k: v for d in pool.map(month, sorted({f"{x:%Y%m}" for x in starts})) for k, v in d.items()}
