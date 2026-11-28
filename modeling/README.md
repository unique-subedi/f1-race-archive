# Next-Grand-Prix ranking models

The default forecast uses one XGBoost model, `xgboost-head-to-head-dynamics-auc`, with 20 prior driver meetings. It refits on the preceding 120 completed Grands Prix, scores driver matchups, then ranks the field by each driver's average score against its rivals. The first driver in that order is the winner pick. The matchup scores are uncalibrated. On 2018–2025, this single model reached **0.8095 matchup AUC** and **87/173 winner picks (50.3%)**. On the full 686-race backtest it reached **0.77170 AUC** and **271/686 winner picks (39.5%)**. [Selected model, all 82 inputs and complete metrics](../analysis/selected-xgboost/README.md).

The models issue a ranked driver list immediately after the preceding Grand Prix, using the archive through that weekend and the scheduled circuit. The [five-race finish history experiment](../analysis/finish-history/README.md) reruns the [original walk-forward comparison](../analysis/walk-forward/README.md) with the last five official positions for each driver. The [head-to-head experiment](../analysis/head-to-head/README.md) adds past meetings between each pair. The [window comparison](../analysis/head-to-head-windows/README.md) tests how many recent meetings to use. The [XGBoost comparison](../analysis/xgboost-head-to-head/README.md) fits boosted trees on those pair inputs, and the [sequential comparison](../analysis/sequence-head-to-head/README.md) tests GRU, temporal convolution, and Transformer encoders with and without extra context.

The [XGBoost feature expansion](../analysis/xgboost-feature-expansion/README.md) compares race form and matchup context as independent feature additions. The [constructor history experiment](../analysis/xgboost-constructor-history/README.md) adds points-based team ranks and head-to-head results.

The [2000–2025 AUC search](../analysis/xgboost-auc-search/README.md) tests time-decayed performance estimates, race recency weights, deeper trees, a within-race ranking objective, and a separate reliability model. The [full backtest](../analysis/xgboost-auc-search-full/README.md) evaluates the same variants from 1990 through 2026 Las Vegas.

The [winner and head-to-head targets](../analysis/forecast-targets/README.md) compare winner-trained models, a constructor-first winner model, and a pair model weighted toward the front of the field. The [winner profiles](training-data/race_rank_winner_profile.csv) contain the historical win, podium, and pole features for those models.

The [circuit pace comparison](../analysis/circuit-pace/README.md) trains winner and pairwise models on the same car, driver and circuit features. Use `--model circuit-pace-winner` to export a win probability for each driver or `--model circuit-pace-pairwise` to rank the field using pairwise training. Both use the [prepared circuit pace table](training-data/race_rank_circuit_pace.csv). Set `--rank-history N` to add recent [driver ranks](training-data/race_rank_recent_ranks.csv) and [points-based constructor ranks](training-data/race_rank_constructor_history.csv), or `--circuit-finish-history K` to add the driver's previous classified finishes at the target circuit. The comparison tests calendar and circuit windows of five and three.

Use `--expected-grid` to add the [projected qualifying order and front-row chances](training-data/race_rank_expected_grid.csv) or `--traffic-pace` to add [estimated losses when following another car](training-data/race_rank_traffic_pace.csv). The flags work with the circuit models and can be combined.

Use `--win-momentum` to add [smoothed recent wins](training-data/race_rank_win_momentum.csv). The fitted model learns how those inputs contribute to its scores. `--model circuit-pace-xgboost-winner --win-momentum` fits the winner-trained XGBoost variant in the [adaptation comparison](../analysis/circuit-pace/ADAPTATION.md#learned-win-momentum).

The [learned constructor-first model](../analysis/circuit-pace/ADAPTATION.md#learned-constructor-first-model) is selectable as `--model circuit-pace-team-winner`. It estimates the constructor's win probability and each driver's share of that probability. It accepts `--win-momentum` and the other optional circuit pace inputs.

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

# Backtest the selected XGBoost model at every cutoff from 1990.
python scripts/backtest_rankings.py

# Fit one cutoff and export rankings and head-to-head scores.
python scripts/fit_ranking_model.py --event-id 1170 \
  --output /tmp/las-vegas-forecast.csv --matchups-output /tmp/las-vegas-matchups.csv
```

The default backtest writes to `analysis/selected-xgboost/`. Use `--output-dir` for separate experiments, `--first-year` and `--last-year` to set the evaluation period, or `--limit` for a short run. Both commands accept `--training-data` to select prepared inputs, and `--head-to-head-meetings` to override the model's window. The prepared data covers up to 30 driver meetings. Use `python scripts/prepare_ranking_data.py --max-head-to-head-meetings N` for longer windows.

## Reproduce earlier comparisons

Select benchmark models explicitly with `--model`. The original seven rankers can be run with or without the five driver finish inputs.

```sh
# Compare all seven models with five recent finishing positions per driver.
python scripts/backtest_rankings.py --model last-race --model linear-pairwise --model xgboost \
  --model xgboost-history --model rnn --model lstm --model transformer --jobs 7

# Reproduce the original comparison without the five position inputs.
python scripts/backtest_rankings.py --model last-race --model linear-pairwise --model xgboost \
  --model xgboost-history --model rnn --model lstm --model transformer --jobs 7 --without-finish-history

# Compare the two linear rankers on the same rolling cutoffs.
python scripts/backtest_rankings.py --model linear-pairwise --model linear-head-to-head --jobs 2

# Reproduce the head-to-head window comparison.
python scripts/backtest_rankings.py --model linear-head-to-head --head-to-head-meetings 5 --head-to-head-meetings 10 \
  --head-to-head-meetings 15 --head-to-head-meetings 20 --head-to-head-meetings 30 --jobs 5

# Compare both XGBoost approaches at the same race cutoffs.
python scripts/backtest_rankings.py --model xgboost --model xgboost-head-to-head \
  --head-to-head-meetings 5 --head-to-head-meetings 10 --head-to-head-meetings 15 \
  --head-to-head-meetings 20 --head-to-head-meetings 30 --jobs 6

# Compare the baseline XGBoost model with both new feature bundles.
python scripts/backtest_rankings.py --model xgboost-head-to-head --model xgboost-head-to-head-context \
  --model xgboost-head-to-head-form --model xgboost-head-to-head-full --head-to-head-meetings 20 --jobs 4

# Add points-based constructor histories to XGBoost.
python scripts/backtest_rankings.py --model xgboost-head-to-head-teams --model xgboost-head-to-head-all \
  --head-to-head-meetings 20 --constructor-history 5 --jobs 2

# Reproduce the sequential model and feature comparison.
python scripts/backtest_rankings.py --model gru-head-to-head --model tcn-head-to-head \
  --model gru-head-to-head-context --model tcn-head-to-head-context \
  --model transformer-head-to-head --model transformer-head-to-head-context \
  --head-to-head-meetings 20 --jobs 6

# Export rankings and both historical and predicted matchup probabilities.
python scripts/fit_ranking_model.py --model linear-head-to-head --head-to-head-meetings 20 --event-id 1170 \
  --output /tmp/las-vegas-forecast.csv --matchups-output /tmp/las-vegas-matchups.csv
```

The seven-model comparisons write to `analysis/finish-history/` and `analysis/walk-forward/`, respectively. Head-to-head comparisons use their respective report directories. The earlier head-to-head models use five recent meetings unless a window is specified. Backtests can repeat `--head-to-head-meetings` to compare multiple windows.

The points-based constructor models use `--constructor-history K` for both the recent team ranks and the pair’s recent constructor meetings. Their default is five and the prepared data supports up to ten. `python scripts/prepare_ranking_data.py --max-constructor-history K` prepares longer windows from [the Grand Prix points source extract](../data/grand_prix_driver_points.csv), which `scripts/build_data.py` builds from the pinned F1DB release.

Once a weekend’s results are in the archive, supply the next scheduled race to produce a forecast without labels. This example uses the archive through 2026 Las Vegas. The arguments are the event ID, season, round, Grand Prix name, and circuit ID. Omitting `--event-id` when fitting selects the last prepared snapshot.

```sh
python scripts/prepare_ranking_data.py --output-dir /tmp/f1-next \
  --next-race 1171 2026 22 'Qatar Grand Prix' lusail
python scripts/fit_ranking_model.py --training-data /tmp/f1-next --output /tmp/next-race-forecast.csv \
  --matchups-output /tmp/next-race-matchups.csv
```

## Reuse the training data

- [Features](training-data/race_rank_features.csv) has one row per forecast candidate per target race. `issued_after_event_id` identifies the last completed Grand Prix available at prediction time. `event_id` identifies the target race. Team assignments come from the preceding weekend. Target season, round, race name and circuit identify the scheduled event.
- [Matchups](training-data/race_rank_matchups.csv) has one row per unordered driver pair and target race, with `driver_1_id` sorting before `driver_2_id`. It includes up to 30 recent meetings and who finished ahead, career wins for each driver against the other, and the smoothed historical probability that driver 1 finishes ahead. Join it to the features on the target race and each driver ID.
- [Driver context](training-data/race_rank_driver_context.csv) adds prior starts overall, with the forecast constructor, and at the target circuit, plus prior finish percentile at the circuit and a recent classification rate. The `-context` models and `xgboost-head-to-head-full` load these inputs and derive extra pair features from the matchup table. [Definitions](../analysis/sequence-head-to-head/README.md#added-features).
- [Race form](training-data/race_rank_race_form.csv) adds prior qualifying and finishing percentiles, gains in finish percentile relative to qualifying, distance completed, finish trend and volatility, and records against teammates. The `-form` and `-full` XGBoost models load these inputs. [Definitions](../analysis/xgboost-feature-expansion/README.md#features).
- [Performance dynamics](training-data/race_rank_performance_dynamics.csv) adds short and long qualifying, finish and reliability estimates, clean-lap pace, and driver-relative, season and circuit estimates. [Classification labels](training-data/race_rank_classification.csv) record whether each actual starter received an official numeric result. The reliability model fits these labels in its rolling training window. [AUC experiment definitions](../analysis/xgboost-auc-search/README.md#what-changed).
- [Constructor history](training-data/race_rank_constructor_history.csv) stores prior Grand Prix points, team ranks, and field sizes. [Constructor matchups](training-data/race_rank_constructor_matchups.csv) stores recent and career comparisons for pairs of teams. The `-teams` and `-all` XGBoost models use these inputs. The `-all` model also loads race form and driver and pair context. [Definitions](../analysis/xgboost-constructor-history/README.md#points-and-ranks).
- [Results](training-data/race_rank_results.csv) has one row per actual starter per target race in published order, including retirees and disqualified starters. `rank` is the 1-based row order of starters in the archive. Historical results can order tied retirees by source order. New targets can have features before their result rows exist.
- Join on `(event_id, driver_id)` to compare a candidate with its observed result. Train only on events observed by `issued_after_event_id`. A matched within-race pair supplies a label of 1 if the first driver finished ahead and 0 otherwise. Drivers missing from either side supply no pair for that race.

| Feature columns | Meaning at the forecast cutoff |
| --- | --- |
| `x_last_finish` | Previous weekend’s result order among forecast candidates, scaled from 1 for the first driver to 0 for the last |
| `x_finish_position_lag_1` through `x_finish_position_lag_5` | Official numeric finish at each of the preceding five Grands Prix. Lag 1 is the latest race. Each missing position stays blank in the CSV and is encoded as zero with a separate availability flag at fit time. |
| `x_team_finish`, `x_team_qualifying`, `x_team_qualifying_gap` | Constructor’s recent mean finish percentile, qualifying percentile, and percentage advantage relative to the fastest recorded qualifier. The qualifying gap is zero at the fastest time and capped at −8 percentage points for slower times. |
| `x_elo` | Sum of the constructor and driver ratings, updated after each completed race from predicted versus observed pairwise results |
| `x_driver_finish_vs_team`, `x_driver_qualifying_vs_team` | Driver’s recent finish and qualifying percentile relative to the constructor’s other observations, measured against the constructor mean for that weekend |
| `x_team_mechanical_retirement` | Constructor’s recent fraction of starters who retired for reasons matching the mechanical failure list |
| `x_team_circuit_finish`, `x_team_circuit_qualifying` | Constructor’s finish and qualifying percentiles at past visits to the upcoming circuit, relative to its form before those visits. Multiplied by `visits / (visits + 3)`. |
| `x_team_race_lap_pace`, `x_driver_race_lap_vs_team` | Constructor’s recent race-lap advantage over the field median and the driver’s advantage relative to the constructor’s mean |
| `x_season_opener` | 1 when the target and cutoff belong to different seasons, 0 otherwise |

Recent form weights the new observation at 35%. After a season’s first race is observed, the previous constructor form enters the new season at half weight toward the priors, constructor Elo at 55%, driver Elo at 80%, and constructor lap pace at 50%. Race-lap pace uses each driver’s median percentage advantage over the median time on the same lap. It filters the opening lap, recorded pit laps and their adjacent laps, unusually slow laps, and laps beyond a driver’s credited distance. Disqualified drivers are excluded from pace estimates. Eight drivers are required for a lap median and eight usable laps for a driver estimate. Missing qualifying or lap observations retain prior estimates. [Feature implementation](../scripts/backtest_race_predictions.py).

For the history models, the loader builds a six-step sequence ending at the current cutoff. Each earlier step is the same driver’s saved feature snapshot from that cutoff. An absent driver has zeros and a presence indicator of 0 for that step. The same data is flattened for `xgboost-history`. [Dataset loader](dataset.py).

Both drivers in a training pair use the same individual features. The five finishing positions advance with the calendar, so a missed race or a result without an official numeric rank leaves a blank in its slot. The head-to-head ranker adds one input per requested recent meeting, coded as +1 for a win, −1 for a loss, or 0 for an unavailable meeting, plus twice the smoothed career probability minus one. These directional inputs change sign when the pair is reversed. Shared context such as teammate status uses the same value in both orders. The [head-to-head report](../analysis/head-to-head/README.md) explains the probability estimates and ranking.

The score export includes a driver’s centered ranking score and `implied_beat_fraction`, the mean of the model’s probabilities of beating the other forecast candidates. The scalar-score models use `sigmoid(score_i - score_j)`. Head-to-head models use their matchup logits directly and sort the grid by `implied_beat_fraction`. A value of 0.7 implies beating 70% of the modeled rivals on average. [Ranker implementation](rankers.py).
