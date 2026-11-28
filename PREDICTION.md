# Predicting the next Grand Prix

The [larger rolling-window comparison](analysis/walk-forward/README.md) refits after every Grand Prix and includes XGBoost and three sequence models.

This backtest issues a forecast after each Grand Prix for the next Grand Prix in the same season. It scores 185 forecasts from 2018 through the 2026 Las Vegas Grand Prix. The candidate field and team assignments come from the preceding round, while the next circuit comes from the calendar as represented in the archive. Each season opener falls outside this setup. The inputs use previous race and qualifying performance, with no grid or grid-penalty fields.

## What is easier to predict?

| Model | Winner right | Same three on podium | Exact podium order | Mean place error | Winner log loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| Last race | 67/185 | 16/185 | 3/185 | 4.40 | 2.165 |
| Sequential Elo | 81/185 | 16/185 | 5/185 | 3.85 | 1.653 |
| Constructor form | 61/185 | 26/185 | 4/185 | 3.81 | 1.921 |
| Team, driver and circuit fitted on winner | 83/185 | 19/185 | 6/185 | 3.74 | 1.598 |
| Team, driver and circuit fitted on ordered podium | 84/185 | 18/185 | 7/185 | 3.71 | 1.677 |
| Team, driver and circuit fitted on full order | 80/185 | 19/185 | 8/185 | 3.71 | 2.300 |
| Team, driver, circuit and lap pace fitted on winner | **92/185** | 20/185 | 5/185 | 3.68 | **1.542** |
| Continuous finish score | 84/185 | 20/185 | 5/185 | **3.66** | 1.627 |
| Pairwise rank | 84/185 | 21/185 | 6/185 | **3.66** | 1.630 |

For the winner fit with lap pace, the gap between picking the winner and naming all three podium drivers was 38.9 percentage points. It averaged 1.73 correct podium drivers per race. The best result for all three in any order came from constructor form. The full-order fit gave the most correct ordered podiums.

Pairwise training and fractional-score training produced effectively the same rankings. Both got 74.4% of driver pairs right. Pairwise training picked one more podium and yielded a mean place error 0.004 lower. The paired 95% season-block interval for that difference was −0.016 to +0.008 places, using the same bootstrap settings as below.

The 139 races with identical predicted and actual driver fields were eligible for full-order scoring. Every model had zero exactly correct full finishing orders. The continuous-score model ordered 74.4% of driver pairs correctly, compared with 74.3% for the winner fit with lap pace. The mean rank errors of 3.66 and 3.68 were close. The continuous-score model’s mean absolute error on the 0-to-1 finish scores was 0.185, compared with 0.181 for the winner fit’s implied finish scores. The comparison uses the race archive’s published result order, which includes retirees and disqualifications. The order may give an arbitrary distinction to two retirees with the same credited lap count.

The winner fit with lap pace took 16 of 21 winner picks in 2023, 5 of 23 in 2024 and 7 of 20 in the 2026 partial season. Its 95% season-block bootstrap interval for winner-pick accuracy was 38.8%–61.1%, computed by resampling nine seasons with replacement 10,000 times with seed 2026. This describes variation across the tested seasons. Model comparisons use the same test races.

## Inputs, targets and loss

Each race supplies one feature vector **x** per forecast entrant. The richer models use the constructor’s recent finish percentile, qualifying percentile and percentage qualifying gap to the field’s fastest recorded qualifier, the driver’s recent finishing and qualifying performance relative to their constructor’s entrant average, sequential Elo, the constructor’s recent mechanical retirement rate, and its finish and qualifying performance at the target circuit relative to its level entering each prior visit. The models using lap pace add team race-lap pace and driver race-lap pace relative to their teammate group. Each exponential update puts 35% weight on the new race. Circuit estimates are shrunk by multiplying them by visits divided by visits plus three.

Race-lap pace uses the median of each driver’s percentage advantage over the field median on the same numbered lap. It excludes lap 1, recorded pit laps and the laps immediately before and after them, laps beyond a driver’s credited distance, and disqualified drivers. A field reference needs eight drivers. A driver estimate needs eight usable laps. Laps whose field median exceeds 112% of the race median of those references are filtered as unusually slow. Missing pace observations leave the existing form estimate in place. This is an estimate from recorded times and can still reflect fuel, tyres, traffic and strategy.

Elo begins with zero team and driver ratings. After each race, each driver’s observed wins against the other drivers in the published order are compared with logistic win expectations based on the sum of team and driver ratings. The team update is 1.5 times its average residual. The driver update is its residual minus that team average. At each season boundary the team rating is multiplied by 0.55 and the driver rating by 0.80. Recent constructor form is halved toward its starting prior.

The model assigns driver *i* a score *sᵢ = βᵀxᵢ*, after standardizing each feature using the training seasons. The ranking sorts drivers by decreasing score. Equal scores break ties in the order of the preceding race result. The score export centers the scores within each race for readability. The expected finishing position is one plus the sum of the probabilities that each other forecast entrant finishes ahead, using logistic probabilities from the two drivers’ score difference.

For the choice models, the target **y** is the observed driver chosen at each scored place. For the winner fit, one choice per race uses the entire forecast field. For the ordered podium fit, three choices per race use the field remaining after each actual finisher is removed. The full-order fit continues until one entrant remains. A training race with an unforecast driver in the scored places is skipped. Training the full order also requires an exact match between the forecast and actual driver fields.

At each choice, driver *i* receives probability exp(*sᵢ*) divided by the sum of exp(*sⱼ*) over the remaining field. Fitting minimizes the mean negative log of the probability assigned to the actual driver at each choice plus 0.035/2 times the sum of squared coefficients. This is a conditional logit for the winner and a Plackett–Luce ranking likelihood for the podium and full-order fits. The last-race and Elo baselines fit a single weight by the winner loss.

### Continuous finish score

The continuous-score model uses the same features as the winner fit with lap pace. In each training race, a driver finishing at position *r* among *N* starters gets target *y = (N − r) / (N − 1)*. In a 20-driver field, P1 receives 1, P5 receives 15/19, and P20 receives 0. The target records the fraction of opponents the driver finished ahead of. Drivers with no observed place supply no score target. An entrant present in both the forecast and result receives a target based on the actual field size.

The model predicts *ŷ = sigmoid(b + βᵀx)*. The training loss is the mean of *−y log(ŷ) − (1 − y) log(1 − ŷ)* plus 0.035/2 times the sum of squared feature weights. The intercept is unpenalized. Sorting *ŷ* gives the ranking. Forecasted finish position in the assumed field is *N − (N − 1)ŷ*.

The forecast’s finish score estimates the chance of beating a randomly selected rival. A separate win-probability column uses a softmax of the model’s logits multiplied by a nonnegative scale fitted on the same eight training seasons. That scale calibrates winner probabilities and leaves the ranked picks unchanged. Finish-score errors in the comparison use the 139 matched fields.

### Pairwise rank

The pairwise model uses the same driver features as the fractional-score fit. Its training row is a pair of drivers who both appeared in the forecast and in the published order for the same race. The target is 1 if the first driver finished ahead of the second driver and 0 otherwise. The input is the difference between their standardized feature vectors. Every race has equal training weight, divided equally across its pairs.

The model assigns driver *i* strength *sᵢ = βᵀxᵢ* and estimates the probability that *i* finishes ahead of *j* as *sigmoid(sᵢ − sⱼ)*. It minimizes binary cross-entropy on these matchups with the same L2 penalty. The driver’s 0-to-1 finish score is the average of those probabilities against the rest of the forecast field. Sorting strength or average probability gives the same order. The probabilities of the two outcomes in a matchup sum to one, so the finish scores average 0.5 over the forecast field. Winner probabilities use a separate softmax scale fitted on the same training years, as in the fractional-score model.

For winner scoring, an outside-field category receives probability (outside winners + 0.5) divided by (training race count + 1). The remaining probability is shared across forecast entrants. There was one outside-field winner in the test, Carlos Sainz at the 2024 Australian Grand Prix. The roster from the preceding archived results omitted him. The other-driver category has a probability but no assigned rank.

## Walk-forward evaluation

For each test year the coefficient fit uses the previous eight seasons. The coefficients stay fixed during that test year. The historical feature state updates after every race before forecasting the next one. The state begins in 2008. A future-event mutation check changed the next race’s roster, qualifying, running order and lap pace. It changed the outcome labels and the following forecast’s inputs, while the forecast issued before the altered race stayed identical.

This is a historical reconstruction using the archive’s eventual classifications for prior rounds. It assumes the identity and circuit of the next held event were known when the forecast was issued. The archive lacks versions of classifications and entry lists as originally published at every cutoff. Scoring a new forecast before FP1 would give a prospective test.

## Reproduce

Run from the repository root with Python and NumPy. The published outputs were tested with NumPy 2.0.2.

```sh
python3 -m pip install numpy==2.0.2
python3 scripts/backtest_race_predictions.py
```

- [Driver forecasts](analysis/race-prediction/forecasts.csv) include the forecast and actual 0-to-1 finish scores, ranking score, rank, expected finishing position and win probability.
- [Fitted coefficients](analysis/race-prediction/coefficients.csv) include the training window, feature scaling, weights, intercept and win-probability scale.
- [Summary](analysis/race-prediction/summary.csv), [season breakdown](analysis/race-prediction/by-season.csv) and [race-by-race scores](analysis/race-prediction/by-race.csv) include the accuracy and probability metrics.
