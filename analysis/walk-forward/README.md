# Predicting the next Grand Prix with pairwise ranking

This comparison uses the original feature set. The [reproduction commands](../../modeling/README.md#reproduce-earlier-comparisons) select all seven models with `--without-finish-history`. The [five-race finish history experiment](../finish-history/README.md) adds finishing positions for each driver.

The linear pairwise ranker picked **265 of 686 winners (38.6%)** across 1990–2026, the most of the seven tested models. It also got **72.9% of head-to-head finish orders** right when the forecast field matched the actual starters. Across 194 races since 2018, the LSTM picked **97 winners (50.0%)** and the RNN picked **96 (49.5%)**. [Race-by-race results](by-race.csv), [aggregate and season results](summary.csv).

## 1990 through 2026 Las Vegas

| Model | Winner | All 3 podium drivers | Exact podium order | Correct driver pairs | Mean absolute place error |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous race order | 232/686 | 47/686 | 11/686 | 65.1% | 4.94 |
| Linear pairwise | **265/686** | 78/686 | 20/686 | **72.9%** | 4.13 |
| XGBoost | 256/686 | 65/686 | **23/686** | 72.3% | 4.18 |
| XGBoost with six snapshots | 241/686 | 62/686 | 15/686 | 71.7% | 4.21 |
| RNN | 259/686 | **79/686** | 21/686 | 72.6% | 4.15 |
| LSTM | 262/686 | 71/686 | 20/686 | 72.8% | **4.12** |
| Transformer | 251/686 | 62/686 | 14/686 | 72.4% | 4.18 |

Picking the winner was substantially easier than getting three podium names in any order. The linear pairwise model averaged 1.67 correct podium names per race and got all three in 11.4%. Across the 368 races with an exact forecast-to-starter field match, every model got zero complete finishing orders right. Pairwise accuracy and mean absolute place error average the per-race metrics over those same 368 races.

Linear pairwise picked 177 of 492 winners (36.0%) before 2018 and the LSTM picked 165 (33.5%). Since 2018, the LSTM picked 97 of 194 and linear pairwise picked 88 (45.4%). The RNN also had the best recent podium coverage with 28 of 194 podium sets and 9 of 194 exact podium orders. The best winner count in the 21 races through 2026 Las Vegas was 8, from the LSTM.

The LSTM gained 4.6 percentage points on linear pairwise for winner picks from 2018 onward, with a paired season-block bootstrap interval of +1.1 to +8.8 percentage points. Across all 686 races the gap was −0.4 points with an interval of −3.3 to +2.5. The bootstrap resamples the test seasons with replacement 10,000 times using NumPy’s `default_rng(2026)`. Each draw takes the difference in correct winner counts divided by the number of races across its sampled seasons. The intervals use the 2.5th and 97.5th percentiles and describe the observed samples. The recent slice covers nine seasons and the comparison is exploratory.

## Forecast cutoff and scoring

1. Build event snapshots chronologically starting from the second 1982 Grand Prix. After each completed event, update team and driver form using that weekend’s observed race, qualifying and lap timing. Read the next circuit from historical calendar metadata. Forecast drivers and teams from the preceding event’s entries with a race result, excluding drivers who did not qualify, prequalify or participate. This keeps an entered driver who had a recorded `DNS`. See the [feature dictionary and preparation commands](../../modeling/README.md).
2. Refit each model on the **120 most recent completed target races** every time the cutoff advances. Fit on pairs of drivers present in both the old forecast and its eventual result for the same race. Hold out every outcome from the next event, including its winner and order. The first test is the 1990 United States Grand Prix and the last is 2026 Las Vegas.
3. Produce a scalar score per forecast driver and rank scores from highest to lowest, using the previous race result order to break ties. Count winner and podium hits across every test race. For field-wide metrics, compute exact order, mean absolute place error, and the fraction of pairs in the correct order when the forecast and starter sets match.

The forecasts cover 649 within-season rounds and 37 season openers. Only one opener had a matching starter field under the carried-over roster assumption. Four actual winners were absent from the candidate field, including one season opener. Every model picked at most 12 of 37 opener winners. These historical snapshots use the archive’s eventual publication of earlier classifications and the identity of the next event that actually ran. A prospectively timestamped evaluation would also need archived race calendar and classification versions. The inputs come from completed weekends and the scheduled circuit.

## How the models fit

Let \(s_i\) be the score for driver \(i\), and let \(y_{ij}\) be 1 when driver \(i\) finishes ahead of \(j\), and 0 otherwise. The linear and neural models minimize binary cross-entropy on `sigmoid(s_i - s_j)` with equal race weight and equal pair weight within each sampled race. The linear and neural inputs use standardization fitted within the rolling window. The [implementation](../../modeling/rankers.py) sets all hyperparameters before running the backtest.

| Model | Fitting details |
| --- | --- |
| Previous race order | Forecasts the preceding race order directly |
| Linear pairwise | Linear score, L-BFGS optimization and an L2 penalty of `0.035 / 2 × sum(weights²)` |
| XGBoost | 48 histogram trees, depth 3, learning rate 0.08, `rank:pairwise` grouped by race, mean sampling with eight pairs per sample |
| XGBoost with six snapshots | Same ranker and settings, on the concatenated historical snapshots and their availability flags |
| RNN and LSTM | A unidirectional recurrent layer with hidden width 16, six snapshots per driver, and a linear score using the last hidden state and latest features |
| Transformer | A six-snapshot encoder with width 16, two attention heads, a width-32 feed-forward layer, and learned positions. The last encoded step and latest features feed the linear score. |

The three sequence models train from fresh weights for 48 AdamW updates at each cutoff, at learning rate 0.009 and weight decay 0.01. Each update samples eight races from the training window with replacement. XGBoost and the sequence models use a fixed seed of 2026 for each refit. The recurrent and tree models with history received the same six time steps as the transformer. The snapshot at each step represents form, which already includes prior races through that step.

- [Download all driver scores and observed ranks](forecasts.csv)
- [Download metrics for every race and model](by-race.csv)
- [Download the season and aggregate metrics](summary.csv)
- [Rebuild the training data, refit the models, or make an unlabeled forecast](../../modeling/README.md)
