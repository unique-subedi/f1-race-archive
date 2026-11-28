# Driver head-to-head history

This report uses five recent meetings. See the [head-to-head window comparison](../head-to-head-windows/README.md) for the 10-, 15-, 20-, and 30-meeting results.

Adding past head-to-head results to the linear pairwise model yielded **272 correct winner picks in 686 races (39.7%)**, compared with 264 (38.5%) using the same individual-driver features. Average matchup log loss fell from **0.5738 to 0.5727**. The comparison uses the same 1990–2026 races and 120-race rolling training windows. [Summary](summary.csv), [race-by-race metrics](by-race.csv).

| Model | Winner | All 3 podium drivers | Exact podium order | Correct driver pairs | Matchup Brier score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Linear pairwise with individual finish history | 264/686 | 82/686 | 27/686 | 72.77% | 0.1944 |
| Linear pairwise with head-to-head history | **272/686** | 81/686 | 23/686 | 72.79% | **0.1940** |

The eight additional winner picks equal a gain of 1.17 percentage points. The paired 95% season-block bootstrap interval was −0.29 to +2.66 points. The log-loss change was −0.00117 with a corresponding interval of −0.00153 to −0.00083. Each statistic uses 10,000 resamples of the test seasons with replacement, NumPy seed 2026, race-weighted differences, and 2.5th and 97.5th percentile bounds.

## Two probability estimates

The [prepared matchup table](../../modeling/training-data/race_rank_matchups.csv) records comparable Grands Prix the two drivers both started, newest first, and their complete career totals through the cutoff. History begins with the 1950 archive. The order comes from the published result rows, including retirees and disqualified starters as ordered by the archive. A driver with multiple entries contributes the first result, and pairs with the same official numeric rank are skipped. A historical probability uses `(driver_1_wins + 1) / (driver_1_wins + driver_2_wins + 2)`. A pair without a meeting begins at 50%.

The fitted model combines both drivers' individual features, five past meeting outcomes, and the smoothed career probability. Each recent meeting contributes +1, −1, or 0 for a win, loss, or missing meeting. The career input is `2 × historical_probability − 1`. The model adds a learned linear contribution from these six inputs to the logit from the driver feature differences. It fits by pairwise logistic loss with the same L2 penalty and equal race weights as the linear baseline. Reversing the driver order reverses the logit, so the two forecast probabilities sum to one.

Drivers rank by their average predicted probability of finishing ahead of the other forecast entrants. This gives a grid order even if separate matchup probabilities imply a cycle. In the [2026 Las Vegas example](las-vegas-example-matchups.csv), the archived career estimate gave Lewis Hamilton a **53.9%** chance of finishing ahead of Max Verstappen. The next-race model gave him **33.6%** using the information available after São Paulo. These are estimates for finishing ahead of one rival.

Matchup log loss and Brier score average over pairs where both predicted drivers actually started, with equal weight per target race. The correct-driver-pair percentage in the table uses the 368 races where the entire forecast field matched the starters. Winner and podium metrics use all 686 races. The driver forecasts are in the [window sweep](../head-to-head-windows/forecasts.csv) under `linear-head-to-head` with five meetings and in the [finish-history comparison](../finish-history/forecasts.csv) under `linear-pairwise`. [Reproduction commands](../../modeling/README.md).
