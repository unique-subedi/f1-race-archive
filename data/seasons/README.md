# Seasons and race weekends

Every season from 1950 onward has a folder. Each completed Grand Prix has its own weekend folder with race and qualifying results, plus Sprint results and lap-level data where available. See the [first championship race](1950/01-great-britain/race/results.csv) and the [first Sprint](2021/10-great-britain/sprint/results.csv).

The archive contains **888,365 lap times from 813 Grands Prix**, from the 1982 South African Grand Prix through the 2026 Las Vegas Grand Prix, and **7,708 lap times from 30 Sprints**. F1DB supplies 22,790 Grand Prix pit stops across 618 Grands Prix. Jolpica supplies 174 Sprint pit stops. OpenF1 supplies 10,844 weather observations for 91 Grands Prix and 24 Sprints from 2023 onward.

| Sprint seasons | Sessions | Timed laps | Laps with a position |
| --- | ---: | ---: | ---: |
| 2021–2022 | 6 | 117 | 0 |
| 2023 | 6 | 576 | 480 |
| 2024–2026 | 18 | 7,015 | 7,015 |

The 2021–2022 Sprint records are mostly fastest laps. The 2023 records vary by session. For Grands Prix there are 16 timed laps without a position. The [lap coverage index](../lap_coverage.csv) records timed laps, missing positions, the classification’s total credited laps, and the pit-stop source for each session. The [weather coverage index](../weather_coverage.csv) includes the OpenF1 session key and rainfall sample counts.

## Historical coverage

[Grand Prix results back to 1950](../grand_prix_results.csv) include the grid, classification, and available qualifying and finish timing. Race lap timing and running positions begin with [South Africa 1982](1982/01-south-africa/race). TracingInsights supplies 248,087 laps from 224 Grands Prix in 1982–1995, including 191 races before 1994. Some individual laps are missing. Use the event coverage index to check credited and timed lap counts before comparing races.

[Donington 1993](1993/03-europe/race) includes all 76 of Senna’s timed laps. The historical lap source does not supply pit-stop detail. The Grand Prix pit-stop feed starts in 1994, so pre-1994 laps carry blank stop counts.

## Read a weekend

Each folder is organized as `data/seasons/<season>/<round>-<grand-prix>/<race-or-sprint>/`. Use `event_id` and `driver_id` to join the files to the [Grand Prix results](../grand_prix_results.csv) or [Sprint results](../sprint_results.csv).

| File | What it records |
| --- | --- |
| `results.csv` | Grand Prix race and main qualifying results in `race/`. Sprint classification in `sprint/`. |
| `qualifying_sessions.csv` | Additional qualifying records when available. Historical sessions and pre-qualifying are in `race/`. Standalone Sprint qualifying is in `sprint/`. |
| `laps.csv` | One row per driver and numbered lap with a lap time in milliseconds, the recorded running position at the timing line, and the pit-stop count on that lap where known. |
| `pit_stops.csv` | One row per recorded stop, with a driver, stop number, reported lap and recorded duration in milliseconds where available. The duration may include time in the pit lane. |
| `drivers.csv` | Coverage by driver, including the number of timed laps, number of pit-stop rows found, and the source’s reported total stops when available. |
| `weather.csv` | UTC observations with air and track temperature in °C, humidity in percent, pressure in mbar, and wind speed and direction in m/s and degrees. `rainfall` is the source’s rain flag. |

A positive `recorded_pit_stops` means the driver has pit-stop records. A zero in `reported_pit_stops` means the source reports that the driver made zero stops in a Grand Prix with pit-stop detail. A blank reported total leaves the driver's full stop count unknown, including for Sprints. On a lap, a blank `pit_stop_count` likewise means unknown. The weather feed starts at the nominal session start. A zero rainfall flag means the sensor reported no rain at that observation. Standing water can persist after the rain has stopped.

The position is a lap-line snapshot. Drivers can pass or enter and exit the pits between snapshots. The lap number is each driver’s own, so the same numbered lap for different drivers may occur at different times. Final classification can change after penalties, disqualifications or timing corrections. For example, the archive preserves 19 laps timed for Gabriel Bortoleto in the 2026 Miami Sprint before his post-race disqualification, and it preserves the recorded laps after the cutoff applied to the 2014 Chinese Grand Prix classification. [FIA Miami provisional Sprint classification](https://www.fia.com/system/files/decision-document/2026_miami_grand_prix_-_provisional_sprint_classification.pdf), [FIA Miami decision](https://www.fia.com/system/files/decision-document/2026_miami_grand_prix_-_infringement_-_car_5_-_technical_non-conformity_engine_intake_air_pressure.pdf), [Formula 1 China classification](https://www.formula1.com/en/results/2014/races/901/china/race-result).

## Rebuild or extend the archive

Run the builders from the repository root with Python 3.9 or later. `build_data.py` writes the archive-wide results and each weekend’s results from the same source rows.

```sh
python3 scripts/build_data.py
python3 scripts/build_lap_data.py
python3 scripts/build_race_weather.py
python3 scripts/verify_lap_data.py
```

Pass `--season 2025 --round 12` to either timing or weather builder to update one weekend, or pass only `--season` to update a season. The builders merge coverage by event and session and write the selected tables into their weekend folders. To add newly completed weekends, update the pinned F1DB release and checksum in `scripts/build_data.py`, rebuild the results and use a fresh source cache if the cached snapshot predates the weekend.

Pass `--offline` to use existing caches in `.cache/source-audit` and `.cache/openf1`. The historical timing input is pinned by Git revision and checksum. Jolpica’s delayed dump URL and the OpenF1 endpoints can return revised data over time. To rebuild this snapshot byte for byte, use the matching cached inputs. Both builders support `--output-dir` for testing.

## Validation

The verifier checks that each weekend’s results match the archive-wide tables. It also checks the event and driver joins, uniqueness, pit flags, coverage totals and weather timestamps. Every Grand Prix pit-stop record reconciles with F1DB’s reported driver totals. The archive treats race-wide zero totals without detail as unknown. Contemporary reports document stops at the 1994 Monaco and 1997 Italian Grands Prix, where the F1DB export gives the entire field zero. [1994 Monaco race report](https://www.motorsportmagazine.com/archive/article/june-1994/22/a-weekend-to-be-endured/), [1997 Italian Grand Prix race replay](https://www.youtube.com/watch?v=mL4iYYykf9U).

The historical timing matched 4,997 of 5,080 F1DB fastest-lap entries with a recorded lap number to the millisecond. Of the rest, 72 differed and 11 were absent. All 76 Senna lap times at Donington agree with the independent Atlas F1 table. Piquet’s **1:33.699 on lap 5** in Austria in 1982 also matches Formula 1’s archive. [Atlas F1 Donington timings](https://www.atlasf1.com/0000/laptimes.html?raceid=2), [Formula 1 Austria fastest lap](https://www.formula1.com/en/results/1982/races/449/austria/fastest-laps).

The source contains two overlapping timing series for the 1988 and 1989 Brazilian Grands Prix. The build retains the first record for each driver and lap in both races. Those records sum to the published finish times of Prost and Berger in 1988 and Mansell and Prost in 1989. The build parses the source’s displayed timing string, which avoids occasional one-millisecond truncation in its companion integer column. [1988 Brazil result](https://www.formula1.com/en/results/1988/races/527/brazil/race-result), [1989 Brazil result](https://www.formula1.com/en/results/1989/races/543/brazil/race-result).

For 1996 onward, 11,513 of 11,846 F1DB fastest-lap entries with a recorded lap number matched Jolpica to the millisecond. Of the rest, 292 differed and 41 were absent. Published lap and classification totals can disagree, including the post-race changes described above.

At Silverstone in 2025, Piastri’s **1:29.337 on lap 51**, the **Verstappen–Piastri–Norris order after lap 1**, and Hamilton’s **28.917 s and 29.127 s** pit-lane times on laps **11 and 41** match the official timing. The OpenF1 track-temperature range of **20.0–29.6°C** matches the FIA weather report. The air-temperature ranges differ slightly, with OpenF1 showing **16.0–19.6°C** and the FIA report showing **16.3–19.8°C**. [Formula 1 fastest laps](https://www.formula1.com/en/results/2025/races/1277/great-britain/fastest-laps), [FIA lap chart](https://www.fia.com/sites/default/files/2025_12_gbr_f1_r0_timing_racelapchart_v01.pdf), [FIA pit-stop summary](https://www.fia.com/sites/default/files/2025_12_gbr_f1_r0_timing_racepitstopsummary_v01.pdf), [FIA weather report](https://www.fia.com/sites/default/files/2025_12_gbr_f1_r0_timing_raceweatherreport_v01.pdf).

## Sources and acknowledgments

- **TracingInsights RaceData and James Trotman** supply 1982–1995 lap times and positions. RaceData credits Trotman’s Kaggle dataset and publishes the input under CC0 1.0. The historical input is pinned at Git revision `41ab91c48792bfd6e81ccb8c4458d881d3133ef1` with SHA-256 `4845edb0059188e78f20400e564e9d8262fda6e7bc26811f241232a22bd7a390`. [RaceData and license](https://github.com/TracingInsights/RaceData#license), [pinned CSV](https://github.com/TracingInsights/RaceData/blob/41ab91c48792bfd6e81ccb8c4458d881d3133ef1/f1db-csv/f1db-races-lap-times.csv), [Trotman dataset](https://www.kaggle.com/datasets/jtrotman/formula-1-race-data).
- **The Jolpica-F1 contributors and Ergast** supply Grand Prix lap timing and running positions from 1996 onward and Sprint lap timing and positions, and the Sprint pit-stop records. The build uses the November 9, 2026 delayed CSV dump with SHA-256 `d322ad30ece51acc51c724cfaed02beaaf03193e3ea98d67fd77fc1f5d7160fc`. The Grand Prix lap API supplements the dump for the 2026 Las Vegas Grand Prix. The derived lap timing, running positions and Sprint pit-stop data carry Jolpica’s **CC BY-NC-SA 4.0** terms. [Jolpica project](https://github.com/jolpica/jolpica-f1), [dump documentation](https://github.com/jolpica/jolpica-f1/blob/main/docs/database_dumps.md), [lap endpoint](https://github.com/jolpica/jolpica-f1/blob/main/docs/endpoints/laps.md), [terms](https://github.com/jolpica/jolpica-f1/blob/main/TERMS.md).
- **Marcel Overdijk and the F1DB contributors** supply the Grand Prix pit-stop feed and totals, event and driver identifiers, and classifications used for joins and checks. The pinned release is `v2026.21.0`; the F1DB data is **CC BY 4.0**. [F1DB release](https://github.com/f1db/f1db/releases/tag/v2026.21.0), [license](https://creativecommons.org/licenses/by/4.0/).
- **OpenF1** supplies weather and session identifiers. The builders associate a Grand Prix by its date and associate a Sprint by its weekend and date where available. OpenF1 provides the data for noncommercial analysis and fan engagement. [OpenF1](https://openf1.org/), [weather API](https://openf1.org/docs/#weather).
- **Formula 1 and the FIA** publish the official timing sheets, classifications, decisions and weather reports linked in the validation section. [Formula 1 results](https://www.formula1.com/en/results), [FIA championship documents](https://www.fia.com/documents).
