# How many head-to-head meetings help?

Across 686 next-race forecasts, the 30-meeting window picked the most winners, the 20-meeting window got the most exact podiums, and the 15-meeting window had the lowest matchup log loss. [Summary by season and window](summary.csv), [race-by-race metrics](by-race.csv).

The [XGBoost comparison](../xgboost-head-to-head/README.md) fits boosted trees on these same pair features and cutoffs. Its [accuracy and ROC-AUC table](../xgboost-head-to-head/README.md#accuracy-and-roc-auc) compares both models' direct matchup probabilities.

| Recent meetings | Winner | All three podium drivers | Exact podium order | Matchup log loss ↓ | Pairs with the full history |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 272/686 | 81/686 | 23/686 | 0.57266 | 89.6% |
| 10 | 266/686 | 81/686 | 25/686 | 0.57223 | 78.9% |
| 15 | 269/686 | **90/686** | 26/686 | **0.57168** | 69.4% |
| 20 | 273/686 | 88/686 | **31/686** | 0.57170 | 61.4% |
| 30 | **276/686** | 86/686 | 24/686 | 0.57181 | 49.1% |

The 30-meeting window picked four more winners than five, a 0.58 percentage-point gain with a paired 95% season-block bootstrap interval of −1.64 to +2.66 points. Both picked 87 of 194 winners from 2018 onward. The 15-meeting window found nine more unordered podiums overall and improved matchup log loss by 0.00098. These comparisons use the same historical test sample for all window sizes and are exploratory.

Each model uses the same individual-driver features, career head-to-head estimate, 120-race rolling training window, L2 penalty, and forecast cutoffs. Only the number of explicit past-meeting outcomes changes. All versions use the pair's complete career history through the cutoff for the smoothed career estimate. A missing recent meeting contributes zero to its corresponding feature, and the coverage column counts all 156,048 forecast-candidate pairs across the 686 races. The bootstrap uses 10,000 resamples of seasons with replacement, NumPy seed 2026, and percentile bounds on the race-weighted difference. [Model and scoring details](../head-to-head/README.md).

```sh
python scripts/backtest_rankings.py --model linear-head-to-head --head-to-head-meetings 5 --head-to-head-meetings 10 \
  --head-to-head-meetings 15 --head-to-head-meetings 20 --head-to-head-meetings 30 --jobs 5
```

[Driver forecasts](forecasts.csv) · [Preparing custom windows and fitting a single race](../../modeling/README.md)
