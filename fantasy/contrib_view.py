"""Streamlit view of per-category player contributions, shared by the dashboard and the Players page."""
import pandas as pd
import streamlit as st

from . import ui
from .config import DEFAULT_CATEGORY_WEIGHTS
from .home_view import plain, tidy
from .players import ordered_categories

TOTAL = "total"


def category_weights(cats: list[str]) -> dict[str, float]:
    """Weights per category, folded away and kept across pages; 0 = punted (ignored in totals)."""
    weights = {}
    with st.expander("Category weights", icon=":material/tune:"):
        st.caption("How much each category counts in the totals. 0 leaves it out (a punt).")
        cols = st.columns(3)
        for i, c in enumerate(cats):
            k = f"w_{c}"
            # Set on every run: after a page switch the new page's input would otherwise start at its minimum, 0.
            st.session_state[k] = st.session_state.get(k, st.session_state.get(f"_keep_{k}", DEFAULT_CATEGORY_WEIGHTS.get(c, 1.0)))
            weights[c] = cols[i % 3].number_input(c, 0.0, 3.0, step=0.25, key=k)
            st.session_state[f"_keep_{k}"] = weights[c]
    return weights


def col_label(c: str, w: float) -> str:
    return f"{c} (off)" if w == 0 else c if w == 1 else f"{c} ×{w:g}"


def weighted_total(df: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    return sum(df[c] * w for c, w in weights.items()).where(df[list(weights)].notna().any(axis=1))


def sort_controls(cats: list[str], key: str, total: str = "Total") -> tuple[str, bool]:
    """Column to sort by and whether the highest comes first."""
    bar = st.container(horizontal=True, vertical_alignment="bottom", gap="medium")
    by = bar.pills("Sort by", [TOTAL, *cats], default=TOTAL, key=f"{key}_by",
                   format_func=lambda c: total if c == TOTAL else c) or TOTAL
    order = bar.segmented_control("Order", ["High to low", "Low to high"], default="High to low", key=f"{key}_order")
    return by, order != "Low to high"


def ranked(df: pd.DataFrame, by: str, high_first: bool) -> pd.DataFrame:
    """Sorted rows with their place counted from the highest; rows without a number go last."""
    df = df.assign(place=df[by].rank(ascending=False, method="min", na_option="bottom").astype(int))
    return df.sort_values(by, ascending=not high_first, na_position="last", kind="stable")


def signed(v, digits: int = 1, unit: str = "") -> str:
    return "–" if pd.isna(v) else f"{round(v, digits) + 0.0:+.{digits}f}{unit}"


def tone(v, line: float) -> str:
    return "" if pd.isna(v) or abs(v) < line else "hi" if v > 0 else "lo"


def player_cell(sim, r) -> dict:
    """The photo, name and small line of a player's row."""
    nba = sim.players["pro_team"].get(r["player_id"], "FA")
    health = "" if r["injury_status"] == "ACTIVE" else f", {tidy(r['injury_status']).lower()}"
    return {"star": int(r["player_id"]), "team": nba, "name": r["name"], "sub": f"{nba}{health}", "me": False, "place": r["place"]}


def show_teams(teams: pd.DataFrame, faces: dict, cats: list[str], me: int | None, my_weights: dict[str, float]):
    """Every team's summed player scores. All nine categories count for everyone; other teams don't share my punts."""
    teams = teams.assign(total=teams[cats].sum(axis=1))
    by, high = sort_controls(cats, "teams")
    third = len(teams) / 3
    places = teams[[TOTAL, *cats]].rank(ascending=False, method="min").astype(int)
    rows = []
    for i, r in ranked(teams, by, high).iterrows():
        star, nba = faces.get(int(r["team_id"]), (None, "FA"))
        cells = {c: (signed(r[c]), f"{places.at[i, c]} of {len(teams)}",
                     "hi" if places.at[i, c] <= third else "lo" if places.at[i, c] > 2 * third else "") for c in places}
        mine = r["team_id"] == me
        sub = f"{signed(sum(r[c] * w for c, w in my_weights.items()))} with your weights" if mine else ""
        rows.append({"star": star, "team": nba, "name": r["team"], "sub": sub, "me": mine, "place": r["place"], "cells": cells})
    st.html(ui.table_html([(TOTAL, "Total"), *((c, c) for c in cats)], rows, by, high, label="Teams at a glance"))
    st.caption("Each team's players added up, this season per game. Blue is the top third of the league, orange the bottom third.")


def show_contributions(sim, contrib: pd.DataFrame, weekly_note: str, key: str, summary: bool = True,
                       weights: dict[str, float] | None = None):
    """Season / week toggle and a sortable table of how each player helps or hurts every category."""
    mode = st.segmented_control("Show", ["Season so far", "This week"], default="Season so far", key=f"{key}_mode",
                                help="This week: games already played plus the ones he is expected to play.")
    weekly = mode == "This week"
    cats = ordered_categories(sim.cat_ids)
    weights = weights or category_weights(cats)
    shown = contrib.copy()
    if weekly:
        shown[cats] = shown[[f"wk_{c}" for c in cats]].to_numpy()
    shown["total"] = weighted_total(shown, weights)
    by, high = sort_controls(cats, key)

    def raw(r, c):
        v = r[f"raw_{c}"]
        return "" if weekly or pd.isna(v) else f"{v:.1%}" if c.endswith("%") else f"{v:.1f}"

    rows = []
    for _, r in ranked(shown, by, high).iterrows():
        games = f"{r['played_games']} played, {r['exp_games']:.1f} left" if weekly else f"{r['gp']} games"
        rows.append({**player_cell(sim, r), "cells": {TOTAL: (signed(r["total"]), games, tone(r["total"], 1)),
                                                      **{c: (signed(r[c]), raw(r, c), tone(r[c], 0.5)) for c in cats}}})
    st.html(ui.table_html([(TOTAL, "Total"), *((c, col_label(c, weights[c])) for c in cats)], rows, by, high, "Player",
                          "Player contributions"))
    st.caption("Blue helps, orange hurts." + ("" if weekly else " Small numbers: his average per game."))
    if summary:
        team = shown[[c for c in cats if weights[c] > 0]].sum().sort_values(ascending=False)
        best, worst = ([plain(c).lower() for c in x] for x in (team.index[:3], team.index[::-1][:3]))
        st.markdown(f"**Strongest:** {', '.join(best)}. **Weakest:** {', '.join(worst)}.")
    with st.expander("How these numbers work"):
        st.markdown(
            "- 0 is an average top-200 player this season. +1 is clearly better, a minus pulls the team down.\n"
            "- Turnovers are flipped, so a high number means few turnovers.\n"
            "- Shooting percentages count attempts: 45% on 20 shots hurts more than 45% on 5.\n"
            "- Only this season's games count. Few games means the numbers can still move a lot."
            + (f"\n- This week adds up the games already played by everyone on {weekly_note}, plus season averages for "
               "the games still expected." if weekly else ""))
        punted = [plain(c) for c in cats if weights[c] == 0]
        if punted:
            st.markdown(f"- Punted, so left out of the total: {', '.join(punted)}.")
    return weights


def show_fit(model, sim, team_id: int, team: str, candidates: pd.DataFrame, roster: pd.DataFrame,
             weights: dict[str, float], key: str):
    """Swap each candidate in for one of the team's players and show the team's category changes."""
    cats = ordered_categories(sim.cat_ids)
    roster = roster.assign(total=weighted_total(roster, weights))
    order = roster.sort_values("total", na_position="first")["player_id"].tolist()
    played = roster[roster["gp"] > 0].sort_values("total")
    default = int(played["player_id"].iloc[0]) if len(played) else order[0]
    names = roster.set_index("player_id")["name"].to_dict()
    drop = st.selectbox("In place of", order, index=order.index(default), key=f"{key}_drop",
                        format_func=lambda p: names[p] + (" (lowest total)" if p == default else ""))
    fit = model.fit(team_id, candidates["player_id"].tolist(), drop)
    if fit.empty:
        st.info("No players to compare.")
        return
    fit = fit.merge(candidates[["player_id", "name", "injury_status"]], on="player_id")
    fit["total"] = sum(fit[c] * weights[c] for c in cats)
    by, high = sort_controls(cats, key, "Overall")
    rows = [{**player_cell(sim, r), "cells": {TOTAL: (signed(r["total"], 2), "wins a week", tone(r["total"], 0.05)),
                                              **{c: (signed(100 * r[c], 0, "%"), "", tone(r[c], 0.02)) for c in cats}}}
            for _, r in ranked(fit, by, high).iterrows()]
    st.html(ui.table_html([(TOTAL, "Overall"), *((c, col_label(c, weights[c])) for c in cats)], rows, by, high, "Player",
                          f"If they played for {team}"))
    base = model.baseline(team_id)
    st.caption(f"How much more or less often {team} would win each category in an average week. Overall: extra categories won a week.")
    with st.expander("How these numbers work"):
        st.markdown(f"- Counted against every other team for the rest of the season, from this season's averages.\n"
                    f"- A player adds little where {team} already wins most weeks. Chances now: "
                    + ", ".join(f"{plain(c).lower()} {base[c]:.0%}" for c in cats) + ".")
