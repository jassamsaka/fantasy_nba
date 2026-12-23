"""NBA games in every week of the league's playoffs, per player and NBA team, and who gains when a player is hurt."""
import pandas as pd
import streamlit as st

from fantasy import injuries, store, ui
from fantasy.absence import Absences
from fantasy.app_data import DATA_ROOT, injury_list, load, snapshot_version
from fantasy.config import CATEGORIES, PRO_TEAMS, TEAM_NAMES
from fantasy.contrib_view import ranked, sort_controls
from fantasy.home_view import join
from fantasy.nba_players import stats_table
from fantasy.playoffs import playoff_weeks, span, team_games
from fantasy.players import ordered_categories

ui.page("Playoffs", "Playoffs")

FREE_AGENTS, EVERYONE = -1, -2
CODES = {code: i for i, code in PRO_TEAMS.items()}
STATS = ["PTS", "REB", "AST", "STL", "BLK", "3PM", "TO"]

days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect`.")
    st.stop()
day, version = days[-1], snapshot_version(days[-1])
snap = load(day, version)
weeks = playoff_weeks(snap)
if snap["rosters"].empty or weeks.empty or "nba_players" not in snap:
    st.info("This page needs a league with playoffs. Set LEAGUE_ID in the .env file and run `python -m fantasy.collect`.")
    st.stop()

games = team_games(snap, weeks)
columns = [c for c in games.columns if c != "total"]
heads = [("total", "All"), *((f"Week {w.week}", f"Week {w.week}\n{span(w.first, w.last)}") for w in weeks.itertuples())]
usual, spread = games.mean(), games.std()
teams = snap["teams"].set_index("team_id")["name"].to_dict()
me = snap["meta"].get("team_id")
mine_first = sorted(teams, key=lambda t: t != me)
owner = snap["rosters"].set_index("player_id")["team_id"]

players = pd.concat([snap["players"], snap["nba_players"]]).drop_duplicates("player_id")
players = players[(players["pro_team"] != "FA") & (players["player_id"].isin(owner.index) | players["player_id"].isin(snap["nba_players"]["player_id"]))]
place = stats_table(players, ordered_categories(snap["meta"].get("category_ids") or list(CATEGORIES))).set_index("player_id")["rank"]
players = injuries.add_health(players, injury_list()).merge(games, left_on="pro_team", right_index=True)
players["owner"] = players["player_id"].map(owner)
# with equal games the better player comes first
players = players.assign(overall=players["player_id"].map(place)).sort_values("overall", na_position="last")


def tone(c, v):
    """More or fewer games than most NBA teams have."""
    line = 0.5 if c != "total" else max(0.5, spread[c])
    return "hi" if v >= usual[c] + line else "lo" if v <= usual[c] - line else ""


def sub(r, fantasy_team=False):
    parts = [r["pro_team"]] + ([teams.get(r["owner"], "free agent")] if fantasy_team else [])
    return ", ".join(parts + ([] if r["health"] == "Healthy" else [r["health"].lower()]))


def show_games(df, key, fantasy_team=False):
    by, high = sort_controls(columns, key, total="All weeks", words=("Most games first", "Fewest games first"))
    st.html(ui.table_html(heads, [
        {"star": int(r["player_id"]), "team": r["pro_team"], "name": r["name"], "me": fantasy_team and r["owner"] == me, "place": r["place"],
         "sub": sub(r, fantasy_team), "cells": {c: (str(r[c]), "", tone(c, r[c])) for c in ("total", *columns)}}
        for _, r in ranked(df, by, high).iterrows()], by, high, first="Player", label="Games in each playoff week"))


def team_name(t):
    return "All players" if t == EVERYONE else "Free agents" if t == FREE_AGENTS else teams[t] + (" (you)" if t == me else "")


# ---------------------------------------------------------------- the players
st.title("Playoffs")
st.markdown(f"How many games each player has in **{snap['meta'].get('league_name', 'your league')}**'s playoffs, "
            f"{weeks['first'].iloc[0]:%B} {weeks['first'].iloc[0].day} to {weeks['last'].iloc[-1]:%B} {weeks['last'].iloc[-1].day}.")
pick = st.selectbox("Team", [*mine_first[:1], EVERYONE, FREE_AGENTS, *mine_first[1:]], width=210, format_func=team_name)
squad = players if pick == EVERYONE else players[players["owner"].isna()] if pick == FREE_AGENTS else players[players["owner"] == pick]
one_team = pick in teams
rounds = []
for _, r in weeks.groupby("round"):
    names = [f"Week {w}" for w in r["week"]]
    rounds.append({"label": r["label"].iloc[0], "dates": span(r["first"].iloc[0], r["last"].iloc[-1]),
                   "weeks": " and ".join(names) if len(names) < 3 else f"{names[0]} to {names[-1]}", "games": int(squad[names].sum().sum()) if one_team else None})
st.html(ui.rounds_html(rounds))
show_games(squad, "playoffs", fantasy_team=not one_team)
st.caption(f"{len(squad)} players. With the same number of games, the better player this season comes first. "
           "Blue: more games than most NBA teams have that week. Orange: fewer. Games of the player's current NBA team, whether or not "
           "he is healthy. Rounds and weeks follow the league's ESPN settings.")

# ---------------------------------------------------------------- NBA teams
st.header("NBA teams")
by, high = sort_controls(columns, "nba", total="All weeks", words=("Most games first", "Fewest games first"))
st.html(ui.table_html(heads, [
    {"star": None, "logo": t, "team": t, "name": TEAM_NAMES[CODES[t]], "me": False, "place": r["place"], "sub": t,
     "cells": {c: (str(r[c]), "", tone(c, r[c])) for c in ("total", *columns)}}
    for t, r in ranked(games, by, high).iterrows()], by, high, first="NBA team", label="NBA teams' games in each playoff week"))


# ---------------------------------------------------------------- someone gets hurt
@st.cache_resource(show_spinner="Reading every game's minutes…", max_entries=2)
def absences(day, version):
    snap = load(day, version)
    return Absences(snap, store.injury_history(DATA_ROOT, snap["meta"]["season"]))


model = absences(day, version)
names = players.set_index("player_id")["name"]
nba = players.set_index("player_id")["pro_team"]
st.header("If a player gets hurt")
nba_teams = sorted({nba[p] for p in names.index if model.usual(p) >= 8}, key=lambda t: TEAM_NAMES[CODES[t]])
first = nba[squad["player_id"].iloc[0]] if len(squad) else nba_teams[0]
bar = st.container(horizontal=True, gap="small")
nba_team = bar.selectbox("NBA team", nba_teams, index=nba_teams.index(first) if first in nba_teams else 0, key="hurt_team",
                         width=172, format_func=lambda t: TEAM_NAMES[CODES[t]])
health = players.set_index("player_id")["health"]


NOBODY = 0


def hurt_name(p):
    if p == NOBODY:
        return "Nobody"
    return names[p] + ("" if health[p] == "Healthy" else f" ({health[p].lower()})")


# the players with the most minutes first: their absence matters most
roster = sorted((p for p in names.index if nba[p] == nba_team and model.usual(p) >= 8), key=lambda p: -model.usual(p))
hurt = []
for n in (1, 2, 3):
    pick_n = bar.selectbox(f"Hurt player {n}", [NOBODY, *(p for p in roster if p not in hurt)], key=f"hurt{n}-{nba_team}-{hurt}",
                           width=172, format_func=hurt_name)
    if pick_n != NOBODY:
        hurt.append(pick_n)
table = model.without(hurt, roster[0]).merge(players, on="player_id").sort_values("MIN_gain" if hurt else "MIN", ascending=False)
if hurt:
    st.markdown(f"Without {join([f'**{names[p]}**' for p in hurt])}, {'his' if len(hurt) == 1 else 'their'} "
                f"{table['MIN_gain'].sum():.0f} minutes mostly go to "
                + join([f"**{r['name']}** ({r['MIN_gain']:+.0f})" for _, r in table.head(3).iterrows()]) + ".")
else:
    st.markdown(f"The {TEAM_NAMES[CODES[nba_team]]} with everyone fit. Pick a hurt player to see who gets the minutes.")


def change(r, c):
    if not hurt:
        return f"{r[c]:.1f}", "", ""
    d = r[f"{c}_gain"]
    line = 1.5 if c == "MIN" else 0.05 * max(usual_box[c], 1)
    return (f"{r[c]:.1f}", f"{d:+.1f}", "hi" if d >= line and c != "TO" else "lo" if d <= -line else "")


usual_box = table[["MIN", *STATS]].mean()
st.html(ui.table_html([("MIN", "Minutes"), *((c, c) for c in STATS), ("total", "Playoff\ngames")], [
    {"star": int(r["player_id"]), "team": r["pro_team"], "name": r["name"], "me": r["owner"] == me, "place": i + 1,
     "sub": teams.get(r["owner"], "Free agent") + ("" if r["health"] == "Healthy" else f", {r['health'].lower()}"),
     "cells": {**{c: change(r, c) for c in ("MIN", *STATS)}, "total": (str(r["total"]), "", tone("total", r["total"]))}}
    for i, r in enumerate(table.to_dict("records"))], "MIN", True, first="Teammate" if hurt else "Player",
    label="Teammates without the hurt players" if hurt else "The team with everyone fit"))
seen = [f"{names[p]} has missed {n} game{'s' * (n != 1)}" if (n := model.missed(p)) else f"{names[p]} hasn't missed a game" for p in hurt]
if hurt:
    st.caption("The big number is what to expect per game without them, the small one the change. An estimate for when everyone else is fit, "
               f"from who took over the minutes in this season's games. {join(seen)} for the {TEAM_NAMES[CODES[nba_team]]} this season; "
               "the more games missed, the more this rests on what really happened. Coaches can always decide differently.")
else:
    st.caption("What to expect per game when everyone is fit, estimated from this season's games.")
