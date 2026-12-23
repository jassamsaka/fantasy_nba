"""Every active NBA player's season in the nine categories."""
import pandas as pd
import streamlit as st

from fantasy import injuries, store, ui
from fantasy.app_data import DATA_ROOT, injury_list, load, snapshot_version
from fantasy.home_view import plain
from fantasy.nba_players import stats_table, week_players
from fantasy.config import CATEGORIES, PRO_TEAMS, TEAM_NAMES
from fantasy.players import ordered_categories

ui.page("Players", "Players")

ANYONE, FREE = "All teams", "Free agents"
MIN_GAMES = 5  # a couple of hot nights should not put anyone in the top 10
GAME, WEEK, TOTAL = "Per game", "Per week", "Season total"
CODES = {code: i for i, code in PRO_TEAMS.items()}
SHORT = {"3PM": "Threes", "FG%": "FG%", "FT%": "FT%"}  # full names would push the ninth category off screen


days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect`.")
    st.stop()
day = days[-1]
snap = load(day, snapshot_version(day))
season = snap["meta"]["season"]
cats = ordered_categories(snap["meta"].get("category_ids") or list(CATEGORIES))
everyone = snap.get("nba_players")  # snapshots collected before this page only have the fantasy pool

st.title("Players")
st.markdown(f"Every active NBA player who has played in the {season - 1}–{season % 100} season. "
            "Click a column name to sort by it.")
st.markdown("**Rank** is the player's overall place in the NBA: all nine categories count equally, "
            f"and turnovers count against a player. Per game, it takes {MIN_GAMES} games to get a rank.")

c_search, c_team, c_owner, c_view = st.columns([5, 4, 4, 7], vertical_alignment="bottom")
view = c_view.segmented_control("Show", [GAME, WEEK, TOTAL], default=GAME) or GAME
players = snap["players"] if everyone is None else everyone
# best players first, so typing "d" suggests Doncic before the deep bench
listed = stats_table(players, cats).set_index("player_id")
names = listed["name"]
player = c_search.selectbox("Find a player", names.index, index=None, format_func=names.get,
                            placeholder="Type a name", filter_mode="contains")
if view == WEEK:
    logs = snap.get("nba_game_logs", snap["game_logs"])
    logs = logs[logs["season"] == season]
    dates = snap["pro_schedule"].groupby("scoring_period")["date"].first()
    weeks = {w: [int(d) for d in days_] for w, days_ in snap["meta"]["matchup_periods"].items()}
    played = [w for w, days_ in weeks.items() if logs["scoring_period"].isin(days_).any()]
    if not played:
        st.info("No games have been played yet this season.")
        st.stop()

    def week_label(w):
        first, last = (dates.get(d) for d in (min(weeks[w]), max(weeks[w])))
        span = f" ({first:%b} {first.day} to {last:%b} {last.day})" if first and last else ""
        return f"Week {w}{span}" + (", so far" if max(weeks[w]) > logs["scoring_period"].max() else "")

    week = st.selectbox("Week", sorted(played, reverse=True), format_func=week_label, width=320)
    players = week_players(players, logs, season, weeks[week])
table = stats_table(players, cats, totals=view != GAME, min_games=MIN_GAMES if view == GAME else 1)

listed_injuries = injury_list()
table = injuries.add_health(table, listed_injuries)

owners = snap["rosters"].merge(snap["teams"][["team_id", "name"]], on="team_id").set_index("player_id")["name"].to_dict()
table.insert(3, "owner", table["player_id"].map(owners).fillna("Free agent"))
nba_team = c_team.selectbox("NBA team", [ANYONE, *sorted(listed["pro_team"].unique())])
owner = c_owner.selectbox("Fantasy team", [ANYONE, FREE, *sorted(set(owners.values()))])

shown = table if player is None else table[table["player_id"] == player]
if nba_team != ANYONE:
    shown = shown[shown["pro_team"] == nba_team]
if owner != ANYONE:
    shown = shown[shown["owner"] == ("Free agent" if owner == FREE else owner)]

who = "players who played that week" if view == WEEK else "players"
st.caption(f"{len(shown)} of {len(table)} {who}. Stats updated {day}. "
           + ("Health is live from ESPN." if listed_injuries is not None else "ESPN's injury list isn't reachable, so health is from that day too."))
if shown.empty:
    st.info((f"{names[player]} isn't in this list: " if player is not None else "No players here: ")
            + ("they may not have played that week, or " if view == WEEK and player is not None else "")
            + "the team filters may rule everyone out. Set them back to All teams.")
    st.stop()

number = "%.1f" if view == GAME else "%d"


def text(c, v):
    return "–" if pd.isna(v) else f"{v:.0f}%" if c.endswith("%") else f"{v:.1f}" if view == GAME else f"{v:.0f}"


if player is not None:
    r = shown.iloc[0]
    place = f"Number {r['rank']} in the NBA. " if pd.notna(r["rank"]) else ""
    st.html(ui.profile_html(player, r["name"], r["pro_team"],
                            f"{place}{TEAM_NAMES.get(CODES.get(r['pro_team']), '')}. "
                            f"Fantasy team: {r['owner']}.", [(SHORT.get(c, plain(c)), text(c, r[c])) for c in cats],
                            health=r["health"], news=r["news"]))
    games = snap.get("nba_game_logs")
    if games is not None:
        st.subheader("Last games")
        mine = games[(games["player_id"] == player) & (games["season"] == season) & (games["MIN"] > 0)].copy()
        when = snap["pro_schedule"].groupby("scoring_period")["date"].first()
        mine["date"] = mine["scoring_period"].map(when)
        for c in cats:
            if c.endswith("%"):
                made, att = mine[c[:2] + "M"], mine[c[:2] + "A"]
                mine[c] = 100 * made / att.where(att > 0)
        st.dataframe(mine.sort_values("scoring_period", ascending=False).head(10), hide_index=True,
                     alt=f"Last ten games of {r['name']}", column_order=["date", "MIN", *cats],
                     column_config={"date": st.column_config.DateColumn("Date", format="ddd, MMM D"),
                                    "MIN": st.column_config.NumberColumn("Minutes", format="%d"),
                                    **{c: st.column_config.NumberColumn(SHORT.get(c, plain(c)), format="%.0f%%" if c.endswith("%")
                                                                        else "%d") for c in cats}})
    st.stop()

best = shown[shown["rank"].notna()].head(3)
if len(best) == 3:
    st.html(ui.top_players_html([
        {"rank": r["rank"], "id": r["player_id"], "name": r["name"], "team": r["pro_team"],
         "health": r["health"],
         "line": f"{text('PTS', r['PTS'])} pts, {text('REB', r['REB'])} reb, {text('AST', r['AST'])} ast"}
        for r in best.to_dict("records")]))
st.dataframe(
    shown.assign(health=[[h] for h in shown["health"]], photo=[ui.photo(p, 130) for p in shown["player_id"]]), hide_index=True, width="stretch", height=720, row_height=48,
    alt=f"{view} stats of NBA players in the nine fantasy categories",
    column_order=["rank", "photo", "name", "health", "pro_team", "GP", *cats, "MIN", "injury", "owner"],
    column_config={
        "rank": st.column_config.NumberColumn("Rank", pinned=True,
                                              help="Overall place among all players for the numbers shown"),
        "photo": st.column_config.ImageColumn("", pinned=True, width=60),
        "name": st.column_config.TextColumn("Player", pinned=True),
        "pro_team": st.column_config.TextColumn("Team", help="NBA team"),
        "GP": st.column_config.NumberColumn("Games"),
        "MIN": st.column_config.NumberColumn("Minutes", format=number),
        "health": st.column_config.MultiselectColumn("Health", options=list(injuries.COLORS), color=list(injuries.COLORS.values()),
                                                     help="Chance to play the next game, from ESPN's injury list"),
        "injury": "Injury",
        "owner": "Fantasy team",
        **{c: st.column_config.NumberColumn(SHORT.get(c, plain(c)), format="%.1f%%" if c.endswith("%") else number,
                                            help="Fewer is better" if c == "TO" else plain(c)) for c in cats},
    })
if everyone is None:
    st.caption("This snapshot only has the 450 most owned players. The rest appear after the next daily update.")
