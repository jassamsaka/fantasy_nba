"""NBA games in the league's playoff weeks. Rounds and weeks come from the league's own settings."""
import pandas as pd

from .nba_schedule import period_dates


def playoff_weeks(snap: dict) -> pd.DataFrame:
    """One row per calendar week of the playoffs: week (1, 2, ...), round, label of the round, first, last, days."""
    meta, dates = snap["meta"], period_dates(snap["pro_schedule"])
    regular = meta.get("regular_matchups")
    periods = [mp for mp in sorted(meta["matchup_periods"]) if regular and mp > regular and meta["matchup_periods"][mp]]
    rows = []
    for i, mp in enumerate(periods):
        by_week = {}
        for d in meta["matchup_periods"][mp]:
            if d in dates:
                by_week.setdefault(dates[d].isocalendar()[:2], []).append(d)
        for days in by_week.values():
            rows.append({"week": len(rows) + 1, "round": i + 1, "label": "Final" if mp == periods[-1] else f"Round {i + 1}",
                         "first": dates[days[0]], "last": dates[days[-1]], "days": days})
    return pd.DataFrame(rows, columns=["week", "round", "label", "first", "last", "days"])


def team_games(snap: dict, weeks: pd.DataFrame) -> pd.DataFrame:
    """NBA team -> games in each playoff week (columns "Week 1", ...) and in all of them ("total")."""
    pro = snap["pro_schedule"]
    out = pd.DataFrame(index=sorted(pro["pro_team"].dropna().unique()))
    for w in weeks.itertuples():
        out[f"Week {w.week}"] = pro[pro["scoring_period"].isin(w.days)].groupby("pro_team")["game_id"].nunique()
    out = out.fillna(0).astype(int)
    return out.assign(total=out.sum(axis=1))


def span(first, last) -> str:
    return f"{first:%b} {first.day}–{last.day}" if first.month == last.month else f"{first:%b} {first.day}–{last:%b} {last.day}"
