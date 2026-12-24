"""The parts of the data files that `web/umutcan.js` reads: `python -m tests.umutcan_view_test`. Needs a real league snapshot."""
import json
import tempfile
from pathlib import Path

from fantasy import daily, store
from fantasy.outlook import SeasonOutlook
from fantasy.projection import Simulator
from fantasy.site_data import Site, start_worker, trade_ideas


def test_files(snap, out):
    site = Site(snap, out, n_sims=300)
    site.quick = site.sim
    site.outlook = SeasonOutlook(site.quick)
    site.core()
    site.season()
    core, season = (json.loads((out / f"{name}.json").read_text()) for name in ("core", "season"))
    me, cats = core["me"], core["cats"]
    assert len(cats) == 9 and core["updated"]
    teams = {t: (name, star) for t, name, star, *_ in core["teams"]}
    assert me in teams
    assert all(isinstance(p[0], str) for p in core["players"].values())
    if season["odds"] is not None:
        assert set(map(int, season["odds"])) == set(teams)
        for title, final, playoffs, round_ in season["odds"].values():
            assert 0 <= title <= final <= playoffs <= 1 and 0 <= round_ <= 1
        against = season["versus"][str(me)]
        assert {t for t, *_ in against} == set(teams) - {me}
        assert all(0 <= win <= 1 and len(v) == len(cats) for _, win, v in against)
    return me, set(teams)


def test_daily(snap, me):
    d = json.loads(json.dumps(daily.build(Simulator(snap, n_sims=300), snap, me, store.DATA_DIR), default=str))
    assert isinstance(d["today"]["lineup_issues"], list)
    if m := d.get("matchup"):
        assert m["week"] and m["opponent"] and len(m["score_now_w_l_t"]) == 3 and len(m["starts_left_me_vs_opp"]) == 2
        assert m["days_left_including_today"] >= 0 and 0 <= m["chance_to_win_week"] <= 1 and len(m["categories"]) == 9
        assert all({"category", "me_now", "opp_now", "me_projected", "opp_projected", "chance_to_win"} <= set(c) for c in m["categories"])
    for p in d.get("pickups", {}).get("players", []):
        assert {"player_id", "name", "team", "games_left_this_week", "week_win_chance_change_pts", "this_week_win_rate_change_pts"} <= set(p)


def test_trades(snap, me, teams):
    start_worker(snap)
    for partner, give, get, gain, theirs, fair, change in trade_ideas(me, False):
        assert partner in teams and give and get and 0 < gain < 1 and -1 < theirs < 1 and 0 <= fair <= 100 and len(change) == 9


if __name__ == "__main__":
    snap = store.load_snapshot()
    with tempfile.TemporaryDirectory() as tmp:
        me, teams = test_files(snap, Path(tmp))
    test_daily(snap, me)
    test_trades(snap, me, teams)
    print("OK")
