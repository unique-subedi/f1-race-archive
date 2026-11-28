# Data reference

The archive covers 1,170 completed World Championship Grands Prix, from the 1950 British Grand Prix through 2026 Las Vegas. It includes the 11 Indianapolis 500s that counted toward the championship from 1950 through 1960.

## Tables

| Data | Contents |
| --- | --- |
| [Grand Prix results](grand_prix_results.csv) | Main qualifying and race classifications, qualifying laps, starting positions and gaps |
| [Grand Prix circuit layouts](grand_prix_circuits.csv) | F1DB layout ID, length, turn count and circuit type for each event, including scheduled events in the source |
| [Grand Prix driver points](grand_prix_driver_points.csv) | Awarded Grand Prix points per entry, including historical shared-car records |
| [Additional qualifying sessions](qualifying_sessions.csv) | Historical qualifying rounds, pre-qualifying and standalone Sprint qualifying |
| [Sprint results](sprint_results.csv) | Sprint starting grids, finishing positions and timing |
| [Season and weekend folders](seasons/README.md) | Per-session results, running positions, laps, stops and weather where available |

See the [coverage and rebuilding notes](seasons/README.md) for lap and timing sources. [Source verification](../VERIFICATION.md) · [Attribution and licenses](../ATTRIBUTION.md)

## A weekend in the data

2026 Las Vegas Grand Prix. Kimi Antonelli qualified first and received a grid penalty. Max Verstappen started first and won. [Qualifying](https://www.formula1.com/en/results/2026/races/1300/aa/qualifying), [starting grid](https://www.formula1.com/en/results/2026/races/1300/las-vegas/starting-grid), [race result](https://www.formula1.com/en/results/2026/races/1300/las-vegas/race-result).

| Driver | Team | Qualified | Best lap | Grid | Finish | Gap |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Kimi Antonelli | Mercedes | 1 | 1:33.893 | 6 | 4 | +2.574 s |
| Max Verstappen | Red Bull | 2 | 1:34.151 | 1 | 1 | 0.000 s |
| Lando Norris | McLaren | 4 | 1:34.244 | 3 | 2 | +0.639 s |

## Reading the CSVs

| Columns | Meaning |
| --- | --- |
| `event_id`, `driver_id`, `team_id` | F1DB identifiers. The team label is the constructor name. |
| `race_date`, `qualifying_date`, `session_date`, `sprint_date` | Dates as supplied by F1DB. An event can fall on a different local calendar date. |
| `qualifying_rank`, `grid_rank`, `race_rank` | Numeric positions in the qualifying classification, starting grid and final race classification. |
| `qualifying_result`, `grid_result`, `race_result` | Source position or status, such as `PL` for pit-lane start, `DNF` for did not finish or `DSQ` for disqualified. |
| `qualifying_best_lap_ms` | Fastest documented single lap. For knockout formats this is the minimum recorded Q1, Q2 and Q3 time. |
| `qualifying_classification_ms`, `q1_ms`, `q2_ms`, `q3_ms` | Source classification and stage times where available. Classification time can be the sum of several laps. |
| `race_elapsed_ms`, `gap_to_winner_ms`, `laps_behind` | Recorded elapsed time, time gap to the classified winner, and lap deficit. Numeric timing is in milliseconds. |
| `qualifying_car_number`, `race_car_number`, `shared_car` | Entry details that preserve car changes, multiple entries and historical shared drives. |

Blank cells indicate unavailable or inapplicable values. Lapped results use the source lap deficit. A winner has a zero gap. For other ranked drivers, the gap uses recorded elapsed time relative to the classified winner when both times exist, and the source gap otherwise. The winning elapsed time can be blank on a shared-drive row.

For 2005 aggregate qualifying, the best single lap comes from the separate sessions when available. Indianapolis four-lap totals are preserved as classification times. The archive has a main qualifying classification for every included event. Separate historical session breakdowns and individual lap times have gaps in the source.

The main file matches each race and qualifying entry by event, driver, constructor and car number where possible. A unique driver and constructor match allows for a car-number change. An entry with only a race or qualifying result stays in the dataset. On 2021–2022 sprint weekends, Friday qualifying appears in the main file and the sprint appears in the sprint file. Standalone sprint qualifying appears in the additional qualifying file.

## Rebuild the archive

Run these commands with Python 3.9 or later. The first command downloads the pinned F1DB ZIP and verifies its checksum. Pass `--archive /path/to/f1db-csv.zip` to reuse a local copy.

```sh
python3 scripts/build_data.py
python3 scripts/analyze.py
```

The year-by-year comparison has a [model and chart reproduction guide](../FINDINGS.md#reproduce-the-chart-and-scores). The championship and dominance analyses have [separate reproduction commands](../CHAMPIONS.md#reproduce-the-analyses).

Open the CSVs in a spreadsheet or load them in Python. For example, this prints the 2026 Grand Prix wins.

```python
import csv

with open("data/grand_prix_results.csv", encoding="utf-8", newline="") as handle:
    for row in csv.DictReader(handle):
        if row["season"] == "2026" and row["race_rank"] == "1":
            print(row["grand_prix"], row["driver"], row["team"])
```
