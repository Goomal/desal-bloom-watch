"""OLCI composite source: S3A + S3B merged pixel by pixel. Offline."""
import math
from datetime import date

import pytest

from dbw.providers import noaa_erddap as ne
from dbw.providers.base import BoxStats, FetchError, NoData
from dbw.registry import Box

SQ = ((31.0, 34.0), (31.0, 34.1), (31.1, 34.1), (31.1, 34.0), (31.0, 34.0))
BOX = Box("p", "plant", SQ, "mediterranean")
D = date(2026, 11, 20)
HDR = "time,altitude,latitude,longitude,chlor_a\nUTC,m,degrees_north,degrees_east,mg m-3\n"


def csv(rows):
    return HDR + "".join(f"{d}T12:00:00Z,0.0,{lat},{lon},{v}\n" for d, lat, lon, v in rows)


A_ROWS = [(D, 31.0, 34.0, 1.0), (D, 31.0, 34.1, "NaN"), (D, 31.1, 34.0, 3.0), (D, 31.1, 34.1, "NaN")]
B_ROWS = [(D, 31.0, 34.0, 2.0), (D, 31.0, 34.1, 5.0), (D, 31.1, 34.0, "NaN"), (D, 31.1, 34.1, "NaN")]


class Get:
    def __init__(self, a=None, b=None, a_err=None, b_err=None):
        self.a, self.b, self.a_err, self.b_err, self.urls = a, b, a_err, b_err, []

    def __call__(self, url):
        self.urls.append(url)
        part = "S3A" if "S3AOLCI" in url else "S3B"
        err = self.a_err if part == "S3A" else self.b_err
        if err:
            raise err
        return self.a if part == "S3A" else self.b


def test_olci_is_a_composite_of_the_two_sentinel3_datasets():
    assert ne.SOURCES["olci"].parts == ("noaacwS3AOLCIchlaDaily", "noaacwS3BOLCIchlaDaily")
    assert ne.FIRST_DATE["olci"] == date(2019, 6, 6)


def test_merge_means_where_both_valid_keeps_the_one_valid_and_nan_where_none():
    g = ne.fetch_range(Get(csv(A_ROWS), csv(B_ROWS)), "olci", BOX.bbox, D, D)
    px = g[D]
    assert px[(31.0, 34.0)] == 1.5 and px[(31.0, 34.1)] == 5.0 and px[(31.1, 34.0)] == 3.0
    assert math.isnan(px[(31.1, 34.1)])


def test_a_day_only_one_satellite_has_is_kept():
    other = date(2026, 11, 21)
    g = ne.fetch_range(Get(csv(A_ROWS + [(other, 31.0, 34.0, 4.0)]), csv(B_ROWS)), "olci", BOX.bbox, D, other)
    assert g[other][(31.0, 34.0)] == 4.0 and other in g.times


def test_one_satellite_with_no_data_in_the_window_is_not_an_error():
    g = ne.fetch_range(Get(csv(A_ROWS), b_err=FetchError("404 no matching results", reachable=True)),
                       "olci", BOX.bbox, D, D)
    assert g[D][(31.0, 34.0)] == 1.0


def test_both_without_data_is_a_reachable_fetch_error():
    e = FetchError("404", reachable=True)
    with pytest.raises(FetchError) as x:
        ne.fetch_range(Get(a_err=e, b_err=e), "olci", BOX.bbox, D, D)
    assert x.value.reachable


def test_one_satellite_unreachable_fails_the_whole_fetch_so_it_is_retried():
    with pytest.raises(FetchError) as x:
        ne.fetch_range(Get(csv(A_ROWS), b_err=FetchError("502", reachable=False)), "olci", BOX.bbox, D, D)
    assert not x.value.reachable


def test_plain_source_fetch_range_is_one_request():
    urls = []
    g = ne.fetch_range(lambda u: urls.append(u) or csv(A_ROWS), "noaacwN20VIIRSchlaDaily", BOX.bbox, D, D)
    assert g[D][(31.0, 34.0)] == 1.0 and len(urls) == 1


def test_part_start_is_clamped_to_its_own_first_date():
    get = Get(csv(A_ROWS), csv(B_ROWS))
    ne.fetch_range(get, "olci", BOX.bbox, date(2019, 6, 6), date(2019, 6, 30))
    b_url = next(u for u in get.urls if "S3BOLCI" in u)
    assert "2019-06-07T12" in b_url


def test_composite_has_no_single_url():
    with pytest.raises(ValueError):
        ne.build_range_url("olci", BOX.bbox, D, D)


def test_provider_fetch_returns_the_merged_box_stats_for_the_day():
    st = ne.ErddapProvider("olci", http_get=Get(csv(A_ROWS), csv(B_ROWS))).fetch(BOX, D)
    assert isinstance(st, BoxStats) and st.valid_count == 3 and st.total_count == 4 and st.median == 3.0


def test_provider_fetch_never_stores_a_neighbouring_day():
    other = [(date(2026, 11, 19), 31.0, 34.0, 1.0)]
    st = ne.ErddapProvider("olci", http_get=Get(csv(other), csv(other))).fetch(BOX, D)
    assert isinstance(st, NoData)


def test_provider_fetch_unreachable_is_nodata_not_reachable():
    e = FetchError("502", reachable=False)
    st = ne.ErddapProvider("olci", http_get=Get(a_err=e, b_err=e)).fetch(BOX, D)
    assert isinstance(st, NoData) and not st.reachable


def test_backfill_fetches_and_stores_olci_for_a_box(tmp_path):
    from dbw import climatology, store
    conn = store.connect(tmp_path / "t.sqlite")
    get = Get(csv(A_ROWS), csv(B_ROWS))
    reps = climatology.backfill(conn, [BOX], ["olci"], D, D, get=get, sleep=lambda s: None, delay=0,
                                today=date(2027, 1, 1), log=lambda m: None)
    assert reps["olci"].days_written == 1
    assert store.load_days(conn, "olci", "p")[D]["median"] == 3.0
    assert "olci" in climatology.BACKFILL_SOURCES


# --- the source chain (assess.py) ----------------------------------------------------------------

from datetime import timedelta  # noqa: E402

from dbw import climatology as clim  # noqa: E402
from dbw import store as st_  # noqa: E402
from dbw.assess import CHAINS, DINEOF, MODES, N20, OLCI, Assessor  # noqa: E402
from dbw.score import Level  # noqa: E402

SENT = Box("s", "sentinel", SQ, "mediterranean")
PLANT = Box("p", "plant", SQ, "mediterranean", ("s",))
EV = date(2026, 8, 25)


def bs(v):
    return BoxStats(10, 10, v, v, v, v, v)


@pytest.fixture
def conn(tmp_path):
    c = st_.connect(tmp_path / "t.sqlite")
    for source in (DINEOF, N20, OLCI):
        for box in ("p", "s"):
            rows = {date(y, 8, 25) + timedelta(days=k): bs(1.0 + 0.01 * ((k * 7 + y) % 20))
                    for y in range(2021, 2026) for k in range(-40, 41)}
            st_.write_days(c, source, box, rows)
            clim.build_percentiles(c, source, box, min_n=5)
    return c


def test_default_mode_is_the_three_step_chain():
    assert MODES[0] == "n20_else_dineof_else_olci" and CHAINS[MODES[0]] == (N20, DINEOF, OLCI)
    assert {"n20_else_dineof", "dineof", "olci"} <= set(MODES)


def test_n20_valid_rates_with_n20(conn):
    st_.write_days(conn, N20, "p", {EV: bs(1.0)})
    st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    assert sc.source == N20 and sc.level is Level.GREEN


def test_dineof_before_olci(conn):
    st_.write_days(conn, DINEOF, "p", {EV: bs(1.0)})
    st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    assert sc.source == DINEOF and [r.code for r in sc.reasons][0] == "fallback"


def test_olci_when_both_viirs_grey_with_fallback_lines_and_note(conn):
    st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    codes = [r.code for r in sc.reasons]
    assert sc.source == OLCI and sc.level is Level.RED
    assert codes[:4] == ["fallback", "fallback_dineof", "olci_note", "source"]


def test_all_grey_keeps_the_n20_reason(conn):
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    assert sc.level is Level.GREY and sc.source == N20


def test_old_mode_never_uses_olci(conn):
    st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT], mode="n20_else_dineof").assess("p", EV)
    assert sc.level is Level.GREY and sc.source == N20


def test_olci_only_mode_has_no_fallback_lines(conn):
    st_.write_days(conn, OLCI, "p", {EV: bs(1.0)})
    sc = Assessor(conn, [PLANT, SENT], mode="olci").assess("p", EV)
    codes = [r.code for r in sc.reasons]
    assert sc.source == OLCI and sc.level is Level.GREEN and codes[0] == "source" and "olci_note" not in codes


# --- the report ----------------------------------------------------------------------------------

def test_report_marks_olci_plants_as_backup_and_adds_the_short_note(conn):
    from dbw import report
    st_.write_days(conn, OLCI, "p", {EV: bs(1.0)})
    rep = report.build_report(conn, [PLANT, SENT], ["p"], EV)
    p = rep.plants[0]
    assert p.source == OLCI and report.how_sure(p)[0] == "limited"
    assert OLCI in [s.id for s in rep.sources]
    for lang in ("en", "he", "ar"):
        assert "Sentinel-3 OLCI" in report.render_text(rep, lang)
    md = report.render_markdown(rep, "en")
    assert "Sentinel-3 OLCI" in md and "backup satellite" in md


def test_report_without_olci_has_no_note(conn):
    from dbw import report
    st_.write_days(conn, N20, "p", {EV: bs(1.0)})
    rep = report.build_report(conn, [PLANT, SENT], ["p"], EV)
    assert "Sentinel-3" not in report.render_text(rep, "en")


def test_old_mode_report_does_not_list_olci(conn):
    from dbw import report
    rep = report.build_report(conn, [PLANT, SENT], ["p"], EV, mode="n20_else_dineof")
    assert OLCI not in [s.id for s in rep.sources]
