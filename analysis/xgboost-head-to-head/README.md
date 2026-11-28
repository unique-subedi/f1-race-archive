# XGBoost with head-to-head features

The direct XGBoost matchup classifier lowered matchup log loss at all five window sizes relative to the linear classifier using the same inputs. The best XGBoost window for winner picks was 30 meetings, with **280 of 686** correct, compared with 276 for the linear model at 30 meetings. The linear model had the strongest exact-podium result, with **31 of 686** at 20 meetings. [Aggregate and season scores](summary.csv).

| Model | Recent meetings | Winners | All three podium drivers | Exact podium order | Matchup log loss ↓ |
| --- | ---: | ---: | ---: | ---: | ---: |
| XGBoost driver ranker | — | 260 | 73 | 23 | 0.61557 |
| XGBoost head-to-head | 5 | 273 | 78 | 17 | 0.57030 |
| XGBoost head-to-head | 10 | 276 | 73 | 18 | 0.57024 |
| XGBoost head-to-head | 15 | 279 | 83 | 20 | 0.57004 |
| XGBoost head-to-head | 20 | 279 | 84 | 20 | **0.57000** |
| XGBoost head-to-head | 30 | **280** | 87 | 23 | 0.57004 |
| Linear head-to-head | 15 | 269 | **90** | 26 | 0.57168 |
| Linear head-to-head | 20 | 273 | 88 | **31** | 0.57170 |
| Linear head-to-head | 30 | 276 | 86 | 24 | 0.57181 |

At 30 meetings, the four extra winner picks were a gain of 0.58 percentage points, with a paired 95% season-block bootstrap interval of −1.29 to +2.46 points. Both models picked 87 of 194 winners since 2018. At 20 meetings, XGBoost improved matchup log loss by 0.00170 over the linear model, with a paired interval of 0.00046 to 0.00294 in favor of XGBoost. The intervals use 10,000 draws of seasons with replacement, NumPy seed 2026, and the 2.5th and 97.5th percentiles of the race-weighted differences. The comparisons are exploratory because the same backtest ranks all five windows.

## Method

`xgboost-head-to-head` is a binary classifier that estimates whether one driver finishes ahead of another. Its input uses the difference between the two drivers’ standardized features, the outcomes of their last N shared starts, and their smoothed career head-to-head record. This matches the inputs to `linear-head-to-head`. Each fit uses the preceding 120 completed Grands Prix. The same 686 next-race cutoffs from 1990 through 2026 Las Vegas are used for evaluation.

Every observed matchup enters the training data in both orientations, with opposite labels. Each race receives the same total training weight. The model uses XGBoost’s `binary:logistic` objective, 48 histogram trees of depth 3, 64 bins, learning rate 0.08, minimum child weight 6, L2 leaf regularization of 4, and seed 2026. All settings are fixed across the five window sizes.

At prediction time, the log-odds for Driver A beating Driver B are half the difference between the tree’s margins for `(A, B)` and `(B, A)`. Applying the logistic function gives two complementary probabilities when the driver order is reversed. The race forecast ranks drivers by the average probability of beating each candidate rival. [Implementation](../../modeling/rankers.py).

The original `xgboost` comparison uses the latest individual-driver features and one scalar score per driver, with XGBoost’s `rank:pairwise` objective. It gets a matchup probability by applying the logistic function to two drivers’ score difference. The [linear head-to-head comparison](../head-to-head-windows/README.md) uses the same direct matchup features and aggregation as the new model.

## Accuracy and ROC-AUC

Winner accuracy is the share of the 686 races where the top-ranked forecast driver actually won. Matchup metrics use 142,752 unordered pairs where both drivers were forecast and actually started. Accuracy uses a 50% probability threshold with half credit for a tie. For ROC-AUC, each pair supplies the predicted probability for the actual winner-first orientation and the reversed probability for the negative label. We calculate accuracy and AUC within each race and average across races, giving each race equal weight. The full-field pairwise accuracy in the CSVs instead scores the final aggregate ranking on the 368 races with identical forecast and actual driver fields.

| Recent meetings | Linear matchup accuracy | XGBoost matchup accuracy | Linear matchup ROC-AUC | XGBoost matchup ROC-AUC |
| ---: | ---: | ---: | ---: | ---: |
| 5 | 70.89% | 71.14% | 0.7694 | 0.7700 |
| 10 | 70.93% | 71.16% | 0.7695 | 0.7701 |
| 15 | 70.95% | **71.20%** | 0.7696 | 0.7702 |
| 20 | 70.91% | 71.14% | 0.7696 | **0.7703** |
| 30 | 70.94% | 71.14% | 0.7694 | 0.7703 |

The driver-score XGBoost baseline had 70.35% matchup accuracy and 0.7644 ROC-AUC. At 15 meetings, the head-to-head tree gained 0.25 percentage points in matchup accuracy over the corresponding linear model, with a paired 95% season-block bootstrap interval of +0.10 to +0.40 points. At 20 meetings, the AUC gain was 0.00076 with a paired interval of −0.00028 to +0.00178. The highest winner accuracy was 40.82% for XGBoost at 30 meetings, compared with 40.23% for linear at the same window.

## Reproduce

```sh
python scripts/backtest_rankings.py --model xgboost --model xgboost-head-to-head \
  --head-to-head-meetings 5 --head-to-head-meetings 10 --head-to-head-meetings 15 \
  --head-to-head-meetings 20 --head-to-head-meetings 30 --jobs 6

python scripts/fit_ranking_model.py --model xgboost-head-to-head --head-to-head-meetings 15 \
  --event-id 1170 --output /tmp/xgboost-forecast.csv --matchups-output /tmp/xgboost-matchups.csv
```

[Aggregate and season scores](summary.csv) · [Race scores](by-race.csv) · [Driver forecasts](forecasts.csv)
