# Points-based constructor features for XGBoost

Adding points-based constructor history to the baseline raised exact podiums from **20 to 24** and lowered correct winner picks from **279 to 270**. Matchup ROC-AUC moved from **0.77031 to 0.77045**. The race-form-only variant had the most exact podiums in this comparison, with 27. [Constructor results](summary.csv), [feature-expansion comparison](../xgboost-feature-expansion/README.md).

| XGBoost feature set | Correct winners | All three podium drivers | Exact podium order | Matchup accuracy | Matchup ROC-AUC | Matchup log loss ↓ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 279/686 | 84 | 20 | 71.14% | 0.77031 | 0.57000 |
| Baseline with team history | 270/686 | 77 | 24 | 71.17% | 0.77045 | 0.56979 |
| Baseline with race form | 279/686 | 88 | 27 | 71.13% | 0.77042 | 0.56969 |
| Baseline with context and race form | 272/686 | 77 | 19 | 71.15% | 0.77060 | 0.56941 |
| All added features | 263/686 | 75 | 20 | 71.11% | 0.77071 | 0.56924 |

The team-only addition improved matchup AUC by 0.00014. Its paired 95% season-block bootstrap interval was −0.00063 to +0.00093. The four extra exact podiums corresponded to a 0.58 percentage-point gain with a paired interval of −0.41 to +1.62 points. The combined model’s 0.00011 AUC gain over driver context and race form also had an interval spanning zero. Intervals use 10,000 resamples of seasons with replacement, NumPy seed 2026, and percentile bounds on the race-weighted differences.

## Points and ranks

For each completed Grand Prix, we sum the points awarded to the two highest-scoring drivers for each constructor. A constructor with one starter uses that driver's points. We first sum a driver’s awards across entries with the same constructor if the source records multiple entries. Points come from the pinned F1DB Grand Prix results and use the scoring system in effect for each race. Sprints are separate. Teams are ordered by descending points, with equal scores assigned the average of the places they occupy. [Grand Prix driver points](../../data/grand_prix_driver_points.csv), [source attribution](../../ATTRIBUTION.md#f1db).

At the 2026 São Paulo Grand Prix, McLaren scored 25 + 8 and Red Bull scored 18 + 15. Both totals were 33, so each constructor took rank 1.5 and that weekend supplied no head-to-head win for the pair.

For each forecast candidate, K constructor ranks represent the team from the preceding weekend across the last K completed Grands Prix. An absence leaves a missing slot. The model compares normalized rank percentiles with a separate availability flag for each lag. The prepared table also records the underlying points and number of constructors at each lag. [Constructor rank history](../../modeling/training-data/race_rank_constructor_history.csv).

For the current constructor pair, the model uses the last K shared Grands Prix with unequal team points, their smoothed all-time win rate through the cutoff `(wins + 1) / (wins + losses + 2)`, and the log of their meeting count. Pair history follows the archive’s constructor IDs. Tied weekends advance the rank history and supply no head-to-head observation. A pair on the same team gets neutral constructor matchup inputs. [Constructor matchup history](../../modeling/training-data/race_rank_constructor_matchups.csv).

## Reproduce

`xgboost-head-to-head-teams` adds the constructor bundle to the existing XGBoost baseline. `xgboost-head-to-head-all` adds it to the baseline with both [driver and matchup context and race form](../xgboost-feature-expansion/README.md). Each run uses the same 686 cutoffs, 120 training races, and 20 prior driver meetings. Both use K = 5 for recent team ranks and team meetings.

```sh
python scripts/build_data.py
python scripts/prepare_ranking_data.py
python scripts/backtest_rankings.py --model xgboost-head-to-head-teams --model xgboost-head-to-head-all \
  --head-to-head-meetings 20 --constructor-history 5 --jobs 2
```

[Aggregate and season scores](summary.csv) · [Race scores](by-race.csv) · [Driver forecasts](forecasts.csv)
