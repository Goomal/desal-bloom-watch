# OLCI Backup Source Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Sentinel-3 OLCI (S3A+S3B merged) as the last-backup chlorophyll source (N20 → DINEOF → OLCI), rated on its own percentiles, with a reader note, and validate it by hindcast. Spec: `docs/superpowers/specs/2026-12-07-olci-backup-source-design.md`.

**Out of scope here:** go-live (spec section 7). No VM changes, no schedule/timer changes, no subscriber messages.

**Architecture:** A composite ERDDAP source `olci` whose fetches download both datasets and merge their grids pixel by pixel; every other module sees one ordinary source. `assess.Assessor` gets a source chain per mode. The report adds OLCI's label, a "backup" kind and an `olci_note` reason, plus one note line in the short message.

**Tech Stack:** Python 3, pytest, sqlite (dbw.store), ERDDAP griddap CSV.

**Test command:** `.venv/Scripts/python -m pytest -q` (Windows). Baseline before this work: 726 passed, 2 failed
(`test_cli.py::test_main_run_end_to_end_with_fakes` reads the real config.yaml; `test_skill.py::test_codex_link_is_a_relative_symlink_to_the_skill_folder` needs symlinks). Those two stay failing; nothing else may fail.

---

### Task 1: Composite `olci` source with pixel merge

**Files:** Modify `dbw/providers/noaa_erddap.py`; Test `tests/test_olci.py` (new).

- [ ] **Step 1: failing tests** in `tests/test_olci.py`:

```python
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
    get = Get(csv(A_ROWS))
    g = ne.fetch_range(lambda u: get.a, "noaacwN20VIIRSchlaDaily", BOX.bbox, D, D)
    assert g[D][(31.0, 34.0)] == 1.0


def test_part_start_is_clamped_to_its_own_first_date():
    get = Get(csv(A_ROWS), csv(B_ROWS))
    ne.fetch_range(get, "olci", BOX.bbox, date(2019, 6, 6), date(2019, 6, 30))
    b_url = next(u for u in get.urls if "S3BOLCI" in u)
    assert "2019-06-07T12" in b_url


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
```

- [ ] **Step 2:** `.venv/Scripts/python -m pytest -q tests/test_olci.py` → FAIL (`parts` / `fetch_range` missing).

- [ ] **Step 3: implement** in `dbw/providers/noaa_erddap.py`:
  - `Source` gains `parts: tuple = ()`.
  - SOURCES: `"noaacwS3AOLCIchlaDaily": Source("chlor_a", True, "chl_s3a")`, `"noaacwS3BOLCIchlaDaily": Source("chlor_a", True, "chl_s3b")`, `"olci": Source("chlor_a", True, "chl_olci", ("noaacwS3AOLCIchlaDaily", "noaacwS3BOLCIchlaDaily"))`.
  - FIRST_DATE: S3A `Date(2019, 6, 6)`, S3B `Date(2019, 6, 7)`, `"olci": Date(2019, 6, 6)`.
  - `build_url` / `build_range_url` raise `ValueError` for a composite (callers go through `fetch_range`).
  - New functions:

```python
def merge_grids(grids):
    """One RangeGrid from several of the same pixel grid: per day and pixel the mean of the valid values, NaN
    where none is valid. A day any grid has is kept."""
    out = RangeGrid()
    for g in grids:
        for d, px in g.items():
            day = out.setdefault(d, {})
            for c, v in px.items():
                day.setdefault(c, []).append(v)
            out.times.setdefault(d, g.times[d])
    for d, day in out.items():
        for c, vs in day.items():
            ok = [v for v in vs if not math.isnan(v)]
            day[c] = sum(ok) / len(ok) if ok else math.nan
    return out


def fetch_range(get, source, bbox, start, end=None):
    """RangeGrid for `source` over bbox and start..end (None: the latest slice). A composite source fetches each
    part (its start clamped to the part's first date) and merges them. A part with no data in the window (4xx) is
    skipped; every part 4xx -> that FetchError; any part unreachable -> that FetchError (the caller retries)."""
    parts = SOURCES[source].parts or (source,)
    grids, nodata = [], None
    for p in parts:
        a = max(start, FIRST_DATE.get(p, start))
        if end is not None and a > end:
            continue
        try:
            grids.append(parse_range_csv(get(build_range_url(p, bbox, a, end))))
        except FetchError as e:
            if not e.reachable:
                raise
            nodata = e
    if not grids:
        raise nodata or FetchError("no data in the window", reachable=True)
    return grids[0] if len(grids) == 1 else merge_grids(grids)
```

  - `ErddapProvider.fetch`: for a composite source:

```python
        if SOURCES[self.source].parts:
            try:
                grid = fetch_range(self._get, self.source, box.bbox, day, day)
            except FetchError as e:
                return NoData(str(e), reachable=e.reachable)
            stats, _ = range_stats(grid, box)
            return stats.get(day) or NoData(f"no slice for {day}")
```

- [ ] **Step 4:** `.venv/Scripts/python -m pytest -q tests/test_olci.py tests/test_erddap.py` → PASS. If `test_five_sources_with_attribution` counts SOURCES, update it to the new count (8) and say so in the commit.
- [ ] **Step 5:** commit `erddap: composite olci source (S3A+S3B merged pixel by pixel)`.

### Task 2: Backfill and daily catch-up use `fetch_range`; `olci` joins BACKFILL_SOURCES

**Files:** Modify `dbw/climatology.py` (`BACKFILL_SOURCES`, `_fetch`); Test `tests/test_olci.py`.

- [ ] **Step 1: failing test** (append):

```python
def test_backfill_fetches_and_stores_olci_for_a_box(tmp_path):
    from dbw import climatology, store
    conn = store.connect(tmp_path / "t.sqlite")
    get = Get(csv(A_ROWS), csv(B_ROWS))
    reps = climatology.backfill(conn, [BOX], ["olci"], D, D, get=get, sleep=lambda s: None, delay=0,
                                today=date(2027, 1, 1), log=lambda m: None)
    assert reps["olci"].days_written == 1
    assert store.load_days(conn, "olci", "p")[D]["median"] == 3.0
    assert "olci" in climatology.BACKFILL_SOURCES
```

- [ ] **Step 2:** run → FAIL (`build_range_url` raises ValueError for the composite).
- [ ] **Step 3:** in `climatology._fetch` replace
  `text = get(noaa_erddap.build_range_url(source, bbox, a, None if open_end else b))` … `return noaa_erddap.parse_range_csv(text), True`
  with `grid = noaa_erddap.fetch_range(get, source, bbox, a, None if open_end else b)` inside the same try, and `return grid, True` after it (the `state["fails"] = 0` line stays). Set
  `BACKFILL_SOURCES = ("noaacwNPPN20VIIRSDINEOFDaily", "noaacwN20VIIRSchlaDaily", "noaacrwsstDaily", "olci")`.
- [ ] **Step 4:** `.venv/Scripts/python -m pytest -q tests/test_olci.py tests/test_backfill.py tests/test_climatology.py tests/test_range.py tests/test_run_daily.py tests/test_daily_workflow.py` → PASS (fix only fakes that count requests per source if they now see olci; check each such change is a test-count change, not a behaviour change).
- [ ] **Step 5:** commit `backfill: fetch through fetch_range; catch up olci daily`.

### Task 3: Source chain in `assess`

**Files:** Modify `dbw/assess.py`; Locales `dbw/locales/{en,he,ar}.json`; Test `tests/test_olci.py`.

- [ ] **Step 1: failing tests** (append; reuse the `test_assess.py` fixture style):

```python
from datetime import timedelta
from dbw import climatology as clim, store as st_
from dbw.assess import DINEOF, N20, OLCI, MODES, Assessor
from dbw.score import Level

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
    assert MODES[0] == "n20_else_dineof_else_olci" and "n20_else_dineof" in MODES and "olci" in MODES


def test_n20_valid_rates_with_n20(conn):
    st_.write_days(conn, N20, "p", {EV: bs(1.0)}); st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    assert sc.source == N20 and sc.level is Level.GREEN


def test_dineof_before_olci(conn):
    st_.write_days(conn, DINEOF, "p", {EV: bs(1.0)}); st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    assert sc.source == DINEOF


def test_olci_when_both_viirs_grey_with_fallback_lines_and_note(conn):
    st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    codes = [r.code for r in sc.reasons]
    assert sc.source == OLCI and sc.level is Level.RED
    assert codes[:3] == ["fallback", "fallback_dineof", "olci_note"] and "source" in codes


def test_all_grey_keeps_the_n20_reason(conn):
    sc = Assessor(conn, [PLANT, SENT]).assess("p", EV)
    assert sc.level is Level.GREY and sc.source == N20


def test_old_mode_never_uses_olci(conn):
    st_.write_days(conn, OLCI, "p", {EV: bs(9.0)})
    sc = Assessor(conn, [PLANT, SENT], mode="n20_else_dineof").assess("p", EV)
    assert sc.level is Level.GREY and sc.source == N20


def test_olci_only_mode(conn):
    st_.write_days(conn, OLCI, "p", {EV: bs(1.0)})
    sc = Assessor(conn, [PLANT, SENT], mode="olci").assess("p", EV)
    assert sc.source == OLCI and sc.level is Level.GREEN and "olci_note" not in [r.code for r in sc.reasons]
```

- [ ] **Step 2:** run → FAIL (`OLCI` not importable).
- [ ] **Step 3: implement** in `dbw/assess.py`:

```python
OLCI = "olci"
CHAINS = {"n20_else_dineof_else_olci": (N20, DINEOF, OLCI), "n20_else_dineof": (N20, DINEOF),
          "dineof": (DINEOF,), "olci": (OLCI,)}
MODES = tuple(CHAINS)
FALLBACK_MSG = {N20: "fallback", DINEOF: "fallback_dineof"}  # the line saying why that source was skipped
```

  `assess()` becomes:

```python
    def assess(self, plant_id, day, prev_level=None, prev_as_of=None):
        plant = self.boxes[plant_id]
        chain = CHAINS[self.mode]
        skipped, first = [], None
        for source in chain:
            sc = self._score(source, plant, day, prev_level, prev_as_of)
            first = first or sc
            if sc.level is not Level.GREY:
                notes = [Msg(FALLBACK_MSG[s.source], reason=s.reasons[1]) for s in skipped]
                if source == OLCI and len(chain) > 1:
                    notes.append(Msg("olci_note"))
                return replace(sc, reasons=notes + sc.reasons) if notes else sc
            skipped.append(sc)
        return first
```

  `_label`: add `OLCI: "OLCI S3A+S3B 4 km (backup)"`. `Assessor.__init__` validation uses `CHAINS`.
  Locales — add to en/he/ar (same placeholders):
  - en `"fallback_dineof": "fallback: DINEOF {reason}"`, `"olci_note": "Backup satellite (Sentinel-3 OLCI), rated against its own seasonal history; not checked against the VIIRS feeds or measurements at the intake."`
  - he `"fallback_dineof": "חלופה: DINEOF {reason}"`, `"olci_note": "לוויין גיבוי (Sentinel-3 OLCI), מדורג מול ההיסטוריה העונתית שלו עצמו; לא נבדק מול נתוני VIIRS או מול מדידות בפתח הקליטה."`
  - ar `"fallback_dineof": "بديل: DINEOF {reason}"`, `"olci_note": "قمر صناعي احتياطي (Sentinel-3 OLCI)، مُقيَّم مقابل تاريخه الموسمي الخاص؛ لم يُقارن ببيانات VIIRS ولا بقياسات عند مأخذ المياه."`
- [ ] **Step 4:** `.venv/Scripts/python -m pytest -q tests/test_olci.py tests/test_assess.py tests/test_hindcast.py tests/test_i18n.py tests/test_score.py` → PASS.
- [ ] **Step 5:** commit `assess: N20 -> DINEOF -> OLCI chain as the default mode`.

### Task 4: Report shows OLCI as a backup

**Files:** Modify `dbw/report.py`; Locales; Test `tests/test_olci.py`.

Changes in `dbw/report.py`:
- `SOURCE_ORDER = (assess.N20, assess.DINEOF, assess.OLCI, assess.SST)`.
- `wanted = set(assess.CHAINS[mode]) | {assess.SST}` (replaces the `MODES[0]` test).
- `SOURCE_URLS` adds `"app.src.olci": f"{ERDDAP}noaacwS3AOLCIchlaDaily.html"` (after dineof).
- `_kind(source)`: `"kind.sharp"` for N20, `"kind.backup"` for OLCI, else `"kind.smooth"`.
- `how_sure`: before the `p.source != assess.N20` line: `if p.source == assess.OLCI: return "limited", Msg("sure.limited.backup", word=word, when=_when(p.age_days))`.
- `render_text`: if any plant has `source == assess.OLCI` and is not grey, add `t("short.olci_note")` as its own paragraph right before the closing line.

Locale keys (en / he / ar):
- `"kind.backup"`: "backup satellite 4 km" / "לוויין גיבוי 4 ק\"מ" / "قمر احتياطي 4 كم"
- `"sure.limited.backup"`: "{word}: backup satellite (Sentinel-3 OLCI) while the main ones have no data, data {when}" / "{word}: לוויין גיבוי (Sentinel-3 OLCI) כי ללוויינים הראשיים אין נתונים, נתונים {when}" / "{word}: قمر احتياطي (Sentinel-3 OLCI) لأن الأقمار الرئيسية بلا بيانات، بيانات {when}"
- `"app.src.olci"`: "Backup satellite chlorophyll-a (NOAA, the OLCI sensor on Sentinel-3A and 3B, merged, 4 km)" / "כלורופיל-a מלוויין גיבוי (NOAA, חיישן OLCI על Sentinel-3A ו-3B, ממוזגים, 4 ק\"מ)" / "كلوروفيل-a من قمر احتياطي (NOAA، مستشعر OLCI على Sentinel-3A و3B، مدمجان، 4 كم)"
- `"short.olci_note"`: "Today's ratings come from the backup satellite Sentinel-3 OLCI, rated against its own seasonal history; they are not checked against the main VIIRS feeds or measurements at the intake." / "הדירוגים היום מגיעים מלוויין הגיבוי Sentinel-3 OLCI ומדורגים מול ההיסטוריה העונתית שלו; הם לא נבדקו מול נתוני VIIRS הראשיים או מול מדידות בפתח הקליטה." / "تقييمات اليوم من القمر الاحتياطي Sentinel-3 OLCI وهي مُقيَّمة مقابل تاريخه الموسمي؛ لم تُقارن ببيانات VIIRS الرئيسية ولا بقياسات عند مأخذ المياه."

- [ ] **Step 1: failing tests** (append):

```python
def test_report_marks_olci_plants_as_backup_and_adds_the_short_note(conn):
    from dbw import report
    st_.write_days(conn, OLCI, "p", {EV: bs(1.0)})
    rep = report.build_report(conn, [PLANT, SENT], ["p"], EV)
    p = rep.plants[0]
    assert p.source == OLCI and report.how_sure(p)[0] == "limited"
    assert OLCI in [s.source for s in rep.sources]
    for lang in ("en", "he", "ar"):
        txt = report.render_text(rep, lang)
        assert "Sentinel-3 OLCI" in txt
    assert "Sentinel-3 OLCI" in report.render_markdown(rep, "en")


def test_report_without_olci_has_no_note(conn):
    from dbw import report
    st_.write_days(conn, N20, "p", {EV: bs(1.0)})
    rep = report.build_report(conn, [PLANT, SENT], ["p"], EV)
    assert "Sentinel-3" not in report.render_text(rep, "en")
```

- [ ] **Step 2:** run → FAIL. **Step 3:** implement as above. **Step 4:** full suite `.venv/Scripts/python -m pytest -q` → only the 2 baseline failures. Golden tests (`test_golden_en.py`, `test_report*.py`) must pass unchanged except the appendix source list, which gains the OLCI line: update golden expectations only for that line.
- [ ] **Step 5:** commit `report: show OLCI as the backup satellite, with a note to the reader`.

### Task 5: Docs

- [ ] `docs/sources.md`: a section "Sentinel-3 OLCI daily (global 4 km)" with both dataset ids, first dates, the 2026-11 VIIRS outage and the comparison table from the spec.
- [ ] `docs/scoring.md`: the mode list and the N20 → DINEOF → OLCI chain, OLCI's own percentiles and the note.
- [ ] commit `docs: OLCI backup source`.

### Task 6: Validation (on a copy, no live system touched)

- [ ] Copy the VM database to the scratchpad: `scp shays@<vm>:bloom/data/dbw.sqlite <scratch>/olci/dbw.sqlite` (read-only on the VM).
- [ ] `DBW_DB=<scratch>/olci/dbw.sqlite .venv/Scripts/python -m dbw.cli backfill --from 2019-06-06 --sources olci` (all boxes) — check the CLI flags with `--help` first.
- [ ] Hindcast, leave-out: `dbw hindcast --mode olci --start 2026-06-01 --end 2026-11-30 --before 2026-08-30` and the same with `--mode n20_else_dineof`; record PASS/FAIL and grids.
- [ ] Alarm-day counts per plant per year 2020–2026 for `olci` and `n20_else_dineof` (small script on `Assessor(..., leave_out=True).assess_range`).
- [ ] `dbw report --date 2026-12-07` with the copy, all plants, default mode; read the en and he short texts.
- [ ] Rebuild the bundled percentile export (`dbw/pctl_export.py`, see `docs/percentile-export.md`) from the backfilled copy so it includes `olci`; `tests/test_pctl_export.py` fails from Task 2 until this is done.
- [ ] Write the results to `docs/olci-validation.md`, commit. Report to Shay; go-live only on Shay's word.
