"""What the report compares with: yesterday's levels as they went out (store.reported), not yesterday worked out again
from today's data. Also the short message's grey grouping and the held-back value date. Offline."""
import dataclasses
import sqlite3
from datetime import timedelta

import pytest

from dbw import registry, report, store
from dbw.assess import DINEOF
from dbw.score import Level
from test_deliver import add, run  # noqa: F401
from test_report import EVENT, conn  # noqa: F401  (fixture: the calm-history database with the 25 Aug event)
from test_run_daily import TODAY, env  # noqa: F401  (env is a fixture)
from test_telegram import http  # noqa: F401  (http is a fixture)

PLANTS = ["hadera", "eilat", "ashkelon", "palmachim", "sorek_a", "sorek_b"]
YDAY = EVENT - timedelta(days=1)


@pytest.fixture
def db(conn):  # noqa: F811
    """A private copy of the module database, so recording levels here does not leak into other tests."""
    c = sqlite3.connect(":memory:")
    conn.backup(c)
    return c


def build(db):
    return report.build_report(db, registry.load(), PLANTS, EVENT, mode="dineof")


def changes(rep):
    return {pid: (a, b) for pid, a, b in rep.changes}


# --- the store ------------------------------------------------------------------------------------

def test_reported_round_trip_and_the_first_record_of_a_day_stands(tmp_path):
    c = store.connect(tmp_path / "r.sqlite")
    assert store.get_reported(c, EVENT) == {}
    store.put_reported(c, EVENT, [("hadera", "RED", DINEOF, YDAY), ("eilat", "GREY", None, None)])
    store.put_reported(c, EVENT, [("hadera", "GREEN", DINEOF, EVENT)])  # a later re-run of the same day
    assert store.get_reported(c, EVENT) == {"hadera": ("RED", DINEOF, YDAY), "eilat": ("GREY", None, None)}


# --- yesterday is what was sent ---------------------------------------------------------------------

def test_a_plant_that_stays_red_is_not_a_change(db):
    store.put_reported(db, YDAY, [("ashkelon", "RED", DINEOF, YDAY)])
    rep = build(db)
    assert next(p for p in rep.plants if p.id == "ashkelon").level is Level.RED
    assert "ashkelon" not in changes(rep)


def test_red_back_to_green_is_named(db):
    """30 Oct: Hadera and Ashkelon went from red to green and the message had no change line."""
    store.put_reported(db, YDAY, [("hadera", "RED", DINEOF, YDAY)])
    assert changes(build(db))["hadera"] == (Level.RED, Level.GREEN)


def test_grey_yesterday_reads_grey_and_resets_the_two_readings_rule(db):
    """26 Oct: Hadera went red 'orange two days running' the day after a grey report."""
    store.put_reported(db, YDAY, [("eilat", "GREY", DINEOF, None)])
    rep = build(db)
    eilat = next(p for p in rep.plants if p.id == "eilat")
    assert eilat.level is Level.ORANGE and changes(rep)["eilat"] == (Level.GREY, Level.ORANGE)


def test_orange_yesterday_on_an_older_reading_makes_red_today(db):
    store.put_reported(db, YDAY, [("eilat", "ORANGE", DINEOF, YDAY)])
    rep = build(db)
    assert next(p for p in rep.plants if p.id == "eilat").level is Level.RED
    assert changes(rep)["eilat"] == (Level.ORANGE, Level.RED)


def test_orange_yesterday_on_the_same_reading_stays_orange(db):
    store.put_reported(db, YDAY, [("eilat", "ORANGE", DINEOF, EVENT)])  # yesterday already showed today's reading
    rep = build(db)
    assert next(p for p in rep.plants if p.id == "eilat").level is Level.ORANGE
    assert "eilat" not in changes(rep)


def test_without_a_record_yesterday_is_worked_out_as_a_chain(db):
    """No record (the first run after an upgrade, or a dated report): yesterday is worked out with its own yesterday,
    so a red that rested on 'two readings' is still a red, not an orange."""
    prev = report.previous(db, report.assess.Assessor(db, registry.load(), mode="dineof"), ["ashkelon"], EVENT)
    assert prev["ashkelon"].level is Level.RED and prev["ashkelon"].as_of == YDAY


def test_record_writes_every_plant_of_the_report(db):
    rep = build(db)
    report.record(db, rep)
    got = store.get_reported(db, EVENT)
    assert set(got) == set(PLANTS)
    assert got["ashkelon"] == ("RED", DINEOF, EVENT) and got["palmachim"][0] == "GREY"


def test_the_daily_run_records_the_admin_and_the_subscriber_plants(env, http, monkeypatch):  # noqa: F811
    add(env, "1", ["hadera"])  # config.yaml has ashkelon only
    run(env, monkeypatch)
    assert set(store.get_reported(env.db(), TODAY)) == {"ashkelon", "hadera"}


# --- the short message ------------------------------------------------------------------------------

def held(rep, pid):
    return dataclasses.replace(rep, plants=tuple(dataclasses.replace(p, value_date=YDAY) if p.id == pid else p
                                                 for p in rep.plants))


def test_a_held_back_value_on_alert_gives_its_own_date_and_says_the_newer_reading_is_not_confirmed(db):
    para = next(x for x in report.render_text(held(build(db), "ashkelon"), "en").split("\n\n")
                if x.startswith("\U0001F534 Ashkelon"))
    assert "satellite data of 24 Aug (the newer reading of 25 Aug is higher but not yet confirmed)." in para


def test_a_held_back_value_on_a_green_gives_its_own_date_only(db):
    para = next(x for x in report.render_text(held(build(db), "hadera"), "en").split("\n\n")
                if x.startswith("\U0001F7E2 Hadera"))
    assert para.endswith("satellite data of 24 Aug.")


def test_grey_plants_are_grouped_by_reason_with_one_reminder(db):
    rep = build(db)
    stale = dataclasses.replace(next(p for p in rep.plants if p.id == "hadera"), level=Level.GREY, data_date=YDAY,
                                grey_why=report.Msg("stale", age=4, date=YDAY, limit=3))
    rep = dataclasses.replace(rep, plants=tuple(p for p in rep.plants if p.id != "hadera") + (stale,))
    parts = report.render_text(rep, "en").split("\n\n")
    grey = [x for x in parts if x.startswith("⚪")]
    assert grey == ["⚪ GREY: Hadera. The newest satellite data (24 Aug) is too old to use.",
                    "⚪ GREY: Palmachim. There is no valid satellite data for the intake area. "
                    "Grey means no rating, not an all-clear."]
