"""Forecast of every NBA game, week by week: winner, score, all nine categories and every player."""
import pandas as pd
import streamlit as st

from fantasy import store, ui
from fantasy.app_data import DATA_ROOT, load, snapshot_version
from fantasy.config import PRO_TEAMS, RAW_STATS, TEAM_NAMES
from fantasy.forecast import SPREAD, chance_over, likely_range, record, results, season_forecast
from fantasy.home_view import plain, tidy
from fantasy.players import DISPLAY_ORDER

ui.page("Betting", "Betting")
for k in [k for k in st.session_state if str(k).startswith(("bet_week", "bet_day"))]:
    st.session_state[k] = st.session_state[k]  # keep the chosen week and day while a game is open

RATIOS = {"FG%": ("FGM", "FGA"), "FT%": ("FTM", "FTA")}
SHORT = {"3PM": "Threes", "FG%": "FG%", "FT%": "FT%"}


@st.cache_data(show_spinner="Forecasting the season…", max_entries=2)
def forecast(day, version):
    snap = load(day, version)
    status = store.injury_history(DATA_ROOT, snap["meta"]["season"])
    games, players = season_forecast(snap, status)
    box = results(snap)
    games = games.merge(snap["nba_games"][["game_id", "start"]], on="game_id")
    done = record(games, box)[["game_id", "home_real", "away_real", "right"]]
    return games.merge(done, on="game_id", how="left"), players, box, status[max(status)]


def category(row, cat):
    """A category from raw stats; percentages are makes / attempts."""
    if cat in RATIOS:
        made, att = (row[s] for s in RATIOS[cat])
        return 100 * made / att if att else float("nan")
    return row[cat]


def show(cat, value, digits=1):
    return "" if pd.isna(value) else f"{value:.1f}%" if cat in RATIOS else f"{value:.{digits}f}"


def odds(chance):
    return 1 / min(max(chance, 0.01), 0.99)


def score(row):
    """Forecast points as whole numbers; a basketball game can't end level."""
    a, h = round(row["away_PTS"]), round(row["home_PTS"])
    if a == h:
        a, h = (a, h + 1) if row["home_win"] >= 0.5 else (a + 1, h)
    return a, h


def and_join(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


days = store.list_snapshots(DATA_ROOT)
if not days:
    st.error("No data yet. Run `python -m fantasy.collect`.")
    st.stop()
day = days[-1]
version = snapshot_version(day)
snap = load(day, version)
if not {"nba_games", "nba_game_logs", "nba_players"} <= set(snap):
    st.info("Forecasts need every NBA player's games. They appear after the next daily update "
            "(`python -m fantasy.collect`).")
    st.stop()
games, players, box, injuries = forecast(day, version)
names = pd.concat([snap["players"], snap["nba_players"]]).drop_duplicates("player_id").set_index("player_id")["name"]

done = games.dropna(subset=["home_real"])
weeks = {w: [int(d) for d in ds] for w, ds in snap["meta"]["matchup_periods"].items()}
weeks = {w: ds for w, ds in weeks.items() if games["period"].isin(ds).any()}
upcoming = games[games["home_real"].isna()]["period"]
today = int(upcoming.min()) if len(upcoming) else int(games["period"].max())
now = next((w for w, ds in weeks.items() if today in ds), max(weeks))


def week_label(w):
    start = games[games["period"].isin(weeks[w])]["start"]
    tag = ", this week" if w == now else ""
    return f"Week {w} ({start.min():%b} {start.min().day} to {start.max():%b} {start.max().day}{tag})"


def open_game(game_id):
    """The open game is in the address, so the Betting tab and the browser's back button both return to the list."""
    if game_id is None:
        st.query_params.clear()
    else:
        st.query_params["game"] = str(game_id)


chosen = games[games["game_id"].astype(str) == st.query_params.get("game")]


# ---------------------------------------------------------------- all games of a day or week
if chosen.empty:
    st.title("Betting")
    st.markdown("Who should win each NBA game, by how much, and what every player should do in it. "
                "The forecast looks at form, injuries, rest, back-to-backs, minutes and the opponent.")
    if len(done):
        st.markdown(f"**Track record this season:** the right winner in {int(done['right'].sum())} of {len(done)} games "
                    f"({done['right'].mean():.0%}). Each forecast uses only what was known before that game.")
    c_week, c_day = st.columns([1, 2], vertical_alignment="bottom")
    if st.session_state.get("bet_week") not in weeks:
        st.session_state["bet_week"] = now
    week = c_week.selectbox("Week", list(weeks), format_func=week_label, key="bet_week")
    in_week = games[games["period"].isin(weeks[week])]
    dates = in_week.groupby("period")["start"].min()
    st.session_state.setdefault(f"bet_day_{week}", today if today in dates.index else "All")
    pick = c_day.pills("Day", ["All", *dates.index], key=f"bet_day_{week}",
                       format_func=lambda p: "Whole week" if p == "All" else f"{dates[p]:%a} {dates[p].day}") or "All"
    listed = in_week if pick == "All" else in_week[in_week["period"] == pick]
    st.caption("Tap a game to open it. The big numbers are the forecast score, and the ball moves toward the basket "
               "of the team that is more likely to lose.")
    for period, on_day in listed.sort_values(["start", "game_id"]).groupby("period"):
        if pick == "All":
            st.subheader(f"{dates[period]:%A, %B} {dates[period].day}")
        cards = on_day.to_dict("records")
        for i in range(0, len(cards), 3):
            for col, g in zip(st.columns(3), cards[i:i + 3]):
                a, h = PRO_TEAMS[g["away"]], PRO_TEAMS[g["home"]]
                if pd.notna(g["home_real"]):
                    foot = (f"Final: {g['away_real']:.0f} – {g['home_real']:.0f}",
                            "Forecast right" if g["right"] else "Forecast wrong")
                else:
                    foot = (f"Odds {odds(1 - g['home_win']):.2f}", f"Odds {odds(g['home_win']):.2f}")
                with col.container(key=f"game-{g['game_id']}"):
                    st.html(ui.game_card_html(a, h, score(g), g["home_win"], foot))
                    st.button(f"Open {TEAM_NAMES[g['away']]} at {TEAM_NAMES[g['home']]}", key=f"open-{g['game_id']}",
                              on_click=open_game, args=(g["game_id"],))
    st.caption(f"Data from {day}. These are estimates, not advice. The odds are fair odds (1 divided by the chance), "
               "not a bookmaker's: a bookmaker pays less and also knows late injury news. "
               "Games further ahead are less certain, because injuries will change.")
    st.stop()

game = chosen.iloc[0]
st.button("All games", icon=":material/arrow_back:", on_click=open_game, args=(None,))

# ---------------------------------------------------------------- one game
home, away = int(game["home"]), int(game["away"])
played = pd.notna(game["home_real"])
fav, dog = (home, away) if game["home_win"] >= 0.5 else (away, home)
p_fav = max(game["home_win"], 1 - game["home_win"])
in_game = players[players["game_id"] == game["game_id"]].copy()
in_game["name"] = in_game["player_id"].map(names)
in_game = in_game.dropna(subset=["name"])
colors = ui.two_colors(PRO_TEAMS[away], PRO_TEAMS[home])


def leader(t):
    """The team's likely top scorer: (photo, line)."""
    top = in_game[(in_game["team"] == t) & (in_game["chance"] >= 0.5)].nlargest(1, "PTS")
    return (ui.photo(top["player_id"].iloc[0], 500), f"{top['name'].iloc[0]}, {top['PTS'].iloc[0]:.0f} points") if len(top) else (None, "")


sides = [{"name": TEAM_NAMES[t], "img": leader(t)[0], "sub": leader(t)[1]} for t in (away, home)]
st.html(ui.scoreboard_html(*sides, f"{score(game)[0]} – {score(game)[1]}", "forecast score", 1 - game["home_win"], colors))
gap = abs(game["margin"])
size = "in a close game" if round(gap) < 3 else f"by about {gap:.0f} points"
st.markdown(f"{game['start']:%A, %B} {game['start'].day}. The **{TEAM_NAMES[fav]}** should win {size}. "
            f"They would win about {100 * p_fav:.0f} of 100 games like this one.")
if played:
    st.markdown(f"**Final: {TEAM_NAMES[away]} {game['away_real']:.0f}, {TEAM_NAMES[home]} {game['home_real']:.0f}.** "
                + ("The forecast had the right winner." if game["right"] else "The forecast had the wrong winner."))

m = st.columns(4)
m[0].metric(f"{PRO_TEAMS[away]} odds", f"{odds(1 - game['home_win']):.2f}", border=True)
m[1].metric(f"{PRO_TEAMS[home]} odds", f"{odds(game['home_win']):.2f}", border=True)
m[2].metric("Total points", sum(score(game)), border=True,
            help=f"Usually between {game['total'] - 24:.0f} and {game['total'] + 24:.0f}")
m[3].metric("Margin", f"{PRO_TEAMS[fav]} by {max(gap, 1):.0f}", border=True, help="Usually within 18 points of that")

status = injuries["injury_status"]
left, right = st.columns([3, 2], gap="large")

with left:
    st.subheader("Nine categories")
    rows, wins = [], {home: 0, away: 0}
    for c in DISPLAY_ORDER:
        a, h = (category({s: game[f"{side}_{s}"] for s in RAW_STATS}, c) for side in ("away", "home"))
        better = home if (h < a if c == "TO" else h > a) else away
        wins[better] += 1
        # stretch the difference so that a 10% edge is visible, without ever filling the bar
        edge = (a - h) / max((a + h) / 2, 1e-9) * (-1 if c == "TO" else 1)
        row = {"label": plain(c) + (" (fewer wins)" if c == "TO" else ""), "left": show(c, a), "right": show(c, h),
               "share": 0.5 + min(max(edge, -0.4), 0.4), "lead": "left" if better == away else "right"}
        if played:
            row |= {f"{side}_note": f"real {show(c, category(box.loc[(game['game_id'], t)], c), 0)}"
                    for side, t in (("left", away), ("right", home))}
        rows.append(row)
    lead = max(wins, key=wins.get)
    st.markdown(f"The {TEAM_NAMES[lead]} should be better in {wins[lead]} of 9.")
    st.html(ui.versus_html(rows, colors))

with right:
    st.subheader("Why")
    reasons = [("strength", "Results so far this season"), ("lineup", "Who can play today, compared with usual"),
               ("home", "Home court"), ("b2b", "Second game in two days"), ("busy", "Games in the last six days")]
    for key, text in reasons:
        v = game[f"why_{key}"]
        if abs(v) >= 0.3:
            st.markdown(f"- {text}: **{PRO_TEAMS[home if v > 0 else away]} +{abs(v):.1f}** points")
    for side, t in (("away", away), ("home", home)):
        rest, recent = int(game[f"{side}_rest"]), int(game[f"{side}_recent"])
        text = ("played yesterday" if rest == 0 else f"{rest} day{'s' * (rest != 1)} of rest") + (
            f", {recent} game{'s' * (recent != 1)} in the last six days")
        st.markdown(f"- {TEAM_NAMES[t]}: {text}")
    if not played:
        for t in (away, home):
            regulars = snap["players"].set_index("player_id")
            regulars = regulars[(regulars["pro_team_id"] == t) & (regulars["proj_MIN"].fillna(0) >= 20)]
            for code, word in (("OUT", "listed out"), ("DAY_TO_DAY", "uncertain")):
                who = regulars.index[status.reindex(regulars.index) == code]
                if len(who):
                    st.markdown(f"- {TEAM_NAMES[t]} {word}: {and_join([names[i] for i in who[:6]])}")

st.subheader("Players")
st.markdown("What each player should do if they play. A tired, returning or doubtful player is already marked down.")
real = snap["nba_game_logs"]
real = real[real["game_id"] == game["game_id"]].set_index("player_id")
mode = st.segmented_control("Numbers", ["Forecast", "Final"], default="Forecast") if played else "Forecast"
for tab, t in zip(st.tabs([TEAM_NAMES[away], TEAM_NAMES[home]]), (away, home)):
    team = in_game[(in_game["team"] == t) & (in_game["MIN"] * in_game["chance"] >= 3)]
    source = team if mode != "Final" else real[real["team"] == t].assign(
        name=lambda d: d.index.map(names), chance=1.0).dropna(subset=["name"])
    source = source.sort_values("MIN", ascending=False)
    ids = source["player_id"] if "player_id" in source else source.index
    out = pd.DataFrame({"Photo": [ui.photo(i, 130) for i in ids], "Player": source["name"], "Plays": 100 * source["chance"], "Minutes": source["MIN"],
                        **{c: [category(r, c) for r in source.to_dict("records")] for c in DISPLAY_ORDER}})
    if mode == "Final":
        out = out.drop(columns="Plays")
    fmt = "%.0f" if mode == "Final" else "%.1f"
    tab.dataframe(out, hide_index=True, row_height=48, height=40 + 48 * len(out), alt=f"Player stats for the {TEAM_NAMES[t]}",
                  column_config={
                      "Photo": st.column_config.ImageColumn("", pinned=True, width=60),
                      "Player": st.column_config.TextColumn(pinned=True),
                      "Plays": st.column_config.NumberColumn("Chance to play", format="%.0f%%"),
                      "Minutes": st.column_config.NumberColumn(format="%.0f"),
                      **{c: st.column_config.NumberColumn(SHORT.get(c, plain(c)),
                                                          format="%.1f%%" if c in RATIOS else fmt)
                         for c in DISPLAY_ORDER}})

st.subheader("Player odds")
stat = st.pills("Category", list(SPREAD), default="PTS", format_func=plain) or "PTS"
likely = in_game[(in_game["chance"] >= 0.4) & (in_game["MIN"] >= 18)].sort_values(stat, ascending=False)
lines = []
for r in likely.to_dict("records"):
    line = int(r[stat]) + 0.5
    over = chance_over(stat, r[stat], line)
    low, high = likely_range(stat, r[stat])
    row = {"Photo": ui.photo(r["player_id"], 130), "Player": r["name"], "Team": PRO_TEAMS[r["team"]], "Forecast": r[stat], "Usually": f"{low} to {high}",
           "Line": line, "Over": 100 * over, "Over odds": odds(over), "Under odds": odds(1 - over)}
    if played:
        row["Final"] = f"{real.at[r['player_id'], stat]:.0f}" if r["player_id"] in real.index else "Did not play"
    lines.append(row)
st.dataframe(pd.DataFrame(lines), hide_index=True, row_height=48, alt=f"Chance of each player to go over a {plain(stat)} line",
             column_config={
                 "Photo": st.column_config.ImageColumn("", pinned=True, width=60),
                 "Player": st.column_config.TextColumn(pinned=True),
                 "Forecast": st.column_config.NumberColumn(format="%.1f"),
                 "Usually": st.column_config.TextColumn(help="The player lands in this range about 8 times out of 10"),
                 "Line": st.column_config.NumberColumn(format="%.1f"),
                 "Over": st.column_config.NumberColumn("Chance to go over", format="%.0f%%"),
                 "Over odds": st.column_config.NumberColumn(format="%.2f"),
                 "Under odds": st.column_config.NumberColumn(format="%.2f")})
st.caption(f"Data from {day}. These are estimates, not advice. The odds are fair odds (1 divided by the chance), "
           "not a bookmaker's: a bookmaker pays less and also knows late injury news. "
           "Games further ahead are less certain, because injuries will change.")
