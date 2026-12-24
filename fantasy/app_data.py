"""Cached data loaders shared by the Streamlit pages (one cache across pages)."""
import os
from pathlib import Path

import requests
import streamlit as st

from . import injuries, store
from .demo import demo_league
from .nba_players import team_stars
from .outlook import SeasonOutlook
from .title_odds import title_odds
from .players import ordered_categories
from .projection import Simulator

DATA_ROOT = Path(os.getenv("FANTASY_DATA", store.DATA_DIR))


def snapshot_version(day: str) -> float:
    """meta.json mtime: changes when a day's snapshot is re-collected, busting the caches."""
    return (store.snapshot_dir(day, DATA_ROOT) / "meta.json").stat().st_mtime


@st.cache_data(show_spinner=False, max_entries=5)
def load(day, version=None):
    return store.load_snapshot(day, root=DATA_ROOT)


@st.cache_resource(show_spinner="Building player pools…", max_entries=3)
def simulator(day, version, demo, n_sims):
    snap = load(day, version)
    return Simulator(demo_league(snap) if demo else snap, n_sims=n_sims)


@st.cache_resource(show_spinner="Playing out the rest of the season…", max_entries=2)
def season_outlook(day, version):
    return SeasonOutlook(simulator(day, version, False, 1000))


@st.cache_data(show_spinner="Playing out the season…", max_entries=3)
def season_title_odds(day, version):
    return title_odds(simulator(day, version, False, 1000), load(day, version))


@st.cache_data(show_spinner=False, max_entries=3)
def team_faces(day, version) -> dict[int, tuple[int, str]]:
    """team_id -> (player id, NBA team) of its best healthy player, used as the team's picture."""
    snap = load(day, version)
    stars = team_stars(snap["players"], snap["rosters"], ordered_categories(snap["meta"]["category_ids"]))
    nba = snap["players"].set_index("player_id")["pro_team"]
    return {t: (p, nba[p]) for t, p in stars.items()}


@st.cache_data(ttl="15m", show_spinner=False)
def _injury_list():
    return injuries.fetch()


def injury_list():
    """ESPN's live injury list, or None when it can't be read (failures aren't cached)."""
    try:
        return _injury_list()
    except (requests.RequestException, ValueError, KeyError):  # ESPN is down or changed its format
        return None
