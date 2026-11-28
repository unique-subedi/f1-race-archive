# Can next-race matchup AUC reach 0.80?

The [full backtest](../xgboost-auc-search-full/README.md) extends the same variants back to 1990 and through 2026 Las Vegas.

The best full-period score was **0.79314**, from the equal-weight blend. The previous best was **0.79233**. The improvement was **0.00082**, with a paired 95% season-block bootstrap interval of **−0.00040 to +0.00205**. The full 2000–2025 sample remained below 0.80.

| Model | AUC 2000–2025 | AUC 2000–2017 | AUC 2018–2025 | Winner picks out of 503 |
| --- | ---: | ---: | ---: | ---: |
| Existing XGBoost | 0.79233 | 0.78357 | 0.80903 | 211 |
| Recency | 0.79157 | 0.78278 | 0.80832 | 215 |
| Dynamics | 0.79292 | 0.78442 | 0.80915 | **216** |
| Dynamics and recency | 0.79190 | 0.78312 | 0.80866 | 211 |
| Deeper trees | 0.79263 | 0.78376 | **0.80954** | 208 |
| Separate reliability | 0.79268 | **0.78511** | 0.80712 | 208 |
| Within-race ranking objective | 0.79298 | 0.78431 | 0.80952 | 210 |
| Baseline score projection | 0.79198 | 0.78321 | 0.80873 | 211 |
| Equal-weight score blend | **0.79314** | 0.78463 | 0.80939 | 213 |
| Rolling-weight score blend | 0.79304 | 0.78451 | 0.80930 | 206 |

The separate reliability model would be the selection based on 2000–2017 alone, with AUC of 0.78511 over 330 races. It scored 0.80712 over the 173 races from 2018–2025, below the baseline’s 0.80903 in that period. The plain dynamics model had the most correct winner picks and the highest matchup accuracy, **72.95%**, slightly ahead of the baseline's 72.92%. The within-race ranking objective scored 0.79298 AUC and its uncalibrated matchup log loss was 0.59741 versus 0.55146 for the baseline.

The paired interval comes from 10,000 samples of the 26 seasons with replacement, with NumPy seed 2026. The statistic is the race-weighted AUC difference across sampled seasons. The interval is exploratory because the full-period best was identified among the variants in this report.

## Evaluation

The sample is all 503 completed Grands Prix from 2000 through 2025. Each forecast is issued after the preceding Grand Prix and each fit uses the previous 120 completed races. It uses the scheduled circuit and the preceding weekend’s driver and constructor assignments. The driver head-to-head window is fixed at 20 meetings. ROC-AUC is computed within each race on forecast pairs whose drivers both started, and averaged equally across races. [Scoring details](../xgboost-head-to-head/README.md#accuracy-and-roc-auc).

The existing comparison model is XGBoost with driver and matchup context and recent race form. For model selection in this experiment, use the 2000–2017 results to pick a variant, then check 2018–2025 separately. These are historical evaluations with rolling cutoffs, and the later era was already examined in earlier experiments.

## What changed

| Variant | Feature or training change |
| --- | --- |
| Recency | Existing features, with training races given an exponential half-life of 36 completed Grands Prix |
| Dynamics | Short and long constructor qualifying, classified finish and reliability; recent clean-lap pace; driver residuals against the constructor; current-season and circuit estimates. Includes symmetric pair levels, field classification rate, and scheduled season stage. |
| Dynamics and recency | Dynamics with the same 36-race training weights |
| Deeper trees | Dynamics with 72 depth-4 trees, learning rate 0.06, minimum child weight 8, and L2 leaf penalty 6 |
| Within-race ranking objective | Dynamics using XGBoost’s binary-label `rank:pairwise` objective within each race, sampling four comparison partners per oriented example. It learns relative discrimination and the sigmoid scores have no separate calibration. |
| Separate reliability | Dynamics with a depth-2 classifier that predicts each driver’s probability of an official numeric finish, and a second pair model trained on two-driver classified results |

The dynamics estimates weight prior measurements exponentially and shrink toward a prior. Qualifying pace uses the log ratio between the field median and each driver’s recorded best time, expressed in percent and capped at ±5. Finish percentiles use numeric official positions. Short and long team estimates use half-lives of 3 and 14 races. The remaining half-lives, priors, and field definitions are in the [feature implementation](../../modeling/performance_dynamics.py). The prepared [dynamics table](../../modeling/training-data/race_rank_performance_dynamics.csv) contains only prior-weekend features.

In the reliability model, a classified driver beats an unclassified driver. If both are classified, the conditional matchup model supplies the probability. If both are unclassified, each direction gets 0.5. The calculation combines the cases using the two classification probabilities and assumes the two classification events are conditionally independent. The separate [classification labels](../../modeling/training-data/race_rank_classification.csv) are observed for training races only. [Ranker implementation](../../modeling/rankers.py).

The score blend gives equal weight to the baseline, recency-weighted dynamics, deeper trees, and separate reliability. It averages their forecast fraction of opponents beaten, then compares two drivers by the difference in those blended scores. A baseline score projection applies the same calculation to just the baseline. The rolling blend starts with equal weights and then picks the blend with the best mean matchup AUC over the previous 60 completed forecast races. Its grid contains all 35 weight combinations in increments of 0.25 summing to one. Ties favor weights closer to equal. Blend evaluation uses accuracy and AUC.

## Reproduce

```sh
python scripts/prepare_ranking_data.py
python scripts/backtest_rankings.py --first-year 2000 --last-year 2025 --head-to-head-meetings 20 \
  --model xgboost-head-to-head-recency --model xgboost-head-to-head-dynamics \
  --model xgboost-head-to-head-dynamics-recency --model xgboost-head-to-head-dynamics-deep \
  --model xgboost-head-to-head-reliability --model xgboost-head-to-head-dynamics-auc --jobs 6 \
  --output-dir /tmp/f1-xgboost-2000-2025
python scripts/blend_auc_forecasts.py --experiment-dir /tmp/f1-xgboost-2000-2025
```

[Model and season scores](summary.csv) · [Race scores](by-race.csv) · [Score-blend results](score-blend-summary.csv)

Filter the [full driver forecasts](../xgboost-auc-search-full/forecasts.csv) to seasons 2000–2025 for this experiment’s driver rows. The default blend command uses that source when the period-specific forecasts have not been regenerated.
