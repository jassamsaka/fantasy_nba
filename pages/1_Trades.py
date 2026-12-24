"""Trades: build one with any team and see what it does to the rest of my season, or start from a suggestion."""
import pandas as pd
import streamlit as st

from fantasy import store, ui
from fantasy.app_data import DATA_ROOT, load, season_outlook, simulator, snapshot_version
from fantasy.home_view import tidy
from fantasy.trade_board import trade_board
from fantasy.trades import suggest

ui.page("Trades", "Trades")
SHOWN = 6
SORTS = {"Best for me": lambda d: d["gain"], "Most mutual": lambda d: d[["gain", "their_gain"]].min(axis=1),
         "Fairest": lambda d: d["fairness"]}


@st.cache_data(show_spinner="Looking for trades that help your team (about 10 seconds)…", max_entries=4)
def trade_ideas(day, version, me_id, include_injured):
    """The best swaps from the league-wide search, scored on my real remaining weeks."""
    ideas, _ = suggest(simulator(day, version, False, 1000), me_id, include_injured=include_injured)
    if ideas.empty:
        return ideas
    model = season_outlook(day, version)
    effects = [model.trade(me_id, r.partner_id, r.give_ids, r.get_ids) for r in ideas.itertuples()]
    return ideas[["partner_id", "partner", "give_ids", "get_ids", "size"]].assign(
        gain=[round(e.me[1].chance, 2) - round(e.me[0].chance, 2) for e in effects], their_gain=[e.their_gain for e in effects], fairness=[e.fairness for e in effects])


def start_trade(partner, give, get):
    """Put a trade on the board: a new key makes the board start from it."""
    st.session_state["trade_partner"] = partner
    st.session_state["trade_start"] = {"give": [int(p) for p in give], "get": [int(p) for p in get]}
    st.session_state["trade_round"] = st.session_state.get("trade_round", 0) + 1


days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect`.")
    st.stop()
day = days[-1]
version = snapshot_version(day)
snap = load(day, version)
if snap["rosters"].empty:
    st.info("Trades need a real league snapshot (this one is the public player pool).")
    st.stop()
teams = snap["teams"].set_index("team_id")["name"].to_dict()
model = season_outlook(day, version)
if not model.weeks:
    st.info("The last week of the season has started, so a trade can't change anything anymore.")
    st.stop()
pool = model.sim.players

st.title("Trades")
c1, c2, c3, c4 = st.columns([1.3, 1.2, 1, 1.4])
sizes = c1.pills("Trade size", ["1-for-1", "2-for-2", "3-for-3"], selection_mode="multi", default=["1-for-1", "2-for-2", "3-for-3"])
min_fair = c2.slider("Minimum fairness", 0, 100, 50, step=5,
                     help="How evenly the trade helps both teams, and how equal the players look to other managers.")
sort = c3.selectbox("Sort by", list(SORTS))
partners = c4.multiselect("Trade partners", [t for t in teams.values()], placeholder="All teams")
st.caption("These four choose the suggestions at the bottom.")

# ------------------------------------------------------------------ the board
default_me = snap["meta"].get("team_id") or next(iter(teams))
left, right = st.columns([3, 2], gap="large")
with left:
    a, b = st.columns(2)
    me_id = a.selectbox("My team", list(teams), index=list(teams).index(default_me), format_func=teams.get)
    others = [t for t in teams if t != me_id]
    if st.session_state.get("trade_partner") not in others:
        st.session_state["trade_partner"] = others[0]
    partner = b.selectbox("Trade with", others, format_func=teams.get, key="trade_partner")

    def cards(team):
        out = []
        for p in sorted(model.roster[team], key=lambda p: -model.sim.values.get(p, -99)):
            if p not in pool.index:
                continue
            r = pool.loc[p]
            season = r["season_gp"] if pd.notna(r["season_gp"]) else 0
            out.append({"id": int(p), "name": r["name"], "color": ui.team_color(r["pro_team"]), "photo": ui.photo(p, 130),
                        "line": f"{r['season_PTS']:.0f} pts, {r['season_REB']:.0f} reb, {r['season_AST']:.0f} ast" if season else "No games yet",
                        "health": "" if r["injury_status"] == "ACTIVE" else tidy(r["injury_status"]),
                        "games": model.games_left(p)})
        return out

    offer = trade_board(cards(me_id), cards(partner), st.session_state.get("trade_start", {"give": [], "get": []}),
                        key=f"board-{me_id}-{partner}-{st.session_state.get('trade_round', 0)}")
    last = model.sim.dates[max(model.days[model.weeks[-1]])]
    st.caption(f"Games: what each player has left from week {model.weeks[0]} to the end of our playoffs "
               f"({last:%B} {last.day}).")

give = [p for p in offer["give"] if p in model.roster[me_id]]
get = [p for p in offer["get"] if p in model.roster[partner]]
with right:
    st.subheader("What it does to your team")
    if not give and not get:
        now = model.outlook(me_id)
        st.html(ui.effect_html(now.chance, now.chance, "Your average chance to win a week from here on. Put players in the "
                               "trade to see it move.", [], []))
    else:
        fx = model.trade(me_id, partner, give, get)
        before, after = fx.me
        regular = int((~before.weeks["playoff"]).sum())
        weeks = []
        for (_, x), (_, y) in zip(before.weeks.iterrows(), after.weeks.iterrows()):
            who = "playoffs, average opponent" if pd.isna(x["opponent_id"]) else teams[int(x["opponent_id"])]
            weeks.append({"label": str(x["week"]), "playoff": x["playoff"], "before": x["p_win"], "after": y["p_win"],
                          "title": f"Week {x['week']}, {who}: {x['p_win']:.0%} to {y['p_win']:.0%}"})
        won = f"You'd win {after.wins():.1f} of the {regular} regular weeks left instead of {before.wins():.1f}. " if regular else ""
        st.html(ui.effect_html(before.chance, after.chance, won + "Average chance to win a week.", weeks,
                               [(c, after.cats[c] - before.cats[c]) for c in after.cats]))
        st.caption("Bars: your chance in each week after the trade, orange for the playoffs. The line on a bar is your "
                   "chance without it. Below: change in how often you win each category.")
        if fx.moves:
            st.html('<div class="sg">' + "".join(
                ui.person_html(p, pool.at[p, "pro_team"], f"{teams[team]} {what} {pool.at[p, 'name']} to keep the roster size.")
                for team, what, p in fx.moves) + "</div>")
        if give and get:
            their = ui.signed(fx.their_gain)[0]
            st.markdown(f"**{teams[partner]}:** {their}% win chance. **Fairness:** {fx.fairness:.0f} of 100.")
        st.button("Clear", icon=":material/close:", on_click=start_trade, args=(partner, [], []))

# -------------------------------------------------------------- suggestions
st.subheader("Good for your team")
o1, o2 = st.columns(2)
win_win = o1.toggle("Only if it helps both teams", value=True)
include_injured = o2.toggle("Include injured players", value=False)
ideas = trade_ideas(day, version, me_id, include_injured)
if not ideas.empty:
    keep = ideas["size"].isin(sizes) & (ideas["fairness"] >= min_fair) & (ideas["gain"] >= 0.005)
    if win_win:
        keep &= ideas["their_gain"] > 0
    if partners:
        keep &= ideas["partner"].isin(partners)
    ideas = ideas[keep]
    ideas = ideas.loc[SORTS[sort](ideas).sort_values(ascending=False).index].head(SHOWN)
if ideas.empty:
    st.info("No trade fits these choices. Lower the minimum fairness or pick more teams.")


def people(ids):
    return [{"id": p, "name": pool.at[p, "name"], "team": pool.at[p, "pro_team"]} for p in ids]


for i in range(0, len(ideas), 3):
    for col, r in zip(st.columns(3), ideas.iloc[i:i + 3].itertuples()):
        with col.container(border=True):
            st.html(ui.suggestion_html(people(r.give_ids), people(r.get_ids), r.gain, f"{r.partner}, fairness {r.fairness:.0f}"))
            st.button("Try it", key=f"try-{r.Index}", on_click=start_trade, args=(r.partner_id, r.give_ids, r.get_ids),
                      width="stretch")

with st.expander("How this is worked out"):
    st.markdown(
        f"- Every week from week {model.weeks[0]} is played out against your real opponent: who plays on which day, who fits "
        "in the daily lineup, and who is injured. This week isn't counted, because a trade takes a day or two to go through.\n"
        "- The forecast is pulled toward what each team really scored in the weeks already played.\n"
        "- Playoff opponents aren't known yet, so those weeks use the average opponent. They count double.\n"
        "- **Win chance** is your average chance to win a week: from 60% to 63% is +3%.\n"
        "- If a side gets more players than it gives, it drops its least useful one. If it gets fewer, it picks up "
        "the best free player.\n"
        f"- Numbers are from {day}.")
