# Next-Grand-Prix ranking models

The models issue a ranked driver list immediately after the preceding Grand Prix, using the archive through that weekend and the scheduled circuit. The [walk-forward results](../analysis/walk-forward/README.md) compare a last-race baseline with six pairwise rankers.

| Directory | Contents |
| --- | --- |
| [`data/`](../data/) | Collected race archive and source-derived records |
| [`modeling/`](.) | Model code, dependencies, and prepared features and labels |
| [`scripts/`](../scripts/) | Command-line entry points for data preparation, model fitting and evaluation |
| [`analysis/`](../analysis/) | Evaluation reports and forecast outputs |

## Run from the repository root

Use Python 3.12 for the published environment. On macOS, XGBoost also needs the OpenMP runtime, available through `brew install libomp`. [XGBoost installation guide](https://xgboost.readthedocs.io/en/stable/install.html).

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r modeling/requirements.txt

# Optional. Regenerate the checked-in training CSVs from the race archive.
python scripts/prepare_ranking_data.py

# Fit one model at every historical cutoff and evaluate the next race.
python scripts/backtest_rankings.py --model linear-pairwise --output-dir /tmp/f1-linear-backtest

# Reproduce the published seven-model comparison, with one worker per model.
python scripts/backtest_rankings.py --jobs 7

# Fit one cutoff and export its ranked drivers. The example targets 2026 Las Vegas.
python scripts/fit_ranking_model.py --model linear-pairwise --event-id 1170 \
  --output /tmp/las-vegas-forecast.csv
```

By default, backtest outputs go to `analysis/walk-forward/`. Add `--output-dir` to the backtest to keep an individual experiment separate, `--first-year` to change the test start, or `--limit` for a short test. Use the model IDs `last-race`, `linear-pairwise`, `xgboost`, `xgboost-history`, `rnn`, `lstm`, and `transformer`. Add `--training-data` to fit or evaluate any compatible prepared snapshot.

Once a weekend’s results are in the archive, supply the next scheduled race to produce a forecast without labels. This example uses the archive through 2026 Las Vegas. The arguments are the event ID, season, round, Grand Prix name, and circuit ID. Omitting `--event-id` when fitting selects the last prepared snapshot.

```sh
python scripts/prepare_ranking_data.py --output-dir /tmp/f1-next \
  --next-race 1171 2026 22 'Qatar Grand Prix' lusail
python scripts/fit_ranking_model.py --model linear-pairwise \
  --training-data /tmp/f1-next --output /tmp/next-race-forecast.csv
```

## Reuse the training data

- [Features](training-data/race_rank_features.csv) has one row per forecast candidate per target race. `issued_after_event_id` identifies the last completed Grand Prix available at prediction time. `event_id` identifies the target race. Team assignments come from the preceding weekend. Target season, round, race name and circuit identify the scheduled event.
- [Results](training-data/race_rank_results.csv) has one row per actual starter per target race in published order, including retirees and disqualified starters. `rank` is the 1-based row order of starters in the archive. Historical results can order tied retirees by source order. New targets can have features before their result rows exist.
- Join on `(event_id, driver_id)` to compare a candidate with its observed result. Train only on events observed by `issued_after_event_id`. A matched within-race pair supplies a label of 1 if the first driver finished ahead and 0 otherwise. Drivers missing from either side supply no pair for that race.

| Feature columns | Meaning at the forecast cutoff |
| --- | --- |
| `x_last_finish` | Previous weekend’s result order among forecast candidates, scaled from 1 for the first driver to 0 for the last |
| `x_team_finish`, `x_team_qualifying`, `x_team_qualifying_gap` | Constructor’s recent mean finish percentile, qualifying percentile, and percentage advantage relative to the fastest recorded qualifier. The qualifying gap is zero at the fastest time and capped at −8 percentage points for slower times. |
| `x_elo` | Sum of the constructor and driver ratings, updated after each completed race from predicted versus observed pairwise results |
| `x_driver_finish_vs_team`, `x_driver_qualifying_vs_team` | Driver’s recent finish and qualifying percentile relative to the constructor’s other observations, measured against the constructor mean for that weekend |
| `x_team_mechanical_retirement` | Constructor’s recent fraction of starters who retired for reasons matching the mechanical failure list |
| `x_team_circuit_finish`, `x_team_circuit_qualifying` | Constructor’s finish and qualifying percentiles at past visits to the upcoming circuit, relative to its form before those visits. Multiplied by `visits / (visits + 3)`. |
| `x_team_race_lap_pace`, `x_driver_race_lap_vs_team` | Constructor’s recent race-lap advantage over the field median and the driver’s advantage relative to the constructor’s mean |
| `x_season_opener` | 1 when the target and cutoff belong to different seasons, 0 otherwise |

Recent form weights the new observation at 35%. After a season’s first race is observed, the previous constructor form enters the new season at half weight toward the priors, constructor Elo at 55%, driver Elo at 80%, and constructor lap pace at 50%. Race-lap pace uses each driver’s median percentage advantage over the median time on the same lap. It filters the opening lap, recorded pit laps and their adjacent laps, unusually slow laps, and laps beyond a driver’s credited distance. Disqualified drivers are excluded from pace estimates. Eight drivers are required for a lap median and eight usable laps for a driver estimate. Missing qualifying or lap observations retain prior estimates. [Feature implementation](../scripts/backtest_race_predictions.py).

For the history models, the loader builds a six-step sequence ending at the current cutoff. Each earlier step is the same driver’s saved feature snapshot from that cutoff. An absent driver has zeros and a presence indicator of 0 for that step. The same data is flattened for `xgboost-history`. [Dataset loader](dataset.py).

The score export includes a driver’s centered ranking score and `implied_beat_fraction`, the mean of `sigmoid(score_i - score_j)` over all other forecast candidates. A value of 0.7 implies beating 70% of the modeled rivals on average under that score transformation. These values are uncalibrated and describe beating rivals. [Ranker implementation](rankers.py).
