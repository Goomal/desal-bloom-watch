# Sentinel-3 OLCI as the last-backup chlorophyll source

Date: 2026-12-07. Status: approved design, not built.

## Why

Since 2026-11-19 every plant has been grey. NOAA stopped publishing the VIIRS chlorophyll feeds Bloom
uses on coastwatch ERDDAP (DINEOF last 2026-11-03, NOAA-20 daily 2026-11-19, NPP daily 2026-11-16).
The Sentinel-3 OLCI daily chlorophyll feeds on the same server stayed current. The daily report has
been paused since 2026-12-07 and subscribers were told.

Measured on 2025-01-01..2026-11-18 (box medians, log chlorophyll):

| plant | OLCI vs N20 corr | N20 vs DINEOF corr | OLCI / N20 |
|---|---|---|---|
| Sorek A/B | 0.73 | 0.76 | 1.56 |
| Palmachim | 0.66 | 0.77 | 2.23 |
| Ashdod | 0.68 | 0.80 | 2.05 |
| Western Galilee | 0.44 | 0.50 | 1.99 |

OLCI had a reading on about 330 of 687 days and on about 165 days N20 had none. Near the coast it reads
1.5 to 2.3 times higher than N20, so it needs its own seasonal percentiles: VIIRS percentiles cannot rate it.

## Decisions

- OLCI is the **last backup**: NOAA-20 → DINEOF → OLCI. While VIIRS works, ratings are unchanged.
- OLCI is rated against **its own seasonal percentiles**. The report shows its chlorophyll value in mg/m³
  with a note that it comes from the backup satellite and is not checked against the VIIRS feeds or
  against measurements at the intake.
- Reports restart only after Shay reviews the hindcast results and says go.

## Design

### 1. Source (`dbw/providers/noaa_erddap.py`)
- A new source id `olci`, label "OLCI S3A+S3B 4 km", made of the two datasets `noaacwS3AOLCIchlaDaily`
  and `noaacwS3BOLCIchlaDaily` (0.0375° grid, the same as NOAA-20; first date 2019-06-06).
- Fetching `olci` for a bbox and date range fetches both datasets and merges them pixel by pixel into one
  RangeGrid: the mean where both are valid, the one valid value where only one is, NaN where neither is.
  Only one failing satellite: the other one's grid is used, and the run logs it. Both failing: the same
  failure handling as any other source.
- The daily run uses both fetch paths (per-box `ErddapProvider.fetch` for every source, then the range
  catch-up in `climatology.backfill`), so both support `olci` through one shared merge helper.

### 2. History and daily fetch (`dbw/climatology.py`)
- `olci` joins `BACKFILL_SOURCES`, so the daily run catches it up with VIIRS and SST.
- One-off on the VM: `dbw backfill --from 2019-06-06` for `olci` over all 13 boxes (plants and sentinel
  boxes), which also builds its `pctl` rows.

### 3. Rating (`dbw/assess.py`)
- New default mode `n20_else_dineof_else_olci`: score with N20; if grey, DINEOF; if grey, OLCI. A grey
  result from all three returns the N20 grey reason, as today.
- Sentinels, SST and percentiles keep coming from the same source that rates the plant (unchanged code
  path: `_score(source, ...)`).
- Existing modes `n20_else_dineof` and `dineof` stay. A new mode `olci` scores with OLCI only (for
  hindcasts).
- `score.py` (the rules and thresholds) is not changed.

### 4. Report (`dbw/report.py`, `dbw/locales/*.json`)
- The data sources the report loads include `olci` in the new mode.
- When OLCI rates a plant, the reason lines say so: a fallback line naming why N20 and DINEOF were not
  used, and a note line (new message code `olci_note`, in en/he/ar): "Backup satellite (Sentinel-3 OLCI),
  rated against its own seasonal history; not checked against the VIIRS feeds or measurements at the intake."
- The short Telegram text gets the same one-line note once, if any plant in it was rated by OLCI.

### 5. Tests (`tests/`)
- Pixel merge: both valid (mean), one valid, none valid, one dataset missing a day.
- Fallback chain: N20 valid → N20; N20 grey + DINEOF valid → DINEOF; both grey + OLCI valid → OLCI with the
  note; all grey → grey with the N20 reason.
- Existing modes give the same scores as before (existing tests keep passing).

### 6. Validation before go-live
- `dbw hindcast --mode olci` with leave-out percentiles:
  - the approved acceptance clause (Ashkelon and Ashdod or a Sorek box orange+ before 2026-08-30, Hadera
    below orange);
  - alarm days (yellow+, orange+) per plant per year, OLCI vs N20;
  - day grids for summer 2026 and Oct–Nov 2026, OLCI next to N20.
- The 2026-12-07 report as it would be sent, to Shay's chat only.
- Shay reviews and decides.

### 7. Go-live (after Shay says go)
- Commit and push from Windows; on the VM `git pull`, run the OLCI backfill, restart `dbw-bot`.
- Undo the pause: restore `schedule:` in `config.yaml`, `systemctl --user enable --now dbw-run.timer`,
  remove the PAUSED banner from the Hades skill.
- Send a short "we're back" message in he/en/ar; Shay sees the draft first.
- Update `docs/sources.md` and `docs/scoring.md`.

## Not in scope
- OLCI as a parallel second opinion, or ahead of DINEOF.
- The 300 m OLCI sector datasets (90-day rolling window).
- Any change to thresholds or rating rules.
