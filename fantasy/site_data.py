"""Everything the GitHub Pages site shows, worked out once a day and written as small JSON files.

The pages in `fantasy/web` load only the file they need: one per team and week for the matchup, one per week of NBA
games, and so on. Text and markup come from the same functions as the Streamlit dashboard, so the numbers are the same.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from . import injuries, past_week, store, ui
from .absence import Absences
from .config import CATEGORIES, DEFAULT_CATEGORY_WEIGHTS, PRO_TEAMS, RAW_STATS, TEAM_NAMES
from .fit import FitModel
from .forecast import SPREAD, record, results, season_forecast
from .home_view import advice, board_rows, headline, join, needed, plain, situation, tidy
from .league_page import week_data
from .live import STATUS_BINS, STATUS_LABELS, live_matchup
from .nba_players import stats_table, team_stars, week_players
from .outlook import PLAYOFF_WEIGHT, SPREAD as WEEK_SPREAD, SeasonOutlook
from .players import DISPLAY_ORDER, free_agent_contributions, ordered_categories, roster_contributions, team_overview
from .playoffs import playoff_weeks, span, team_games
from .projection import Simulator, compare, next_matchup_period, opponent_of
from .recommend import recommend
from .season import category_record, rank_teams, season_table, week_results, week_table, weekly_scores
from .trades import DTD_AVAILABILITY, OUT_AVAILABILITY, STATS, perceived_values, suggest

MIN_GAMES = 5       # games before a player gets a per-game rank
DROPS = 5           # players per team the pickup search tries to drop
FREE_AGENTS = "fa"


def num(v, digits=2):
    """A JSON number; None for a missing one."""
    return None if v is None or pd.isna(v) else round(float(v), digits)


def nth(n) -> str:
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def show(cat, v) -> str:
    return "–" if v is None or pd.isna(v) else f"{v:.1%}" if cat.endswith("%") else f"{v:,.0f}"


class Site:
    def __init__(self, snap: dict, out: Path, n_sims: int = 5000):
        self.snap, self.out, self.meta = snap, out, snap["meta"]
        self.sim = Simulator(snap, n_sims=n_sims)
        self.teams = {int(t): n for t, n in snap["teams"].set_index("team_id")["name"].items()}
        self.cats = ordered_categories(self.meta["category_ids"])
        everyone = snap.get("nba_players", snap["players"])
        self.everyone = everyone
        self.info = pd.concat([snap["players"], everyone]).drop_duplicates("player_id").set_index("player_id")
        self.owner = snap["rosters"].set_index("player_id")["team_id"].to_dict()
        self.faces = {t: (p, self.info.at[p, "pro_team"]) for t, p in team_stars(snap["players"], snap["rosters"], self.cats).items()}
        self.weeks = {int(w): [int(d) for d in ds] for w, ds in self.meta["matchup_periods"].items() if ds}
        cur = self.meta.get("current_matchup_period")
        # stay on the live week until its last day is played, then move to the next one
        self.now = cur if cur in self.weeks and self.sim.periods_for(cur) else next_matchup_period(self.meta)
        try:
            listed = injuries.fetch()
        except (requests.RequestException, ValueError, KeyError):  # ESPN is down or changed its format
            listed = None
        x = injuries.add_health(self.info.reset_index(), listed).set_index("player_id")
        self.health = x[["health", "injury", "news"]]

    def write(self, name: str, data):
        path = self.out / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=int), encoding="utf-8")

    def face(self, team) -> list:
        p, nba = self.faces.get(int(team), (None, "FA"))
        return [None if p is None else int(p), nba]

    # ------------------------------------------------------------ shared

    def core(self):
        """Teams, players and weeks: loaded by every page."""
        dates = self.sim.dates
        people = {}
        for p, r in self.info.iterrows():
            h = self.health.loc[p]
            people[int(p)] = [r["name"], r["pro_team"], int(self.owner.get(p, 0)), h["health"], h["injury"]]
        me = self.meta.get("team_id")
        self.write("core", {
            "league": self.meta.get("league_name") or "Fantasy NBA", "me": me if me in self.teams else next(iter(self.teams)),
            "updated": pd.Timestamp(self.meta["collected_at"]).strftime("%a %b %d, %H:%M ET"), "season": self.meta["season"],
            "teams": [[t, n, *self.face(t)] for t, n in self.teams.items()], "cats": self.cats,
            "players": people, "now": self.now,
            "nba": {code: [TEAM_NAMES.get(i, code), ui.team_color(code)] for i, code in PRO_TEAMS.items()},
            "health": {k: [v, "#1a0f05" if k in injuries.DARK_TEXT else "#fff"] for k, v in injuries.COLORS.items()},
            "weeks": {w: [f"{dates[min(d)]:%b} {dates[min(d)].day}", f"{dates[max(d)]:%b} {dates[max(d)].day}"] for w, d in self.weeks.items()},
            "weights": {c: DEFAULT_CATEGORY_WEIGHTS.get(c, 1.0) for c in self.cats}})

    # ------------------------------------------------------------ matchup

    def star(self, team):
        p = self.face(team)[0]
        return None if p is None else ui.photo(p, 500)

    def tiles(self, team) -> list[dict]:
        """Every week of the season for a team: the result, the live score, or who comes next."""
        played = week_results(self.snap, team)
        played = played.set_index("matchup_period") if not played.empty else played
        out = []
        for w, days in self.weeks.items():
            rival = opponent_of(self.snap, team, w)
            player, nba = self.faces.get(rival, (None, "FA"))
            state, text = "next", "Next" if w == self.now + 1 else f"{self.sim.dates[min(days)]:%b %d}"
            if w in played.index:
                x = played.loc[w]
                text = f"{x['W']}–{x['L']}" + (f"–{x['T']}" if x["T"] else "")
                if not self.sim.periods_for(w):
                    state = "won" if x["W"] > x["L"] else "lost" if x["W"] < x["L"] else "tied"
                    text = f"{state[0].upper()} {text}"
            if w == self.now:
                state = "now"
            out.append({"week": w, "state": state, "result": text, "opponent": self.teams.get(rival, "Playoffs"),
                        "photo": ui.photo(player, 130) if player is not None else None, "color": ui.team_color(nba)})
        return out

    def finished_week(self, team, opp, week, players) -> dict | None:
        found = past_week.result(self.snap, team, opp, week)
        if found is None:
            return None
        (won, lost, tied), rows = found
        ends = ("Won", "Lost") if won > lost else ("Lost", "Won") if won < lost else ("Tied", "Tied")
        first, last = (self.sim.dates[f(self.weeks[week])] for f in (min, max))
        lists = []
        for t in (team, opp):
            mine = players[players["team_id"] == t].sort_values("PTS", ascending=False)
            lists.append([self.teams[t], ui.player_rows_html([
                {"id": int(r.player_id), "name": self.info.at[r.player_id, "name"], "team": self.info.at[r.player_id, "pro_team"],
                 "sub": f"{r.PTS:.0f} pts, {r.REB:.0f} reb, {r.AST:.0f} ast, {r.STL:.0f} stl, {r.BLK:.0f} blk", "health": "",
                 "value": str(r.games), "unit": "game" if r.games == 1 else "games"}
                for r in mine.itertuples() if r.player_id in self.info.index])])
        return {"final": True, "opp": opp, "board": ui.scoreboard_html(
                    {"name": self.teams[team], "img": self.star(team)}, {"name": self.teams[opp], "img": self.star(opp)},
                    f"{won} – {lost}", f"Week {week}, final" + (f", {tied} tied" if tied else ""), (won + tied / 2) / len(rows), foot=ends),
                "title": "You won this week" if won > lost else "You lost this week" if won < lost else "This week ended in a tie",
                "text": f"{self.teams[team]} {won}, {self.teams[opp]} {lost} in categories" + (f", with {tied} tied" if tied else "")
                        + f". {first:%B} {first.day} to {last:%B} {last.day}.",
                "cats": ui.versus_html(rows), "side": [], "players": lists}

    def coming_week(self, team, opp, week, projected) -> dict:
        me, them = projected[0][team], projected[1][opp]
        live = live_matchup(self.sim, self.snap, team) if week == self.meta.get("current_matchup_period") else None
        if live is not None:
            board, p_win, days_left = live["cats"], live["p_win"], live["days_left"]
            score = live["score_now"] if live["started"] else None
            games = live["starts_left"]
        else:
            table, overall = compare(me, them, self.sim.cat_ids)
            board = table.rename(columns={"me_mean": "me_final", "opp_mean": "opp_final"}).assign(
                pct=table["category"].str.endswith("%"),
                status=pd.cut(table["p_win"], STATUS_BINS, labels=STATUS_LABELS).astype(str))
            p_win, score, days_left, games = overall["p_win_matchup"], None, 0, (overall["me_starts"], overall["opp_starts"])
        ahead = f"{days_left} day{'s' * (days_left != 1)} left" if score else "not started"
        today = f" Today: {live['starts_today'][0]} for you, {live['starts_today'][1]} for them." if live is not None else ""
        lists = []
        for proj in (me, them):
            r = self.sim.roster_of(proj.team_id).merge(proj.starts[["player_id", "nba_games", "starts"]], on="player_id", how="left")
            r = r.fillna({"nba_games": 0, "starts": 0})
            r = r[r["player_id"].isin(self.sim.players.index)].sort_values(["starts", "nba_games"], ascending=False)
            rows = []
            for x in r.itertuples():
                health = self.health.at[x.player_id, "health"]
                line = ""
                if x.player_id in self.averages.index:
                    a = self.averages.loc[x.player_id]
                    line = f"{a['PTS']:.1f} pts, {a['REB']:.1f} reb, {a['AST']:.1f} ast"
                rows.append({"id": x.player_id, "name": self.info.at[x.player_id, "name"], "team": self.info.at[x.player_id, "pro_team"],
                             "sub": line, "health": "" if health == "Healthy" else health,
                             "value": f"{x.starts:.0f}", "unit": "start" if round(x.starts) == 1 else "starts"})
            lists.append([self.teams[proj.team_id], ui.player_rows_html(rows)])
        n = needed(board)
        return {"final": False, "opp": opp, "board": ui.scoreboard_html(
                    {"name": self.teams[team], "sub": f"{games[0]} games left", "img": self.star(team)},
                    {"name": self.teams[opp], "sub": f"{games[1]} games left", "img": self.star(opp)},
                    f"{score[0]} – {score[1]}" if score else "vs",
                    f"Week {week}, {ahead}" + (f", {score[2]} tied" if score and score[2] else ""), p_win),
                "title": headline(p_win, started=score is not None), "text": situation(self.teams[opp], p_win, score, days_left),
                "cats": ui.versus_html(board_rows(board, show_now=score is not None), cut_after=n, cut_text=f"Win {n} to take the week"),
                "side": [*advice(board), ("Games left to play", f"{games[0]} for you, {games[1]} for them.{today}")], "players": lists,
                "chance": p_win}

    def matchups(self):
        self.averages = stats_table(self.snap["players"], self.cats).set_index("player_id")
        tiles = {t: self.tiles(t) for t in self.teams}
        self.write("matchup/weeks", tiles)
        for week, days in self.weeks.items():
            left = self.sim.periods_for(week)
            if left:
                league = week_data(self.sim, self.snap, week, "")
                self.write(f"matchup/league-{week}", {"live": league["live"], "cats": {
                    c["name"]: [[r["id"], num(r["lo"], 4), num(r["mean"], 4), num(r["hi"], 4)] for r in c["rows"]] for c in league["cats"]}})
                projected = [{t: self.sim.project_team(t, self.sim.roster_of(t), left, seat) for t in self.teams} for seat in (0, 1)]
            else:
                players = past_week.player_weeks(self.snap, days)
            for t in self.teams:
                opp = opponent_of(self.snap, t, week)
                if opp not in self.teams:
                    continue
                found = self.coming_week(t, opp, week, projected) if left else self.finished_week(t, opp, week, players)
                if found:
                    self.write(f"matchup/{t}-{week}", found)

    # ------------------------------------------------------------ players

    def players(self):
        season = self.meta["season"]
        logs = self.snap.get("nba_game_logs", self.snap["game_logs"])
        logs = logs[logs["season"] == season]

        def view(df, totals, min_games=1):
            t = stats_table(df, self.cats, totals=totals, min_games=min_games)
            return [[int(r["player_id"]), None if pd.isna(r["rank"]) else int(r["rank"]), int(r["GP"]), num(r["MIN"], 1),
                     *[num(r[c], 1) for c in self.cats]] for r in t.to_dict("records")]
        weeks = {w: view(week_players(self.everyone, logs, season, days), True)
                 for w, days in self.weeks.items() if logs["scoring_period"].isin(days).any()}
        last = logs["scoring_period"].max()
        self.write("players", {"game": view(self.everyone, False, MIN_GAMES), "total": view(self.everyone, True), "weeks": weeks,
                               "open": [w for w in weeks if max(self.weeks[w]) > last], "min_games": MIN_GAMES,
                               "news": {int(p): n for p, n in self.health["news"].items() if n}})
        when = self.snap["pro_schedule"].groupby("scoring_period")["date"].first()
        games = {}
        for p, g in logs[logs["MIN"] > 0].sort_values("scoring_period", ascending=False).groupby("player_id"):
            games[int(p)] = [[f"{when[r['scoring_period']]:%a, %b %d}", int(r["MIN"]), *[self.category(r, c, 0) for c in self.cats]]
                             for r in g.head(10).to_dict("records")]
        self.write("player-games", games)

    @staticmethod
    def category(row, cat, digits=1):
        """A category from raw stats; percentages are makes / attempts, in percent."""
        if cat.endswith("%"):
            made, att = row[f"{cat[:2]}M"], row[f"{cat[:2]}A"]
            return num(100 * made / att, 1) if att else None
        return num(row[cat], digits)

    # ------------------------------------------------------------ betting

    def betting(self):
        snap = self.snap
        if not {"nba_games", "nba_game_logs", "nba_players"} <= set(snap):
            return
        status = self.status
        games, players = season_forecast(snap, status)
        box = results(snap)
        games = games.merge(snap["nba_games"][["game_id", "start"]], on="game_id")
        games = games.merge(record(games, box)[["game_id", "home_real", "away_real", "right"]], on="game_id", how="left")
        done = games.dropna(subset=["home_real"])
        upcoming = games.loc[games["home_real"].isna(), "period"]
        today = int(upcoming.min()) if len(upcoming) else int(games["period"].max())
        weeks = {w: ds for w, ds in self.weeks.items() if games["period"].isin(ds).any()}
        cards = []
        real_box = snap["nba_game_logs"]
        real_box = {g: d for g, d in real_box[real_box["season"] == self.meta["season"]].groupby("game_id")}
        by_game = dict(tuple(players.groupby("game_id")))
        latest = status[max(status)]["injury_status"]
        for week, days in weeks.items():
            detail = {}
            for g in games[games["period"].isin(days)].sort_values(["start", "game_id"]).to_dict("records"):
                gid, played = int(g["game_id"]), pd.notna(g["home_real"])
                a, h = round(g["away_PTS"]), round(g["home_PTS"])
                if a == h:  # a basketball game can't end level
                    a, h = (a, h + 1) if g["home_win"] >= 0.5 else (a + 1, h)
                cards.append([gid, week, int(g["period"]), PRO_TEAMS[g["away"]], PRO_TEAMS[g["home"]], a, h, num(g["home_win"], 4),
                              int(g["away_real"]) if played else None, int(g["home_real"]) if played else None])
                detail[gid] = self.game(g, by_game[g["game_id"]], real_box.get(g["game_id"]) if played else None, box, latest, (a, h))
            self.write(f"betting/{week}", detail)
        dates = games.groupby("period")["start"].min()
        self.write("betting", {
            "games": cards, "today": today, "weeks": list(weeks), "record": [int(done["right"].sum()), len(done)],
            "days": {int(p): [f"{d:%A, %B} {d.day}", f"{d:%a} {d.day}"] for p, d in dates.items()}, "spread": SPREAD,
            "colors": {f"{a}-{b}": ui.two_colors(a, b) for a, b in {(c[3], c[4]) for c in cards}}})

    def game(self, g, players, real, box, status, score) -> dict:
        home, away = int(g["home"]), int(g["away"])
        players = players[players["player_id"].isin(self.info.index)]

        def side(t):
            top = players[(players["team"] == t) & (players["chance"] >= 0.5)].nlargest(1, "PTS")
            if not len(top):
                return {"name": TEAM_NAMES[t]}
            p = top.iloc[0]
            return {"name": TEAM_NAMES[t], "img": ui.photo(p["player_id"], 500), "sub": f"{self.info.at[p['player_id'], 'name']}, {p['PTS']:.0f} points"}
        colors = ui.two_colors(PRO_TEAMS[away], PRO_TEAMS[home])
        fav = home if g["home_win"] >= 0.5 else away
        p_fav, gap = max(g["home_win"], 1 - g["home_win"]), abs(g["margin"])
        size = "in a close game" if round(gap) < 3 else f"by about {gap:.0f} points"
        text = (f"{g['start']:%A, %B} {g['start'].day}. The <b>{TEAM_NAMES[fav]}</b> should win {size}. "
                f"They would win about {100 * p_fav:.0f} of 100 games like this one.")
        if real is not None:
            text += (f"<br><b>Final: {TEAM_NAMES[away]} {g['away_real']:.0f}, {TEAM_NAMES[home]} {g['home_real']:.0f}.</b> The forecast had the "
                     f"{'right' if g['right'] else 'wrong'} winner.")
        rows, wins = [], {home: 0, away: 0}
        for c in DISPLAY_ORDER:
            a, h = (self.category({s: g[f"{x}_{s}"] for s in RAW_STATS}, c, 3) for x in ("away", "home"))
            better = home if (h < a if c == "TO" else h > a) else away
            wins[better] += 1
            # stretch the difference so that a 10% edge is visible, without ever filling the bar
            edge = (a - h) / max((a + h) / 2, 1e-9) * (-1 if c == "TO" else 1)
            unit = "%" if c.endswith("%") else ""
            row = {"label": plain(c) + (" (fewer wins)" if c == "TO" else ""), "left": f"{a:.1f}{unit}", "right": f"{h:.1f}{unit}",
                   "share": 0.5 + min(max(edge, -0.4), 0.4), "lead": "left" if better == away else "right"}
            if real is not None:
                for x, t in (("left", away), ("right", home)):
                    v = self.category(box.loc[(g["game_id"], t)], c)
                    row[f"{x}_note"] = "" if v is None else f"real {v:.1f}%" if unit else f"real {v:.0f}"
            rows.append(row)
        lead = max(wins, key=wins.get)
        why = []
        for key, what in (("strength", "Results so far this season"), ("lineup", "Who can play today, compared with usual"),
                          ("home", "Home court"), ("b2b", "Second game in two days"), ("busy", "Games in the last six days")):
            v = g[f"why_{key}"]
            if abs(v) >= 0.3:
                why.append(f"{what}: <b>{PRO_TEAMS[home if v > 0 else away]} +{abs(v):.1f}</b> points")
        for x, t in (("away", away), ("home", home)):
            rest, recent = int(g[f"{x}_rest"]), int(g[f"{x}_recent"])
            why.append(f"{TEAM_NAMES[t]}: " + ("played yesterday" if rest == 0 else f"{rest} day{'s' * (rest != 1)} of rest")
                       + f", {recent} game{'s' * (recent != 1)} in the last six days")
        if real is None:
            pool = self.snap["players"].set_index("player_id")
            for t in (away, home):
                regular = pool.index[(pool["pro_team_id"] == t) & (pool["proj_MIN"].fillna(0) >= 20)]
                for code, word in (("OUT", "listed out"), ("DAY_TO_DAY", "uncertain")):
                    who = regular[status.reindex(regular) == code]
                    if len(who):
                        why.append(f"{TEAM_NAMES[t]} {word}: {escape(join([self.info.at[i, 'name'] for i in who[:6]]))}")
        lines = players[players["MIN"] * players["chance"] >= 3].sort_values("MIN", ascending=False)
        out = {"board": ui.scoreboard_html(side(away), side(home), f"{score[0]} – {score[1]}", "forecast score", 1 - g["home_win"], colors),
               "text": text, "lead": f"The {TEAM_NAMES[lead]} should be better in {wins[lead]} of 9.", "cats": ui.versus_html(rows, colors),
               "why": why, "total": [sum(score), round(g["total"] - 24), round(g["total"] + 24)],
               "margin": f"{PRO_TEAMS[fav]} by {max(gap, 1):.0f}",
               "players": [[int(r["player_id"]), PRO_TEAMS[int(r["team"])], round(100 * r["chance"]), num(r["MIN"], 1),
                            *[self.category(r, c, 2) for c in DISPLAY_ORDER]] for r in lines.to_dict("records")]}
        if real is not None:
            out["real"] = [[int(r["player_id"]), PRO_TEAMS[int(r["team"])], None, int(r["MIN"]), *[self.category(r, c, 0) for c in DISPLAY_ORDER]]
                           for r in real.sort_values("MIN", ascending=False).to_dict("records") if r["player_id"] in self.info.index]
        return out

    # ------------------------------------------------------------ season

    def season(self):
        table = season_table(self.snap)
        if table.empty:
            return
        info = self.snap["teams"].set_index("team_id")
        by_team = {t: week_results(self.snap, t) for t in self.teams}

        def rows(t):
            place = t["avg_rank"].rank(method="min").astype(int)
            return [[int(r["team_id"]), num(r["avg_rank"], 1), int(place[i]),
                     *[[show(c, r[c]), int(r[f"rank_{c}"])] for c in self.cats]] for i, r in t.iterrows()]
        played = sorted(int(w) for w in weekly_scores(self.snap)["matchup_period"].unique())
        weeks = {}
        for w in played:
            sub = {}
            for t, res in by_team.items():
                r = res[res["matchup_period"] == w]
                if len(r):
                    r = r.iloc[0]
                    sub[t] = f"{r['W']}–{r['L']}" + (f"–{r['T']}" if r["T"] else "") + f" v {r['opponent']}"
            weeks[w] = {"rows": rows(week_table(self.snap, w)), "sub": sub}
        for w in self.outlook.weeks:
            sub = {t: f"v {self.teams[self.outlook.opponent[w, t]]}" if self.outlook.opponent.get((w, t)) in self.teams
                   else "opponent not known yet" for t in self.teams}
            weeks[w] = {"rows": rows(rank_teams(self.outlook.forecast(w), self.snap)), "sub": sub, "coming": True}
        table["place"] = table["avg_rank"].rank(method="min").astype(int)
        by_name = {v: k for k, v in self.teams.items()}
        teams = {}
        for t, res in by_team.items():
            done = res[res["final"]]
            rec = category_record(res, self.cats).set_index("category")
            mine = table[table["team_id"] == t].iloc[0]
            won, lost = int((done["W"] > done["L"]).sum()), int((done["W"] < done["L"]).sum())
            tied = len(done) - won - lost

            def shade(c):
                share = (rec.at[c, "W"] + rec.at[c, "T"] / 2) / max(rec.loc[c, ["W", "L", "T"]].sum(), 1)
                return "#1d4ed8" if share >= 0.6 else "#b83c0a" if share <= 0.4 else "#475569"
            star, nba = self.face(t)
            teams[t] = {
                "profile": "" if star is None else ui.profile_html(star, self.teams[t], nba, "Won, lost and tied so far this season.", [
                    ("Weeks", f"{won}–{lost}" + (f"–{tied}" if tied else "")),
                    ("Categories", f"{rec['W'].sum()}–{rec['L'].sum()}–{rec['T'].sum()}"), ("Overall place", nth(mine["place"]))]),
                "cats": ui.category_cards_html([
                    {"name": c, "place": nth(mine[f"rank_{c}"]), "color": shade(c),
                     "record": f"{rec.at[c, 'W']}–{rec.at[c, 'L']}" + (f"–{rec.at[c, 'T']}" if rec.at[c, "T"] else ""),
                     "results": [(int(r["matchup_period"]), r[f"res_{c}"]) for _, r in done.iterrows()]}
                    for c in sorted(self.cats, key=lambda c: (-(rec.at[c, "W"] + rec.at[c, "T"] / 2), mine[f"rank_{c}"]))]),
                "weeks": ui.weeks_html([
                    {"star": self.face(by_name.get(r["opponent"], -1))[0], "team": self.face(by_name.get(r["opponent"], -1))[1],
                     "name": r["opponent"], "score": f"{r['W']}–{r['L']}" + (f"–{r['T']}" if r["T"] else ""),
                     "sub": f"Week {r['matchup_period']}, " + ("still playing" if not r["final"] else "won" if r["W"] > r["L"]
                                                               else "lost" if r["W"] < r["L"] else "tied"),
                     "cats": [(c, r[f"res_{c}"], f"{plain(c)}: {show(c, r[f'me_{c}'])} to {show(c, r[f'opp_{c}'])}") for c in self.cats]}
                    for _, r in res.iloc[::-1].iterrows()])}
        self.write("season", {
            "season": rows(table), "weeks": weeks, "now": played[-1], "teams": teams,
            "record": {int(t): "–".join(str(int(info.at[t, k])) for k in ("wins", "losses", "ties")) for t in self.teams},
            "live": next((int(w) for r in by_team.values() for w in r.loc[~r["final"], "matchup_period"]), None)})

    # ------------------------------------------------------------ impact

    def impact(self):
        week = self.now
        over = team_overview(self.quick)

        def rows(d):
            return [[int(r["player_id"]), int(r["gp"]), num(r["played_games"], 0), num(r["exp_games"], 1), [num(r[c]) for c in self.cats],
                     [num(r[f"raw_{c}"], 3) for c in self.cats], [num(r[f"wk_{c}"]) for c in self.cats]] for r in d.to_dict("records")]
        contrib = {t: roster_contributions(self.quick, t, week) for t in self.teams}
        contrib[FREE_AGENTS] = free_agent_contributions(self.quick, week).head(150)
        self.write("impact", {"week": week, "teams": [[int(r["team_id"]), *[num(r[c]) for c in self.cats]] for r in over.to_dict("records")],
                              "players": {t: rows(d) for t, d in contrib.items()}})
        model = FitModel(self.quick)
        ids = list(dict.fromkeys(int(p) for d in contrib.values() for p in d["player_id"] if int(p) in model.mean))
        for t in self.teams:
            drops = [int(p) for p in model.roster[t] if p in model.mean]
            change = all_fits(model, t, ids, drops)
            self.write(f"fit/{t}", {"in": ids, "out": drops, "base": [num(model.baseline(t)[c], 3) for c in self.cats],
                                    "change": np.round(change[..., self.shuffle] * 1000).astype(int).reshape(len(drops), -1).tolist()})

    @property
    def shuffle(self) -> list[int]:
        """Positions of the displayed categories in the league's own order."""
        names = [CATEGORIES[c]["name"] for c in self.sim.cat_ids]
        return [names.index(c) for c in self.cats]

    # ------------------------------------------------------------ playoffs

    def playoffs(self):
        weeks = playoff_weeks(self.snap)
        if weeks.empty or "nba_players" not in self.snap:
            return
        games = team_games(self.snap, weeks)
        model = Absences(self.snap, self.status)
        ranks = stats_table(self.everyone, self.cats).set_index("player_id")["rank"].dropna().astype(int)
        rate = model.rate[["PTS", "REB", "AST", "STL", "BLK", "3PM", "TO", "FGA", "FTA"]]
        teams = {}
        for t in model.teams:
            code = self.info.at[t.players[0], "pro_team"]
            teams[code] = {
                "ids": [int(p) for p in t.players], "pos": t.pos.tolist(), "base": np.round(t.base, 3).tolist(),
                "size": int(round((t.y > 0).sum(1).mean() + (t.other > 0).mean())), "rate": np.round(rate.loc[t.players].to_numpy(), 5).tolist(),
                "on": t.on.astype(int).tolist(), "gone": t.gone.astype(int).tolist(), "rest": np.round(t.rest, 2).tolist()}
        self.write("playoffs", {
            "weeks": [[w.week, span(w.first, w.last)] for w in weeks.itertuples()],
            "rounds": [[r["label"].iloc[0], span(r["first"].iloc[0], r["last"].iloc[-1]), [int(w) for w in r["week"]]] for _, r in weeks.groupby("round")],
            "from": f"{weeks['first'].iloc[0]:%B} {weeks['first'].iloc[0].day}", "to": f"{weeks['last'].iloc[-1]:%B} {weeks['last'].iloc[-1].day}",
            "games": {t: [int(r["total"]), *[int(r[f"Week {w}"]) for w in weeks["week"]]] for t, r in games.iterrows()},
            "usual": [num(games[c].mean()) for c in ("total", *[f"Week {w}" for w in weeks["week"]])], "spread": num(games["total"].std()),
            "players": [int(p) for p in self.info.index if self.info.at[p, "pro_team"] != "FA"
                        and (p in self.owner or p in set(self.everyone["player_id"]))],
            "rank": {int(p): int(r) for p, r in ranks.items()}, "minutes": teams})

    # ------------------------------------------------------------ trades

    def trades(self, ideas: dict):
        m = self.outlook
        if not m.weeks:
            self.write("trades", {"weeks": []})
            return
        free, pool = m.free_agent(), self.quick.players
        ids = [p for r in m.roster.values() for p in r if p in pool.index] + ([free] if free is not None else [])
        worth, last = perceived_values(self.quick, m.slot), m.sim.dates[max(m.days[m.weeks[-1]])]
        players = {}
        for p in ids:
            r, (state, back) = pool.loc[p], m.status[p]
            back_day = next((d for d in sorted(m.sim.dates) if back and m.sim.dates[d] >= back), 9999) if back else None
            plays = (OUT_AVAILABILITY if back is None else [back_day]) if state in ("OUT", "SUSPENSION", "INJURY_RESERVE") \
                else DTD_AVAILABILITY if state == "DAY_TO_DAY" else 1
            line = f"{r['season_PTS']:.0f} pts, {r['season_REB']:.0f} reb, {r['season_AST']:.0f} ast" if (r["season_gp"] or 0) > 0 else "No games yet"
            players[p] = {"m": np.round(m.mean[p], 4).tolist(), "v": np.round(m.var[p], 4).tolist(), "c": np.round(m.cov[p], 4).tolist(),
                          "t": int(r["pro_team_id"]), "s": [int(s) for s in r["eligible_slots"]], "val": num(self.quick.values.get(p, 0.0), 5),
                          "p": plays, "use": num(m._worth(p), 5), "look": num(worth.get(p, 0), 5), "line": line, "games": m.games_left(p)}
        self.write("trades", {
            "weeks": m.weeks, "days": {w: [[d, sorted(int(t) for t in m.playing.get(d, ()))] for d in m.days[w]] for w in m.weeks}, "regular": m.regular,
            "opponent": {t: [m.opponent.get((w, t)) if w <= m.regular and m.opponent.get((w, t)) in m.teams else None for w in m.weeks] for t in m.teams},
            "roster": {t: [p for p in r if p in pool.index] for t, r in m.roster.items()}, "size": {t: len(r) for t, r in m.roster.items()},
            "shift": {t: np.round(m._past_shift[t], 5).tolist() for t in m.teams}, "slots": list(self.quick.slots), "free": free,
            "cats": [[c["name"], list(map(STATS.index, c["ratio"])) if "ratio" in c else STATS.index(c["name"]), int(bool(c.get("lower_is_better")))]
                     for c in m.cats], "show": self.cats, "spread": WEEK_SPREAD, "double": PLAYOFF_WEIGHT, "players": players,
            "end": f"{last:%B} {last.day}"})
        for t, rows in ideas.items():
            self.write(f"ideas/{t}", rows)

    def build(self):
        self.status = store.injury_history(store.DATA_DIR, self.meta["season"])
        self.quick = Simulator(self.snap, n_sims=1000)
        self.outlook = SeasonOutlook(self.quick)
        # the slow part runs next to the rest, one task per team on every processor
        with ProcessPoolExecutor(max_workers=os.cpu_count(), initializer=start_worker, initargs=(self.snap,)) as pool:
            ideas = {t: [pool.submit(trade_ideas, t, hurt) for hurt in (False, True)] for t in self.teams} if self.outlook.weeks else {}
            pickups = {t: pool.submit(pickup_ideas, t, self.now) for t in self.teams}
            for step in (self.core, self.matchups, self.players, self.betting, self.season, self.impact, self.playoffs):
                step()
            self.trades({t: [f.result() for f in both] for t, both in ideas.items()})
            for t, f in pickups.items():
                self.write(f"pickups/{t}", f.result())


def all_fits(model: FitModel, team: int, ids: list[int], drops: list[int]) -> np.ndarray:
    """`FitModel.fit` for every player and every drop at once: (drops, players, categories in the model's order)."""
    others = [t for t in model.teams if t != team]
    base = model._base()
    mu, sd = (np.stack([base[o][i] for o in others]) for i in (0, 1))
    f = model.start_factor[team]
    now = model.team_moments(model.roster[team], f)
    into, out = ([model.contrib(p, f) for p in group] for group in (ids, drops))
    after = [now[i] - np.stack([c[i] for c in out])[:, None] + np.stack([c[i] for c in into])[None] for i in range(3)]
    return model.win_probs(*model.cat_dists(*after), mu, sd).mean(-2) - model.win_probs(*model.cat_dists(*now), mu, sd).mean(0)


# ---------------------------------------------------------------- work done in other processes
_WORK = {}


def start_worker(snap):
    _WORK.update(snap=snap)


def _model():
    if "model" not in _WORK:
        _WORK["sim"] = Simulator(_WORK["snap"], n_sims=1000)
        _WORK["model"] = SeasonOutlook(_WORK["sim"])
    return _WORK["sim"], _WORK["model"]


def trade_ideas(team: int, include_injured: bool) -> list:
    """The best swaps from the league-wide search, scored on the team's real remaining weeks."""
    sim, model = _model()
    ideas, _ = suggest(sim, team, include_injured=include_injured)
    out = []
    for r in ideas.itertuples() if len(ideas) else ():
        e = model.trade(team, r.partner_id, r.give_ids, r.get_ids)
        gain = round(e.me[1].chance, 2) - round(e.me[0].chance, 2)
        if gain >= 0.005:
            out.append([int(r.partner_id), [int(p) for p in r.give_ids], [int(p) for p in r.get_ids], num(gain), num(e.their_gain, 4), num(e.fairness, 1)])
    return out


def pickup_ideas(team: int, week: int) -> dict:
    """Free players who would help this week, for each of the team's least valuable players as the one to drop."""
    snap = _WORK["snap"]
    sim = _WORK.setdefault("full", Simulator(snap, n_sims=2000))
    periods, opp = sim.periods_for(week), opponent_of(snap, team, week)
    roster = sim.roster_of(team)
    if not periods or opp is None or opp not in set(snap["rosters"]["team_id"]):
        return {"week": week, "drops": []}
    healthy = [int(p) for p in roster.loc[roster["lineup_slot"] != 13, "player_id"]]
    drops, cats = [], ordered_categories(sim.cat_ids)
    for p in sorted(healthy, key=lambda p: sim.values.get(p, -99.0))[:DROPS]:
        found, _ = recommend(sim, team, opp, periods, drop_id=p, n=20)
        drops.append([p, [[int(r["player_id"]), tidy(r["status"]), int(r["games"]), num(r["pct_owned"], 0), num(r["d_p_win_matchup"], 3),
                           num(r["d_expected_cats"], 2), *[num(r[f"d_{c}"], 3) for c in cats]] for r in found.to_dict("records")]])
    return {"week": week, "drops": drops}
