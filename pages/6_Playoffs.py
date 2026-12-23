"""How many NBA games each player has in every week of the league's playoffs."""
import pandas as pd
import streamlit as st

from fantasy import injuries, store, ui
from fantasy.app_data import DATA_ROOT, injury_list, load, snapshot_version
from fantasy.config import CATEGORIES
from fantasy.contrib_view import ranked, sort_controls
from fantasy.nba_players import stats_table
from fantasy.playoffs import playoff_weeks, span, team_games
from fantasy.players import ordered_categories

ui.page("Playoffs", "Playoffs")

FREE_AGENTS, SHOWN = -1, 100

days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect`.")
    st.stop()
snap = load(days[-1], snapshot_version(days[-1]))
weeks = playoff_weeks(snap)
if snap["rosters"].empty or weeks.empty:
    st.info("This page needs a league with playoffs. Set LEAGUE_ID in the .env file and run `python -m fantasy.collect`.")
    st.stop()

games = team_games(snap, weeks)
columns = [c for c in games.columns if c != "total"]
teams = snap["teams"].set_index("team_id")["name"].to_dict()
me = snap["meta"].get("team_id")
players = pd.concat([snap["players"], snap["nba_players"]] if "nba_players" in snap else [snap["players"]]).drop_duplicates("player_id")
owner = snap["rosters"].set_index("player_id")["team_id"]

st.title("Playoffs")
st.markdown(f"How many games each player has in **{snap['meta'].get('league_name', 'your league')}**'s playoffs, "
            f"{weeks['first'].iloc[0]:%B} {weeks['first'].iloc[0].day} to {weeks['last'].iloc[-1]:%B} {weeks['last'].iloc[-1].day}.")
pick = st.selectbox("Team", [*sorted(teams, key=lambda t: t != me), FREE_AGENTS], width=320,
                    format_func=lambda t: "Free agents" if t == FREE_AGENTS else teams[t] + (" (you)" if t == me else ""))
if pick == FREE_AGENTS:
    free = stats_table(players[~players["player_id"].isin(owner.index)], ordered_categories(snap["meta"].get("category_ids") or list(CATEGORIES)))
    mine = players.set_index("player_id").loc[free[free["pro_team"] != "FA"]["player_id"].head(SHOWN)].reset_index()
else:
    mine = players[players["player_id"].isin(owner.index[owner == pick])]
mine = injuries.add_health(mine, injury_list()).merge(games, left_on="pro_team", right_index=True, how="left")
mine[["total", *columns]] = mine[["total", *columns]].fillna(0).astype(int)

rounds = []
for _, r in weeks.groupby("round"):
    names = [f"Week {w}" for w in r["week"]]
    rounds.append({"label": r["label"].iloc[0], "dates": span(r["first"].iloc[0], r["last"].iloc[-1]), "weeks": " and ".join(names) if len(names) < 3 else f"{names[0]} to {names[-1]}",
                   "games": None if pick == FREE_AGENTS else int(mine[names].sum().sum())})
st.html(ui.rounds_html(rounds))

by, high = sort_controls(columns, "playoffs", total="All weeks")
usual, spread = games.mean(), games.std()


def tone(c, v):
    """More or fewer games than most NBA teams have."""
    line = 0.5 if c != "total" else max(0.5, spread[c])
    return "hi" if v >= usual[c] + line else "lo" if v <= usual[c] - line else ""


rows = [{"star": int(r["player_id"]), "team": r["pro_team"], "name": r["name"], "me": False, "place": r["place"],
         "sub": r["pro_team"] + ("" if r["health"] == "Healthy" else f", {r['health'].lower()}"),
         "cells": {c: (str(r[c]), "", tone(c, r[c])) for c in ("total", *columns)}}
        for _, r in ranked(mine, by, high).iterrows()]
heads = [("total", "All"), *((f"Week {w.week}", f"Week {w.week}\n{span(w.first, w.last)}") for w in weeks.itertuples())]
st.html(ui.table_html(heads, rows, by, high, first="Player", label="Games in each playoff week"))
st.caption("Blue: more games than most NBA teams have that week. Orange: fewer. Games of the player's current NBA team, whether or not he is healthy. "
           + (f"The {SHOWN} best free agents by overall rank. " if pick == FREE_AGENTS else "")
           + "Rounds and weeks follow the league's ESPN settings.")
