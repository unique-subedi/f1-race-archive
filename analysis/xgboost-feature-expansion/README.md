# Feature expansion for XGBoost

The race-form bundle increased exact podium picks from **20 to 27** and all-three podium picks from **84 to 88** while tying the baseline’s **279 winner picks**. Adding both bundles gave the lowest matchup log loss, **0.56941**, and picked **272** winners. [Summary by model and season](summary.csv).

| XGBoost features | Correct winners | All three podium drivers | Exact podium order | Matchup accuracy | Matchup ROC-AUC | Matchup log loss ↓ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 279/686 | 84 | 20 | 71.14% | 0.77031 | 0.57000 |
| Driver and matchup context | 278/686 | 76 | 19 | 71.12% | 0.77030 | 0.56973 |
| Recent race form | **279/686** | **88** | **27** | 71.13% | 0.77042 | 0.56969 |
| Context and recent race form | 272/686 | 77 | 19 | 71.15% | 0.77060 | **0.56941** |

The seven exact podiums added by race form were a gain of 1.02 percentage points, with a paired 95% season-block bootstrap interval of +0.29 to +1.88 points. The improvement in matchup log loss from using both bundles was small and its interval included zero. The intervals use 10,000 draws of seasons with replacement, NumPy seed 2026, and percentile bounds on the race-weighted differences. See the [constructor history experiment](../xgboost-constructor-history/README.md) for the points-based additions.

## Features

The baseline is the [XGBoost head-to-head classifier](../xgboost-head-to-head/README.md) with a 20-meeting window. `xgboost-head-to-head-context` adds the [driver and matchup context features](../sequence-head-to-head/README.md#added-features). Driver experience and circuit history enter as differences. Symmetric pair inputs such as teammate status and meeting count keep the same value in both driver orientations. Directional inputs such as streak and recency-weighted edge change sign.

`xgboost-head-to-head-form` adds eight features per driver derived from the last six starts. `xgboost-head-to-head-full` uses both bundles.

| Race-form feature | Definition |
| --- | --- |
| Qualifying percentile | Recent qualifying position among ranked starters, scaled from 1 at first to 0 at the largest qualifying rank |
| Finish percentile | Recent official finish position, scaled by the number of starters |
| Qualifying to finish | Recent finish percentile minus qualifying percentile on weekends where both are available |
| Distance fraction | Recent credited laps divided by the largest credited lap count in that race |
| Finish trend | Mean finish percentile from the latest three starts minus the previous three, when both groups have an official finish |
| Finish volatility | Population standard deviation of available finish percentiles across the six starts |
| Teammate race and qualifying rates | Recent shares of same-constructor teammates beaten in the race and in qualifying, averaged per start. Race comparisons use the archive’s published order. Qualifying comparisons require two numeric ranks. |

The qualifying, finish and teammate means use two prior observations at 0.5. Conversion uses two at 0, and distance two at 0.9. Each half of the trend uses one prior at 0.5. Missing observations contribute no measurement. Every feature uses completed race weekends through the forecast cutoff. The prepared data has one row per forecast candidate and target race. [Prepared race-form features](../../modeling/training-data/race_rank_race_form.csv).

## Reproduce

All four variants use the same 686 race cutoffs and the same 120 completed races per fit. Tree settings and aggregation match the baseline. See the [scoring definitions](../xgboost-head-to-head/README.md#accuracy-and-roc-auc) for matchup accuracy and ROC-AUC.

```sh
python scripts/prepare_ranking_data.py
python scripts/backtest_rankings.py --model xgboost-head-to-head --model xgboost-head-to-head-context \
  --model xgboost-head-to-head-form --model xgboost-head-to-head-full \
  --head-to-head-meetings 20 --jobs 4
```

[Aggregate and season scores](summary.csv) · [Race scores](by-race.csv) · [Driver forecasts](forecasts.csv)
