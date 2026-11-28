# Sequential head-to-head ranking

The Transformer had the strongest ROC-AUC among the sequential models at **0.7659**, using the base features. Adding context raised its winner picks from **256 to 262** but lowered its matchup ROC-AUC to **0.7635**. On these same cutoffs and the same 20-meeting window, XGBoost had **279 winner picks**, **71.14% matchup accuracy**, and **0.7703 ROC-AUC**. [Season and aggregate scores](summary.csv).

| Model | Correct winners | Exact podiums | Matchup accuracy | Matchup ROC-AUC | Matchup log loss ↓ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linear head-to-head | 273/686 | **31** | 70.91% | 0.7696 | 0.57170 |
| XGBoost head-to-head | **279/686** | 20 | **71.14%** | **0.7703** | **0.57000** |
| GRU | 254/686 | 20 | 70.45% | 0.7649 | 0.57405 |
| GRU with context | 248/686 | 22 | 70.36% | 0.7638 | 0.57580 |
| Temporal convolution | 254/686 | 23 | 70.27% | 0.7633 | 0.57624 |
| Temporal convolution with context | 248/686 | 15 | 70.30% | 0.7627 | 0.57699 |
| Transformer | 256/686 | 23 | 70.43% | 0.7659 | 0.57420 |
| Transformer with context | 262/686 | 20 | 70.20% | 0.7635 | 0.57729 |

The added context raised matchup log loss for all three architectures over the full sample. The Transformer’s AUC change was −0.00247, with a paired 95% season-block bootstrap interval of −0.00447 to −0.00036. Its six additional winner picks were a gain of 0.87 percentage points with a paired interval of −2.63 to +4.35 points. The GRU with context got 10 exact podiums across the 194 races from 2018 onward, compared with 6 for the base GRU, 8 for linear, and 7 for XGBoost at the same window. The bootstrap uses 10,000 resamples of seasons with replacement, NumPy seed 2026, and percentile intervals for race-weighted differences. These comparisons are exploratory.

## Three inputs per matchup

1. Driver 1’s six most recent feature snapshots, ending at the cutoff. Each snapshot contains form, pace, reliability, circuit features, and the last five official finishes with availability flags.
2. Driver 2’s six snapshots with the same definitions. Both drivers share one encoder.
3. The pair’s 20 most recent shared starts, coded as wins, losses, or unavailable results, and the smoothed career head-to-head rate from completed races.

The GRU uses a single recurrent layer of width 16. The temporal convolution model uses two width-16 causal convolutions with kernel size 3 and dilations 1 and 2. The Transformer uses a width-16 encoder layer with two attention heads, learned positions, a width-32 feed-forward layer, and zero dropout. Each encoder combines its last output with the driver’s latest features. The model adds a direct driver score difference to a nonlinear matchup score built from the two driver embeddings and the interaction features. Averaging the forward logit and the negated reverse logit makes the predictions complementary. Drivers are ranked by their mean probability of beating the other forecast candidates. [Implementation](../../modeling/sequence_matchups.py).

## Added features

| Input | Added to the context variants |
| --- | --- |
| Each driver | `log1p` of career starts, starts with the cutoff constructor, and starts at the upcoming circuit |
| Each driver | Mean official finish percentile at the circuit, shrunk toward 0.5 with three prior observations |
| Each driver | Rate of receiving an official numeric finish over the last 10 starts, with one prior classified and one prior unclassified observation |
| Driver pair | Same constructor at the cutoff and `log1p` of career meetings divided by five |
| Driver pair | Freshness of the most recent meeting and recency-weighted win/loss balance, with a ten-Grand-Prix half-life measured by archive event IDs |
| Driver pair | Signed streak of consecutive results in their most recent shared starts, capped at five and divided by five |

The prepared [driver context table](../../modeling/training-data/race_rank_driver_context.csv) is built from observed results through each cutoff. The loader derives pair context from the existing matchup table, so it can use any prepared window length. All three context variants add the same individual and pair features together.

## Evaluation

Each model refits on the preceding 120 completed races for each of the 686 forecast cutoffs from 1990 through 2026 Las Vegas. Each fit starts from seed 2026 and runs 48 AdamW updates at learning rate 0.009 and weight decay 0.01, sampling eight races with replacement per update. The loss averages binary cross-entropy over observed pairs within a race and gives each sampled race equal weight. Driver feature scaling is fit within each training window. [Head-to-head scoring definitions](../xgboost-head-to-head/README.md#accuracy-and-roc-auc).

## Reproduce

```sh
python scripts/prepare_ranking_data.py
python scripts/backtest_rankings.py --model gru-head-to-head --model tcn-head-to-head \
  --model gru-head-to-head-context --model tcn-head-to-head-context \
  --model transformer-head-to-head --model transformer-head-to-head-context \
  --head-to-head-meetings 20 --jobs 6

python scripts/fit_ranking_model.py --model transformer-head-to-head-context --head-to-head-meetings 20 \
  --event-id 1170 --output /tmp/transformer-forecast.csv --matchups-output /tmp/transformer-matchups.csv
```

[Aggregate and season scores](summary.csv) · [Metrics by race](by-race.csv) · [Driver forecasts](forecasts.csv)
