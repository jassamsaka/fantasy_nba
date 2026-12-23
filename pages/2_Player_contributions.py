"""Every team's players (and free agents): how each one helps or hurts every category this season."""
import streamlit as st

from fantasy import store, ui
from fantasy.app_data import DATA_ROOT, load, simulator, snapshot_version, team_faces
from fantasy.contrib_view import category_weights, show_contributions, show_fit, show_teams
from fantasy.fit import FitModel
from fantasy.players import free_agent_contributions, ordered_categories, roster_contributions, team_overview
from fantasy.projection import next_matchup_period

ui.page("Impact", "Impact")

FREE_AGENTS = -1


@st.cache_data(show_spinner="Scoring every roster…", max_entries=4)
def overview(day, version):
    return team_overview(simulator(day, version, False, 1000))


@st.cache_resource(show_spinner="Modelling every roster's week…", max_entries=2)
def fit_model(day, version):
    return FitModel(simulator(day, version, False, 1000))


@st.cache_data(show_spinner="Scoring players…", max_entries=24)
def team_contrib(day, version, team_id, mp):
    sim = simulator(day, version, False, 1000)
    if team_id == FREE_AGENTS:
        return free_agent_contributions(sim, mp)
    return roster_contributions(sim, team_id, mp)


days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect`.")
    st.stop()
day = days[-1]
version = snapshot_version(day)
snap = load(day, version)
if snap["rosters"].empty:
    st.info("Player contributions need a real league snapshot (this one is the public player pool).")
    st.stop()
sim = simulator(day, version, False, 1000)
teams = snap["teams"].set_index("team_id")["name"].to_dict()
me_id = snap["meta"].get("team_id")
mp = snap["meta"].get("current_matchup_period") or next_matchup_period(snap["meta"])
if not sim.periods_for(mp):
    mp = next_matchup_period(snap["meta"])

cats = ordered_categories(sim.cat_ids)
even = {c: 1.0 for c in cats}
faces = team_faces(day, version)


def team_name(t):
    return "Free agents" if t == FREE_AGENTS else teams[t] + (" (you)" if t == me_id else "")


st.title("Impact")
st.caption(f"How every player helps or hurts his team, from this season's games through {day}.")
weights = category_weights(cats)

st.header("Teams at a glance")
show_teams(overview(day, version), faces, cats, me_id, weights)

# ------------------------------------------------------ one team's players
a, b = st.columns([2, 1], vertical_alignment="bottom")
a.header("Player contributions")
everyone = ([me_id] if me_id in teams else []) + [t for t in teams if t != me_id]
pick = b.selectbox("Team", [*everyone, FREE_AGENTS], format_func=team_name)
contrib = team_contrib(day, version, pick, mp)
if pick == FREE_AGENTS:
    c1, c2 = st.columns([1, 2])
    n = c1.slider("Players shown", 10, 60, 25, step=5)
    min_gp = c2.slider("Minimum games played", 1, int(max(contrib["gp"].max(), 1)), 1)
    contrib = contrib[contrib["gp"] >= min_gp].head(n)
# the weights are my strategy, so they count for my team and the players I could pick up
show_contributions(sim, contrib, weekly_note="this roster", key=f"team-{pick}", summary=pick != FREE_AGENTS,
                   weights=weights if pick in (me_id, FREE_AGENTS) else even)

# ----------------------------------------------- the same players elsewhere
st.header("If they played for another team")
a, b = st.columns(2)
team = b.selectbox("Would play for", everyone, format_func=team_name)
sources = [FREE_AGENTS, *(t for t in everyone if t != team)]
source = a.selectbox("Players from", sources, index=sources.index(pick) if pick in sources else 0, format_func=team_name)
candidates = contrib if source == pick else team_contrib(day, version, source, mp)
if source == FREE_AGENTS and source != pick:
    candidates = candidates.head(25)
show_fit(fit_model(day, version), sim, team, teams[team], candidates, team_contrib(day, version, team, mp),
         weights if team == me_id else even, key=f"fit-{team}")
