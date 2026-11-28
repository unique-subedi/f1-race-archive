# Winner accuracy and head-to-head AUC

The test covers the same 686 Grands Prix from 1990 through 2026 Las Vegas. Every forecast is issued after the preceding race and every model fits on the previous 120 completed races. All 686 races count in winner accuracy, including races where the actual winner was absent from the forecast roster. Matchup ROC-AUC uses the same observed driver pairs and equal race weights as the [full AUC search](../xgboost-auc-search-full/README.md).

## Results

The strongest full-period winner accuracy was **283/686 (41.25%)**, from the XGBoost model trained directly on winner choices. The strongest full-period matchup AUC was **0.77248**, from the front-weighted pair model. It also picked **281 winners** and **30 exact podiums**. Both full-period scores remained below the 0.80 AUC and 50% winner targets.

| Model | Winner picks out of 686 | Matchup ROC-AUC | Exact podiums |
| --- | ---: | ---: | ---: |
| Previous winner leader, XGBoost with 30 meetings | 280 | 0.77025 | 24 |
| Previous AUC leader, separate reliability | 267 | 0.77242 | 20 |
| Linear winner | 270 | 0.76411 | 16 |
| XGBoost winner | **283** | 0.73811 | 24 |
| XGBoost winner with recency weights | 266 | 0.73645 | 27 |
| Front-weighted XGBoost head-to-head | 281 | **0.77248** | **30** |
| Linear winner with winner profiles | 256 | 0.76205 | 18 |
| XGBoost winner with winner profiles | 276 | 0.73770 | 21 |
| Constructor-first XGBoost | 281 | 0.72599 | 22 |

The three extra winner picks from direct XGBoost relative to the previous winner leader are a 0.44-point gain, with a paired 95% season-block bootstrap interval of −3.08 to +3.85 percentage points. The interval uses 10,000 resamples of the 37 seasons with replacement, NumPy seed 2026, and percentile bounds on the race-weighted difference.

The existing XGBoost model that uses the within-race ranking objective reached both targets on the 173 races from **2018–2025**, with **87/173 winners (50.29%) and 0.80952 AUC**. The plain dynamics variant also reached both in that period at **87/173 and 0.80915**. The constructor-first model picked **89/173 winners (51.45%)** from the same races. Using the joint model to pick the most likely constructor puts the eventual winner in that constructor’s forecast roster in 374 of the 686 races. The best driver within that top constructor won 274 times, compared with 281 for the highest joint driver probability across all constructors. [Full AUC results](../xgboost-auc-search-full/README.md).

## Winner models

The winner-targeted models estimate one choice per race. If the actual winner was in the preceding weekend’s candidate field, its label is 1 and all other candidates have label 0. Otherwise that race supplies no training choice. The grouped softmax gives every race one target. The linear model uses L2 regularization of 0.035. XGBoost uses 48 depth-2 trees, with the [existing tree settings](../xgboost-head-to-head/README.md#method) except for minimum child weight 2. One XGBoost variant also weights training races by a 24-race half-life. The winner scores are evaluated as a field ranking, and their score differences are used for the common matchup ROC-AUC comparison.

Two winner models add [prepared win, pole and podium histories](../../modeling/training-data/race_rank_winner_profile.csv). They include recent driver and constructor wins, pole and podium rates, the driver’s share of the forecast constructor’s wins, and previous wins at the scheduled circuit. All inputs come from completed Grands Prix. [Feature implementation](../../modeling/winner_profile.py).

The constructor-first model uses the same winner profiles. It fits one grouped choice among constructors, represented by the mean and maximum of their entrants’ features, then a second grouped choice among drivers on the winning candidate’s constructor. A driver’s score ranks its constructor’s win probability times its conditional chance of being the winning driver within that constructor. Constructor assignments come from the cutoff roster. [Winner model implementation](../../modeling/winner_rankers.py).

The front-weighted head-to-head XGBoost instead uses the dynamics features and gives pairs involving the actual race winner four times the weight of other pairs in the same training race. Total training weight remains equal by race. It uses 20 prior driver meetings.

## Reproduce

```sh
python scripts/prepare_ranking_data.py
python scripts/backtest_rankings.py --first-year 1990 --last-year 2026 --head-to-head-meetings 20 \
  --model linear-winner --model xgboost-winner --model xgboost-winner-recent \
  --model xgboost-head-to-head-front-weighted --model linear-winner-profile \
  --model xgboost-winner-profile --model xgboost-team-winner --jobs 6
```

[Model and season scores](summary.csv) · [Race scores](by-race.csv) · [Driver forecasts](forecasts.csv)
