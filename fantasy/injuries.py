"""Health labels for players: Healthy, Probable, Questionable, Doubtful, Day to day, Out, Out for season.

The fantasy API only knows active, day to day and out. ESPN's public injury list adds the injury, and its news line
says whether a day-to-day player is probable, questionable or doubtful for the next game.
"""
import re
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
# label -> background; the text on it is dark for the light ones
COLORS = {"Healthy": "#15803d", "Probable": "#65a30d", "Questionable": "#facc15", "Doubtful": "#fb923c",
          "Day to day": "#fbbf24", "Suspended": "#64748b", "Out": "#dc2626", "Out for season": "#991b1b"}
DARK_TEXT = {"Probable", "Questionable", "Doubtful", "Day to day"}
SNAPSHOT = {"ACTIVE": "Healthy", "DAY_TO_DAY": "Day to day", "OUT": "Out", "INJURY_RESERVE": "Out", "SUSPENSION": "Suspended"}
FRESH = timedelta(days=2)  # an older "questionable" was about a game that has been played


def label(status: str, fantasy_status: str, news: str, age: timedelta) -> str:
    if status.lower() == "suspension":
        return "Suspended"
    if status.lower() == "out":
        return "Out for season" if fantasy_status == "OFS" else "Out"
    word = re.search(r"\b(probable|questionable|doubtful)\b", news, re.I)
    return word[1].capitalize() if word and age <= FRESH else "Day to day"


def parse(data: dict, now: datetime | None = None) -> pd.DataFrame:
    """player_id index; health, injury (body part), news."""
    now, rows = now or datetime.now(timezone.utc), {}
    for team in data["injuries"]:
        for i in team["injuries"]:
            found = next((m for l in i["athlete"].get("links", []) if (m := re.search(r"/id/(\d+)", l["href"]))), None)
            if not found:
                continue
            d = i.get("details") or {}
            news = i.get("shortComment") or ""
            rows[int(found[1])] = {
                "health": label(i["status"], (d.get("fantasyStatus") or {}).get("abbreviation", ""), news,
                                now - datetime.fromisoformat(i["date"].replace("Z", "+00:00"))),
                "injury": d.get("type") or "", "news": news}
    return pd.DataFrame.from_dict(rows, orient="index", columns=["health", "injury", "news"])


def fetch() -> pd.DataFrame:
    r = requests.get(URL, headers={"User-Agent": "fantasy-nba-sim/0.1"}, timeout=10)
    r.raise_for_status()
    return parse(r.json())


def add_health(players: pd.DataFrame, listed: pd.DataFrame | None) -> pd.DataFrame:
    """Adds health, injury and news. Without the list, falls back to the snapshot's injury_status."""
    if listed is None:
        return players.assign(health=players["injury_status"].map(SNAPSHOT).fillna("Healthy"), injury="", news="")
    x = listed.reindex(players["player_id"])
    return players.assign(health=x["health"].fillna("Healthy").to_numpy(), injury=x["injury"].fillna("").to_numpy(),
                          news=x["news"].fillna("").to_numpy())
