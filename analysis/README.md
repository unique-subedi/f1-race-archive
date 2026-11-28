# Research and forecasts

## Findings

| Report | Question |
| --- | --- |
| [Driver versus constructor](../FINDINGS.md) | When did knowing the constructor become more predictive than knowing the driver? |
| [Champions and race-time dominance](../CHAMPIONS.md) | What do early-career results and race-time gaps reveal about champions? |

## Forecasting

Start with the [selected XGBoost model](selected-xgboost/README.md) for all 82 features, the 686-race backtest, and the forecast scripts. The [modeling guide](../modeling/README.md) explains how to regenerate the prepared features and run a forecast for a new weekend.

| Experiments | What they compare |
| --- | --- |
| [Original benchmark](walk-forward/README.md) · [Five recent finishes](finish-history/README.md) | Baseline race rankings and the contribution of individual finish history |
| [Driver matchups](head-to-head/README.md) · [Meeting windows](head-to-head-windows/README.md) | Shared results, career records, and how many meetings to include |
| [XGBoost](xgboost-head-to-head/README.md) · [Sequential models](sequence-head-to-head/README.md) | Linear and boosted matchup models, GRU, temporal convolution, and Transformer |
| [Feature expansion](xgboost-feature-expansion/README.md) · [Constructor history](xgboost-constructor-history/README.md) | Pace, race form, points-based team ranks and team head-to-head results |
| [AUC search for 2000–2025](xgboost-auc-search/README.md) · [Full AUC backtest](xgboost-auc-search-full/README.md) | Recency weights, deeper trees, alternative objectives, reliability, and blends |
| [Winner and matchup targets](forecast-targets/README.md) · [Initial prediction study](../PREDICTION.md) | Direct winner training, constructor-first forecasts, and the differences between winner, podium, and full-field accuracy |
| [Circuit pace models](circuit-pace/README.md) | Winner and pairwise training compared using the same car, driver, and circuit features |
