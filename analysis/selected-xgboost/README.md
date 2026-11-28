# Selected XGBoost race forecast

`xgboost-head-to-head-dynamics-auc` produces the race order and the driver matchup scores from one model. It uses the latest prepared snapshot for each driver and 20 prior meetings per pair. Every fit uses the 120 Grands Prix completed through the forecast cutoff. Candidate drivers and constructors come from the preceding weekend, and the target circuit and round come from the schedule.

## All input features

The [ordered feature inventory](features.csv) lists all 82 tree inputs, with their source tables and encodings. This includes columns shared across both drivers whose differences are zero. Shared race context also enters as undifferenced features.

| Block | Count | Source and meaning |
| --- | ---: | --- |
| Existing driver and team form | 13 | Previous finish percentile, rating, team finish and qualifying, driver form relative to the team, mechanical retirement, circuit form, lap pace, and season opener flag. [Definitions](../../modeling/README.md#reuse-the-training-data) |
| Recent official finishes | 10 | Five official finishing positions and five availability flags. [Prepared inputs](../../modeling/training-data/race_rank_features.csv) |
| Driver context | 5 | Career, team and circuit experience, circuit finish percentile and recent classification rate. [Definitions](../sequence-head-to-head/README.md#added-features) |
| Recent race form | 8 | Qualifying and finish percentiles, conversion, distance, finish trend and volatility, and teammate race and qualifying results. [Definitions](../xgboost-feature-expansion/README.md#features) |
| Performance dynamics | 14 | Short and long estimates of pace, finish and reliability, plus driver-relative, season-to-date and circuit form. [Definitions](../../modeling/performance_dynamics.py) |
| Driver matchup history | 21 | Twenty signed prior matchup outcomes and twice the smoothed career probability minus one. [Prepared matchups](../../modeling/training-data/race_rank_matchups.csv) |
| Pair context | 5 | Same constructor, meeting count, freshness, recency-weighted result, and streak. [Definitions](../../modeling/matchups.py) |
| Shared dynamics and schedule | 6 | Four averages of undifferenced classification and finish features, scheduled round divided by 24, and a scheduled opener flag. [Implementation](../../modeling/dataset.py) |

The 50 individual-driver columns are encoded as Driver 1’s value minus Driver 2’s, divided by the corresponding standard deviation from the training window. A near-zero standard deviation is replaced by one. Missing official ranks use zero and a separate availability flag. Each head-to-head lag is +1 for Driver 1 ahead, −1 for Driver 2 ahead, or 0 when unavailable. The career rate uses `(wins + 1) / (wins + losses + 2)`.

## Fitting and ranking

XGBoost uses 48 histogram trees, depth 3, 64 bins, learning rate 0.08, minimum child weight 6, leaf L2 penalty 4, and seed 2026. The `rank:pairwise` objective groups oriented matchup examples by race and samples four comparison partners per oriented example. The training label is 1 for the orientation where the first driver finished ahead and 0 for the reverse. A comparison is eligible when both forecast drivers actually started. [Training code](../../modeling/rankers.py).

The forecast subtracts the reversed matchup margin from the forward margin and divides by two. Applying the sigmoid gives complementary matchup scores. The field order sorts drivers by the mean score against their forecast rivals. The first driver is the winner pick. The sigmoid scores are uncalibrated, and log loss and Brier score reflect those raw scores.

## All evaluation metrics

| Metric | 1990–2026 Las Vegas | 2018–2025 |
| --- | ---: | ---: |
| Races | 686 | 173 |
| Races with matching forecast and actual starters | 368 | 127 |
| Correct winner | 271/686 (39.5%) | 87/173 (50.3%) |
| All three podium drivers | 80/686 (11.7%) | 26/173 (15.0%) |
| Exact podium order | 27/686 (3.9%) | 7/173 (4.0%) |
| Mean correct podium drivers per race | 1.6764 | 1.8150 |
| Exact finishing order on matching fields | 0/368 | 0/127 |
| Mean absolute place error on matching fields | 4.1113 | 3.6677 |
| Pair order accuracy from the ranked field on matching fields | 72.97% | 74.35% |
| Direct matchup accuracy | 71.17% | 74.10% |
| Direct matchup ROC-AUC | 0.77170 | 0.80952 |
| Direct matchup log loss | 0.60960 | 0.58431 |
| Direct matchup Brier score | 0.20933 | 0.19735 |

Direct matchup metrics average per-race scores over pairs where both forecast drivers started. A 50–50 matchup receives half credit in accuracy. AUC uses both orientations of each observed pair. Winner and podium metrics count every race. [All-period metrics](periods.csv), [season and subgroup metrics](summary.csv), [race scores](by-race.csv), [14,910 driver forecasts](forecasts.csv).

## Reproduce

```sh
python -m pip install -r modeling/requirements.txt
python scripts/prepare_ranking_data.py
python scripts/export_selected_xgboost_features.py
python scripts/backtest_rankings.py --first-year 1990 --last-year 2026
python scripts/fit_ranking_model.py --event-id 1170 \
  --output /tmp/las-vegas-forecast.csv --matchups-output /tmp/las-vegas-matchups.csv
```

Set `--first-year` and `--last-year` alongside `--output-dir` to reproduce a period in a separate folder. The default fit selects this model and its 20-meeting window. [Modeling guide](../../modeling/README.md), [data sources and acknowledgments](../../ATTRIBUTION.md).
