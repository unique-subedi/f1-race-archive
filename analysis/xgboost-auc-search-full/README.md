# XGBoost matchup AUC on the full backtest

This extends the [2000–2025 AUC experiment](../xgboost-auc-search/README.md) to all 686 Grands Prix from the 1990 opener through 2026 Las Vegas. The 503 existing forecasts were reused, and the same six model recipes were fitted at the 183 additional cutoffs. Each forecast refits on its own preceding 120 completed races. The driver head-to-head window is 20 meetings.

The equal-weight blend uses the same four models as the shorter experiment. The rolling blend selects weights using the preceding 60 completed forecast races and starts that history in 1990 for this comparison. Matchup accuracy and ROC-AUC average across all races on pairs where both forecast drivers started. The full finishing-order metrics use the 368 races where the forecast field matched the actual starters. [Scoring definitions](../xgboost-head-to-head/README.md#accuracy-and-roc-auc).

## Results

| Model | Full matchup AUC | AUC 1990–1999 | AUC 2000–2025 | Winners out of 686 | Exact podiums |
| --- | ---: | ---: | ---: | ---: | ---: |
| Existing XGBoost benchmark | 0.77060 | 0.69522 | 0.79233 | 272 | 19 |
| Recency weighting | 0.76947 | 0.69298 | 0.79157 | **273** | 22 |
| Pace and form dynamics | 0.77139 | 0.69683 | 0.79292 | 272 | **29** |
| Dynamics with recency weighting | 0.76988 | 0.69359 | 0.79190 | 271 | 27 |
| Deeper dynamics trees | 0.77114 | 0.69665 | 0.79263 | 267 | 26 |
| Separate reliability | **0.77242** | **0.70170** | 0.79268 | 267 | 20 |
| Within-race ranking objective | 0.77170 | 0.69786 | 0.79298 | 271 | 27 |
| Baseline score projection | 0.77084 | 0.69658 | 0.79198 | 272 | 19 |
| Equal-weight score blend | 0.77226 | 0.69917 | **0.79314** | 270 | 26 |
| Rolling-weight score blend | 0.77229 | 0.70001 | 0.79289 | 263 | 19 |

The separate reliability model led the full backtest on matchup AUC and log loss, with **71.19%** matchup accuracy and a log loss of **0.56864**. It improved AUC by **0.00171** over the previous full-period leader, the model with all driver and constructor features. Its paired 95% season-block bootstrap interval was **+0.00047 to +0.00302**, using 10,000 resamples of the 37 seasons with replacement, NumPy seed 2026, and percentile bounds on the race-weighted difference. The comparison is exploratory because the best full-period variant was selected from the same backtest. Across 1990–2025 alone, the reliability model scored 0.77051. [Previous constructor model comparison](../xgboost-constructor-history/README.md).

Across all tested models on these same 686 races, the original 30-meeting XGBoost still has the most correct winner picks at **280**, and the 20-meeting linear model still has the most exact podiums at **31**. [XGBoost window comparison](../xgboost-head-to-head/README.md), [linear window comparison](../head-to-head-windows/README.md).

## Reproduce

```sh
python scripts/prepare_ranking_data.py
python scripts/backtest_rankings.py --first-year 1990 --last-year 2026 --head-to-head-meetings 20 \
  --model xgboost-head-to-head-recency --model xgboost-head-to-head-dynamics \
  --model xgboost-head-to-head-dynamics-recency --model xgboost-head-to-head-dynamics-deep \
  --model xgboost-head-to-head-reliability --model xgboost-head-to-head-dynamics-auc --jobs 6 \
  --output-dir analysis/xgboost-auc-search-full
python scripts/blend_auc_forecasts.py --first-year 1990 --last-year 2026 \
  --experiment-dir analysis/xgboost-auc-search-full
```

[Model and season scores](summary.csv) · [Race scores](by-race.csv) · [Driver forecasts](forecasts.csv) · [Blend results](score-blend-summary.csv)
