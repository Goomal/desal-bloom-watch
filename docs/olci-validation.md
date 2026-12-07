# OLCI backup source: validation (2026-12-07)

The decision this supports: whether to restart the daily report with OLCI as the last-backup source
(docs/scoring.md section 3a). Everything below ran on a copy of the live database (VM, 2026-12-07) with
`DBW_DB` pointing at the copy; the live system was not touched.

## History

`dbw backfill --from 2019-06-06 --sources olci`, all 13 boxes: about 1,200 (Mediterranean) to 1,900 (Red Sea)
daily values per box, 2019-06-07 to 2026-12-05, about 195 to 245 per plant per year. OLCI percentiles for every box.

The first pass stopped on read timeouts, and ERDDAP answered "no data" for Mediterranean windows in
2021-03..2022-12 that it serves fine later. Those windows are not marked as covered, so a second run of the same
command filled them. **Lesson for the live backfill: run it until a pass writes nothing new, then check the
per-year counts per box.**

## Hindcast, summer 2026 (the approved acceptance clause)

`dbw hindcast --mode olci --from 2026-08-20 --to 2026-09-10 --before 2026-08-30`, leave-out percentiles:

```
                 20 21 22 23 24 25 26 27 28 29 30 31 01 02 03 04 05 06 07 08 09 10
hadera            G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  R
sorek_a           G  G  G  G  O  G  G  G  G  G  G  G  G  R  R  R  R  R  R  R  R  R
palmachim         G  G  G  G  O  G  G  G  G  G  G  G  G  R  R  R  R  R  R  R  R  R
ashdod            G  G  G  G  G  G  G  G  G  G  G  G  G  R  R  R  R  R  R  R  R  R
ashkelon          G  G  G  G  G  G  G  G  G  R  R  R  R  R  R  R  .  R  R  R  R  R
western_galilee   G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G
eilat             G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G  G
```

**HINDCAST PASS**: Ashkelon red from 29 Aug, Sorek orange on 24 Aug, Hadera green until the 30 Aug cutoff.
The one-day orange at Sorek/Palmachim on 24 Aug comes before the bloom. Ashdod turns red on 2 Sep, after the
cutoff, as it did with VIIRS. Hadera red on 10 Sep is after the window the clause judges.

The same run with `--mode n20_else_dineof` on this copy is not a fair comparison for Hadera, Ashkelon and
Eilat: their VIIRS readings are stored only from 2026-08-28 (their VIIRS percentiles came from the bundled
export), so leave-out percentiles have no history and they read grey. The VIIRS hindcast that counts is the
one in docs/scoring.md section 7.

## OLCI against VIIRS, 2021-01-01..2026-11-18

Plants with full VIIRS history, leave-out percentiles, `n20_else_dineof` against `olci`, days both rated:

| plant | days | same level | VIIRS orange+ days | OLCI orange+ days | same day | within 3 days |
|---|---|---|---|---|---|---|
| Sorek A/B | 1946 | 88% | 91 | 96 | 41% | 60 of 97 |
| Palmachim | 1916 | 88% | 89 | 87 | 48% | 64 of 98 |
| Ashdod | 1915 | 88% | 97 | 97 | 42% | 57 of 108 |
| Western Galilee | 1902 | 90% | 84 | 51 | 29% | 45 of 96 |

- On ordinary days the two agree (88 to 90% the same level).
- OLCI raises about as many orange+ days as VIIRS, except Western Galilee (fewer).
- They do not pick the same alarm days: on a VIIRS orange+ day, OLCI is orange+ the same day 29 to 48% of
  the time, and within 3 days 47 to 65%. Half to two thirds of VIIRS alarms have an OLCI alarm near them;
  the rest of OLCI's alarms fall on days VIIRS called lower. Neither is ground truth.
- OLCI grey days: about 2 to 20% of days per plant-year in the Mediterranean, comparable to VIIRS.

Per plant and year (`scripts/olci_alarm_days.py n20_else_dineof,olci 2021 2026`; Y+ yellow-or-worse days,
O+ orange-or-worse, grey/days; 2026 to 6 Dec). Hadera, Ashkelon and Eilat have no VIIRS history in the copy, hence
all grey under `n20_else_dineof`:

```
plant            year             n20_else_dineof                        olci
                                Y+  O+  grey/days           Y+  O+  grey/days
hadera           2021              0   0  365/365             26   7   10/365
hadera           2022              0   0  365/365             14  11   47/365
hadera           2023              0   0  365/365             16   5   15/365
hadera           2024              0   0  366/366             22  15   14/366
hadera           2025              0   0  365/365             13   7   29/365
hadera           2026              0   0  340/340             26  16   66/340
sorek_a          2021             30   9    1/365             39  23    8/365
sorek_a          2022             49  24   16/365             13   7   50/365
sorek_a          2023             17   6   11/365             25  14   12/365
sorek_a          2024              8   2    9/366             11   5    8/366
sorek_a          2025             21  10    8/365             15   6   26/365
sorek_a          2026             78  46   20/340             51  43   54/340
sorek_b          2021             30   9    1/365             39  23    8/365
sorek_b          2022             49  24   16/365             13   7   50/365
sorek_b          2023             17   6   11/365             25  14   12/365
sorek_b          2024              8   2    9/366             11   5    8/366
sorek_b          2025             21  10    8/365             15   6   26/365
sorek_b          2026             78  46   20/340             51  43   54/340
palmachim        2021             25   7    1/365             27  11   12/365
palmachim        2022             50  21   17/365             19   9   66/365
palmachim        2023             23   6   11/365             28  15   12/365
palmachim        2024              9   1    9/366              9   4   10/366
palmachim        2025             26   6    8/365              9   3   30/365
palmachim        2026             88  57   21/340             55  47   58/340
ashdod           2021             22   7    1/365             43  20   14/365
ashdod           2022             32  18   17/365             17  14   53/365
ashdod           2023             12   5   16/365             17   9   13/365
ashdod           2024             10   3    9/366              9   2   13/366
ashdod           2025             27  12    8/365             17   8   26/365
ashdod           2026            103  63   20/340             57  45   65/340
ashkelon         2021              0   0  365/365             22  11   16/365
ashkelon         2022              0   0  365/365             14  13   75/365
ashkelon         2023              0   0  365/365             14  11   22/365
ashkelon         2024              0   0  366/366             15   9   15/366
ashkelon         2025              0   0  365/365             24   5   34/365
ashkelon         2026              0   0  340/340             61  59   78/340
western_galilee  2021             27  10    1/365             20  12   15/365
western_galilee  2022             11   2   18/365              7   2   47/365
western_galilee  2023             33  19   17/365             10   2   20/365
western_galilee  2024             90  61    9/366             46  27   25/366
western_galilee  2025             14   3    8/365             11   1   24/365
western_galilee  2026             18   1   19/340             16  11   64/340
eilat            2021              0   0  365/365              6   4    1/365
eilat            2022              0   0  365/365             12   4   42/365
eilat            2023              0   0  365/365             13  11    4/365
eilat            2024              0   0  366/366              2   1    0/366
eilat            2025              0   0  365/365              8   3   18/365
eilat            2026              0   0  340/340             41  41   51/340
```

## Autumn 2026 and today

With OLCI, the Mediterranean plants are rated on most days from 21 Oct to 3 Dec (mostly green; Ashkelon
red 18–24 Oct and 9 Nov, Western Galilee red 30 Nov–2 Dec). The newest OLCI slice is 4 Dec; with winter
cloud the Mediterranean boxes had no clear view on 4–6 Dec, so the 2026-12-07 report rates only Eilat
(green) and the rest stay grey, with the OLCI note at the end. Expect more grey days in winter than in summer.

## Open points for the go/no-go

1. Alarm-day agreement with VIIRS is moderate (above). OLCI is a reasonable backup, not a VIIRS twin.
2. Eilat has no VIIRS history in the database to compare with; OLCI shows orange+ episodes in Feb, Apr–Jul 2026.
3. Live go-live steps are in the spec, section 7. The live backfill needs repeated passes (above).
