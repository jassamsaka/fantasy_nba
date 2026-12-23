"""Every player who has played in the NBA this season, with his averages or totals in the nine categories."""
import pandas as pd

from .config import CATEGORIES, RAW_STATS
from .projection import player_values

SEASON_COLUMNS = ["player_id", "name", "pro_team_id", "pro_team", "position", "injury_status", "season_gp",
                  *[f"season_{s}" for s in RAW_STATS]]


def played_this_season(players: pd.DataFrame) -> pd.DataFrame:
    """Players on an NBA team with at least one game this season (season columns only, for storage)."""
    active = players[(players["season_gp"].fillna(0) > 0) & (players["pro_team_id"] > 0)]
    return active.reindex(columns=SEASON_COLUMNS).reset_index(drop=True)


def stats_table(players: pd.DataFrame, cats: list[str], totals: bool = False, min_games: int = 1) -> pd.DataFrame:
    """One row per player: name, pro_team, injury_status, overall rank, GP, MIN and the categories, best first.

    Counting stats are per game, or season totals. Percentages are makes / attempts either way, in
    percent (47.5), and empty for a player without an attempt. Players below `min_games` get no rank.
    """
    d = played_this_season(players)
    times = d["season_gp"] if totals else 1
    out = d[["player_id", "name", "pro_team", "injury_status"]].copy()
    out["GP"] = d["season_gp"].astype(int)
    out["MIN"] = d["season_MIN"] * times
    # overall rank: how far above or below a regular he is, added up over the categories
    rates = pd.DataFrame({s: d[f"season_{s}"] * times for s in RAW_STATS})
    ids = [i for i, c in CATEGORIES.items() if c["name"] in cats]
    value = player_values(rates, ids)
    out["rank"] = value.where(d["season_gp"] >= min_games).rank(ascending=False, method="first").astype("Int64")
    out["value"] = value
    ratios = {c["name"]: c["ratio"] for c in CATEGORIES.values() if "ratio" in c}
    for c in cats:
        if c in ratios:
            made, att = (d[f"season_{s}"] for s in ratios[c])
            out[c] = 100 * made / att.where(att > 0)
        else:
            out[c] = d[f"season_{c}"] * times
    if totals:
        whole = ["MIN", *[c for c in cats if c not in ratios]]
        out[whole] = out[whole].round()
    out = out.sort_values(["rank", "value"], ascending=[True, False], na_position="last", ignore_index=True)
    return out.drop(columns="value")


def week_players(players: pd.DataFrame, logs: pd.DataFrame, season: int, days: list[int]) -> pd.DataFrame:
    """`players` with the season columns replaced by the given days' games, ready for `stats_table`."""
    logs = logs[(logs["season"] == season) & logs["scoring_period"].isin(days)]
    games = logs.groupby("player_id")
    week = games[RAW_STATS].mean().add_prefix("season_")
    week["season_gp"] = games.size()
    return players.drop(columns=week.columns).merge(week.reset_index(), on="player_id")


def team_stars(players: pd.DataFrame, rosters: pd.DataFrame, cats: list[str]) -> dict[int, int]:
    """team_id -> its best-ranked player who isn't out: the face of the team."""
    rank = stats_table(players, cats).set_index("player_id")["rank"].dropna().astype(float)
    r = rosters[rosters["player_id"].isin(rank.index)].copy()
    r["rank"] = r["player_id"].map(rank) + 1000 * r["player_id"].isin(players.loc[players["injury_status"] == "OUT", "player_id"])
    return {int(t): int(g.loc[g["rank"].idxmin(), "player_id"]) for t, g in r.groupby("team_id")}
