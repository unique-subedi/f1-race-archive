# Five recent Grand Prix finishes

Adding each driver's last five official positions raised the linear pairwise model's exact podium count from 20 to 27 out of 686 races. The winner count fell by one, from 265 to 264. XGBoost with the latest snapshot picked four more winners. Both recurrent models picked fewer winners with the extra features. [Summary](summary.csv), [race-by-race results](by-race.csv).

| Model | Winners, original → with five finishes | All three podium drivers, original → with five finishes | Exact podium, original → with five finishes |
| --- | ---: | ---: | ---: |
| Previous race order | 232 → 232 | 47 → 47 | 11 → 11 |
| Linear pairwise | 265 → 264 | 78 → 82 | 20 → 27 |
| XGBoost | 256 → 260 | 65 → 73 | 23 → 23 |
| XGBoost with six snapshots | 241 → 241 | 62 → 68 | 15 → 13 |
| RNN | 259 → 237 | 79 → 76 | 21 → 25 |
| LSTM | 262 → 244 | 71 → 68 | 20 → 20 |
| Transformer | 251 → 251 | 62 → 70 | 14 → 18 |

Each driver gets the numeric finish from each of the previous five Grands Prix, in calendar order. A race with no official numeric finish for that driver leaves a blank in the prepared data. The ranker receives zero for both the position and the availability flag in that slot. The same data and missing-value rule apply to both drivers in a training pair. The existing last-race percentile stays part of the feature set, and the previous-race baseline continues to use it alone.

The comparison uses the [original 686 race cutoffs](../walk-forward/README.md) and the same 120-race windows and hyperparameters. Season and race metadata, labels, and forecast candidates are identical across runs. The [separate head-to-head experiment](../head-to-head/README.md) adds the two drivers' direct history to this individual-driver feature set. [Driver forecasts](forecasts.csv), [reproduction commands](../../modeling/README.md).
