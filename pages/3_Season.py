"""Season so far: the league table, ranked by any category, and any team's categories and weeks."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fantasy import store, ui
from fantasy.app_data import DATA_ROOT, load, season_outlook, snapshot_version, team_faces
from fantasy.home_view import plain
from fantasy.players import ordered_categories
from fantasy.season import category_record, rank_teams, season_table, week_results, week_table, weekly_scores

ME, OTHER = "#3b82f6", "#8a8984"
OVERALL = "Overall"

ui.page("Season", "Season")


def fmt(c, v):
    return "–" if v is None or pd.isna(v) else f"{v:.1%}" if c.endswith("%") else f"{v:,.0f}"


def nth(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect`.")
    st.stop()
day = days[-1]
version = snapshot_version(day)
snap = load(day, version)
if snap["rosters"].empty or snap["matchups"].empty:
    st.info("The season view needs a real league snapshot with matchups.")
    st.stop()
info = snap["teams"].set_index("team_id")
teams = info["name"].to_dict()
faces = team_faces(day, version)
with st.popover("Change team", icon=":material/tune:"):
    default_me = snap["meta"].get("team_id") or next(iter(teams))
    me_id = st.selectbox("My team", list(teams), index=list(teams).index(default_me), format_func=teams.get)

cats = ordered_categories(snap["meta"]["category_ids"])
table = season_table(snap)
table["place"] = table["avg_rank"].rank(method="min").astype(int)
results = week_results(snap, me_id)
record = category_record(results, cats).set_index("category")
done = results[results["final"]]
live = next((int(w) for w in results.loc[~results["final"], "matchup_period"]), None)
mine = table[table["team_id"] == me_id].iloc[0]


def face(team_id):
    player, nba = faces.get(int(team_id), (None, "FA"))
    return {"star": player, "team": nba}


# ----------------------------------------------------------------- my season
won, lost = int((done["W"] > done["L"]).sum()), int((done["W"] < done["L"]).sum())
tied = len(done) - won - lost
star = face(me_id)
if star["star"] is not None:
    st.html(ui.profile_html(star["star"], teams[me_id], star["team"], "Won, lost and tied so far this season.", [
        ("Weeks", f"{won}–{lost}" + (f"–{tied}" if tied else "")),
        ("Categories", f"{record['W'].sum()}–{record['L'].sum()}–{record['T'].sum()}"),
        ("Overall place", nth(mine["place"]))]))

# -------------------------------------------------------------- league table
st.title("League table")
bar = st.container(horizontal=True, vertical_alignment="bottom", gap="medium")
by = bar.pills("Rank teams by", [OVERALL, *cats], default=OVERALL) or OVERALL
order = bar.segmented_control("Order", ["Best first", "Worst first"], default="Best first") or "Best first"

played = sorted(int(w) for w in weekly_scores(snap)["matchup_period"].unique())
last_week = max(int(w) for w in snap["meta"]["matchup_periods"])
now = played[-1]


def go_to(step):
    st.session_state["table_week"] = min(max(st.session_state["table_week"] + step, played[0]), last_week)


span = st.segmented_control("Show", ["Season", "Weekly"], default="Season") or "Season"
week = None
if span == "Weekly":
    st.session_state["table_week"] = week = st.session_state.get("table_week", now)
    names = {now - 1: ", last week", now: ", this week", now + 1: ", next week"}
    bar = st.container(horizontal=True, vertical_alignment="center", gap="small")
    bar.button("", help="Previous week", icon=":material/chevron_left:", key="week_back", on_click=go_to, args=(-1,), disabled=week <= played[0])
    week = bar.selectbox("Week", range(played[0], last_week + 1), key="table_week", width=200, label_visibility="collapsed",
                       format_func=lambda w: f"Week {w}{names.get(w, '')}")
    bar.button("", help="Next week", icon=":material/chevron_right:", key="week_next", on_click=go_to, args=(1,), disabled=week >= last_week)

# team -> (opponent, categories won, lost, tied) in the chosen week; the score is missing before it starts
games, coming = {}, False
if week is None:
    shown = table
elif week in played:
    shown = week_table(snap, week)
    for t in teams:
        r = week_results(snap, t).set_index("matchup_period")
        if week in r.index:
            tied = f"–{r.at[week, 'T']}" if r.at[week, "T"] else ""
            games[t] = f"{r.at[week, 'W']}–{r.at[week, 'L']}{tied} v {r.at[week, 'opponent']}"
else:
    coming = True
    model = season_outlook(day, version)
    if week not in model.weeks:
        st.info(f"There's no forecast for week {week} yet.")
        st.stop()
    shown = rank_teams(model.forecast(week), snap)
    games = {t: f"v {teams[model.opponent[week, t]]}" if model.opponent.get((week, t)) in teams else "opponent not known yet" for t in teams}
shown["place"] = shown["avg_rank"].rank(method="min").astype(int)


def tone(place):
    """Blue for the top third of the league, orange for the bottom third."""
    return "hi" if place <= len(shown) / 3 else "lo" if place > len(shown) * 2 / 3 else ""


rows = []
for _, t in shown.iterrows():
    record_line = "–".join(str(int(info.at[t["team_id"], k])) for k in ("wins", "losses", "ties"))
    cells = {c: (fmt(c, t[c]), nth(t[f"rank_{c}"]), tone(t[f"rank_{c}"])) for c in cats}
    cells[OVERALL] = (f"{t['avg_rank']:.1f}", "", tone(t["place"]))
    rows.append({"name": t["team"], "me": t["team_id"] == me_id, **face(t["team_id"]), "cells": cells,
                 "sub": record_line if week is None else games.get(t["team_id"], ""),
                 "place": int(t["place"] if by == OVERALL else t[f"rank_{by}"])})
rows.sort(key=lambda r: r["place"], reverse=order == "Worst first")
st.html(ui.table_html([(OVERALL, "AVG"), *((c, c) for c in cats)], rows, by, order == "Best first"))
st.caption((f"**Forecast** for week {week}, from today's rosters and the games on the schedule. " if coming
            else "Season totals. " if week is None else f"Week {week} totals. ")
           + "AVG is the average place over the nine categories. Blue is the top third of the league, orange the bottom third."
           + (f" Week {live} is still being played." if live and week in (None, live) else ""))


def pick_team(title, key):
    """A heading with a team menu next to it; starts on my team. Returns the chosen team's id."""
    a, b = st.columns([2, 1], vertical_alignment="bottom")
    a.header(title)
    return b.selectbox("Team", list(teams), index=list(teams).index(me_id), format_func=teams.get, key=f"{key}-{me_id}")


# ---------------------------------------------------------------- categories
who = pick_team("Categories", "category-team")
theirs = week_results(snap, who)
theirs = theirs[theirs["final"]]
rec = category_record(theirs, cats).set_index("category")
places = table[table["team_id"] == who].iloc[0]
st.caption(f"Weeks {teams[who]} won, lost and tied in each category, strongest first. The corner shows the place in the league.")


def shade(c):
    """Blue where the team wins most weeks, orange where it loses most, slate in between."""
    games = max(rec.loc[c, ["W", "L", "T"]].sum(), 1)
    share = (rec.at[c, "W"] + rec.at[c, "T"] / 2) / games
    return "#1d4ed8" if share >= 0.6 else "#b83c0a" if share <= 0.4 else "#475569"


st.html(ui.category_cards_html([
    {"name": c, "place": nth(places[f"rank_{c}"]), "color": shade(c),
     "record": f"{rec.at[c, 'W']}–{rec.at[c, 'L']}" + (f"–{rec.at[c, 'T']}" if rec.at[c, "T"] else ""),
     "results": [(int(r["matchup_period"]), r[f"res_{c}"]) for _, r in theirs.iterrows()]}
    for c in sorted(cats, key=lambda c: (-(rec.at[c, "W"] + rec.at[c, "T"] / 2), places[f"rank_{c}"]))]))

# --------------------------------------------------------------------- weeks
who = pick_team("Weeks", "week-team")
by_name = {v: k for k, v in teams.items()}
st.html(ui.weeks_html([
    {**face(by_name.get(r["opponent"], -1)), "name": r["opponent"], "score": f"{r['W']}–{r['L']}" + (f"–{r['T']}" if r["T"] else ""),
     "sub": f"Week {r['matchup_period']}, " + ("still playing" if not r["final"] else "won" if r["W"] > r["L"]
                                               else "lost" if r["W"] < r["L"] else "tied"),
     "cats": [(c, r[f"res_{c}"], f"{plain(c)}: {fmt(c, r[f'me_{c}'])} to {fmt(c, r[f'opp_{c}'])}") for c in cats]}
    for _, r in week_results(snap, who).iloc[::-1].iterrows()]))
st.caption(f"{teams[who]} against each opponent. Blue categories are the ones {teams[who]} won. Hover over one to see both totals.")

with st.expander("My weekly totals against the league"):
    pick = st.pills("Category", cats, default=cats[0], key="trend") or cats[0]
    w = weekly_scores(snap)
    if live:
        w = w[w["matchup_period"] != live]
    middle = w.groupby("matchup_period")[pick].median()
    me_w = w[w["team_id"] == me_id].set_index("matchup_period")[pick]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=middle.index, y=middle.values, name="Middle of the league", mode="lines+markers",
                             line=dict(color=OTHER, width=2, dash="dot"), marker=dict(size=8)))
    fig.add_trace(go.Scatter(x=me_w.index, y=me_w.values, name=teams[me_id], mode="lines+markers",
                             line=dict(color=ME, width=3), marker=dict(size=9)))
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified", legend=dict(orientation="h", y=1.15),
                      xaxis=dict(title="Week", dtick=1), yaxis=dict(tickformat=".1%" if pick.endswith("%") else ",.0f"))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
