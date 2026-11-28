# F1 Race Archive

Explore **1,170 World Championship Grands Prix** from the 1950 British Grand Prix through the 2026 Las Vegas Grand Prix. The CSVs bring together driver, team, qualifying rank and best lap, starting grid, race finish, and time behind the winner. The archive includes the 11 Indianapolis 500s that counted towards the championship from 1950 to 1960.

| File | Contents |
| --- | --- |
| [Grand Prix results](data/grand_prix_results.csv) | Main qualifying and race results on the same row where both exist |
| [Additional qualifying sessions](data/qualifying_sessions.csv) | Separate historical qualifying rounds, pre-qualifying and sprint qualifying as available |
| [Sprint results](data/sprint_results.csv) | Sprint grids, finishes and timing |
| [Seasons and race weekends](data/seasons/README.md) | Results from 1950 onward, plus lap times, running positions, pit stops and weather where available |
| [First findings](FINDINGS.md) | Grid position, qualifying pace, winning margins and a year-by-year driver versus constructor comparison |
| [Champions and race-time dominance](CHAMPIONS.md) | Early-career percentiles, championship timing replays, and season and career dominance |
| [Next-race predictions](analysis/selected-xgboost/README.md) | Selected XGBoost model, all input features, and full rolling backtest metrics. [Training data and scripts](modeling/README.md) |
| [Source verification](VERIFICATION.md) | Jolpica comparisons and checks against Formula 1 and FIA classifications |
| [Sources and acknowledgments](ATTRIBUTION.md) | Credits, source links and data licenses |

### A weekend in the data

2026 Las Vegas Grand Prix. Kimi Antonelli qualified first and received a grid penalty. Max Verstappen started first and won. [Qualifying](https://www.formula1.com/en/results/2026/races/1300/aa/qualifying), [starting grid](https://www.formula1.com/en/results/2026/races/1300/las-vegas/starting-grid), [race result](https://www.formula1.com/en/results/2026/races/1300/las-vegas/race-result).

| Driver | Team | Qualified | Best lap | Grid | Finish | Gap |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Kimi Antonelli | Mercedes | 1 | 1:33.893 | 6 | 4 | +2.574 s |
| Max Verstappen | Red Bull | 2 | 1:34.151 | 1 | 1 | 0.000 s |
| Lando Norris | McLaren | 4 | 1:34.244 | 3 | 2 | +0.639 s |

### Reading the CSVs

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

### Rebuild the data and report

Run these commands with Python 3.9 or later. The first command downloads the pinned F1DB ZIP and verifies its checksum. Pass `--archive /path/to/f1db-csv.zip` to reuse a local copy.

```sh
python3 scripts/build_data.py
python3 scripts/analyze.py
```

The year-by-year comparison has a [model and chart reproduction guide](FINDINGS.md#reproduce-the-chart-and-scores). The championship and dominance analyses have [separate reproduction commands](CHAMPIONS.md#reproduce-the-analyses).

Open the CSVs in a spreadsheet or load them in Python. For example, this prints the 2026 Grand Prix wins.

```python
import csv

with open("data/grand_prix_results.csv", encoding="utf-8", newline="") as handle:
    for row in csv.DictReader(handle):
        if row["season"] == "2026" and row["race_rank"] == "1":
            print(row["grand_prix"], row["driver"], row["team"])
```

### Data attribution

The CSVs are derived from **F1DB v2026.21.0** by Marcel Overdijk and contributors under CC BY 4.0. **Jolpica-F1** supplied the broad cross-check, and official **Formula 1** and **FIA** classifications supplied spot checks and evidence for two qualifying corrections. [Full acknowledgments](ATTRIBUTION.md), [F1DB release](https://github.com/f1db/f1db/releases/tag/v2026.21.0), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), [verification report](VERIFICATION.md).
