# How quickly do forecasts recognize a repeat winner?

An episode starts after a driver's first Grand Prix win of a season. Score the following five Grand Prix forecasts when all five are available in the same season. For the main comparison, the driver must have won at most one of the five Grands Prix preceding the trigger. A **breakout** means the driver won at least two of the five follow-up races. An **isolated win** means they won zero. Episodes with one follow-up win are included in the export as a separate category.

The score records the first race after the trigger when a model puts that driver first, how many of the follow-up wins it picks, and the average probability assigned to the driver on those wins when the model outputs win probabilities. The isolated-win count records how often the same model promotes a driver after a first win that did not repeat within five races. The repeat-win categories use outcomes to define evaluation cohorts. Each forecast is already fixed at the preceding Grand Prix cutoff. When forecasts include the cutoff column, the scorer verifies it against the archive.

## Features and models compared

The linear winner model, linear pairwise ranker, and winner-trained XGBoost use the same nine [circuit pace inputs](README.md#shared-inputs) as their baseline. Each is tested with these features separately and together:

| Feature group | Definition |
| --- | --- |
| Faster constructor form | Constructor qualifying pace, clean-lap race pace, and classified finish form measured at a 1.5-race half-life and compared with an eight-race estimate. Past seasons receive half weight. |
| Improvement confirmed by both cars | In each completed race, subtract the constructor's prior form and each driver's usual teammate-relative difference from their observed pace. Take the smaller gain when at least two cars have timing for that measure. Smooth the resulting qualifying and race pace gains over a three-race half-life. |
| Faster teammate-relative form | Driver qualifying pace, clean-lap race pace, and classified finish relative to their team, contrasting 1.5-race and 12-race half-lives. |

Each fit uses the 120 Grand Prix snapshots through the cutoff. The **previous-winner** baseline picks the driver who won the preceding race. The **team then previous winner** rule starts with the linear pace model's favorite. When the previous winner drives for that same constructor in the forecast roster, the rule picks the previous winner.

### Learned win momentum

The win-momentum bundle supplies four continuous inputs. It measures the driver's recent win rate, the constructor's recent win rate, and the driver's share of the constructor's recent wins when that driver started for it. The fourth input multiplies the constructor win rate by the driver share centered at 0.5. Each observation has a two-race half-life, with weights shrinking toward prior rates of 5% for drivers, 10% for constructors, and a 50% share of team wins. The priors carry weight one, one, and two respectively. The model learns the weights on these inputs from earlier races. `win-momentum-and-pace` combines these four inputs with all three fast-update pace blocks. [Prepared features](../../modeling/training-data/race_rank_win_momentum.csv) · [Implementation](../../modeling/winner_profile.py)

| Model | Winner picks without momentum | Winner picks with momentum | With momentum, 2026 |
| --- | ---: | ---: | ---: |
| Linear circuit-pace winner | 221/497 | 211/497 | 6/20 |
| Linear circuit-pace pairwise | 214/497 | 210/497 | 6/20 |
| Winner-trained XGBoost | 212/497 | 217/497 | 7/20 |

The tree winner model's 2026 score rose from four to seven. Before 2025 it moved 13 of 19 breakout drivers to favorite within three races, up from 10 of 19. Both versions favored four of 45 isolated winners within the same window. With momentum, the tree first picked Piastri for Miami and Antonelli for Canada. Combining momentum and all faster pace features yielded 220 correct picks in 497 races, with six of 20 in 2026.

## Results

The comparison scores 124 first-win episodes from 2000 through Las Vegas 2026. Before 2025, the group with at most one win in the prior five races contains 19 breakouts and 45 isolated wins. The breakouts account for 47 follow-up wins. Selected results from that group are below.

| Method | Breakout driver favored within three races | Isolated winner favored within three races | Follow-up wins picked |
| --- | ---: | ---: | ---: |
| Previous race winner | 19/19 | 45/45 | 23/47 |
| Linear circuit-pace winner model | 12/19 | 2/45 | 22/47 |
| Linear circuit-pace pairwise model | 13/19 | 3/45 | 26/47 |
| Pairwise model with all fast-update features | 12/19 | 6/45 | 30/47 |
| Winner-trained XGBoost with both-car confirmation | 11/19 | 5/45 | 20/47 |
| Circuit-pace team, then previous winner | 15/19 | 9/45 | 21/47 |

The team rule favored Piastri and Antonelli at the race immediately after each driver's first win in China. It picked two of Piastri's three follow-up wins and three of Antonelli's four in the next five races. It picked 10 of 20 winners in 2026, compared with seven for the linear circuit-pace winner model. Across all 497 races the team rule picked 212 winners and the linear winner model picked 221. The pairwise model with all fast-update features picked 206 winners overall versus 214 for the pairwise baseline. The 2025 and 2026 cases motivated the experiment, so their results are exploratory.

### Historical rules for comparison

The comparison also tests switching to a driver who won at least two of the preceding three Grands Prix in the same season. One version switches whenever that driver is on the forecast roster. The other also requires the driver to be on the circuit-pace favorite's constructor.

| Rule | All races | 2025 | 2026 | Earlier breakout drivers favored within three | Earlier isolated winners favored within three |
| --- | ---: | ---: | ---: | ---: | ---: |
| Circuit-pace winner model | 221/497 | 8/23 | 7/20 | 12/19 | 2/45 |
| Switch after two wins in three | 202/497 | 7/23 | 7/20 | 17/19 | 2/45 |
| Switch after two wins in three, same constructor | 222/497 | 9/23 | 9/20 | 14/19 | 2/45 |

Both versions first picked Piastri for Saudi Arabia after his Bahrain win, and Antonelli for Miami after his Japan win. In the five races after each driver's first win of the season, the same-constructor version picked two of Piastri's three follow-up wins and two of Antonelli's four. The automatic version picked three of Antonelli's four. The same-constructor version switched the baseline's top pick on 29 of the 497 races.

### Learned constructor-first model

`circuit-pace-team-winner` uses the same rolling inputs and the existing [constructor-first XGBoost fit](../../modeling/winner_rankers.py). The first choice model estimates the chance each constructor wins from the mean and maximum of its drivers' feature values. The second learns which driver wins within the winning constructor from individual features. The driver model trains on earlier winning constructors where the forecast roster included the winner and at least one teammate. At inference both probabilities are estimated for every entrant.

`P(driver wins) = P(constructor wins) × P(driver wins | constructor wins)`. The driver's final win probability determines their rank. The model uses the trailing 120 races for both fits. With `--win-momentum`, each stage can learn from recent driver and team wins.

| Method | All races | 2018 onward | 2026 |
| --- | ---: | ---: | ---: |
| Same-team previous-winner rule | 212/497 | 84/185 | 10/20 |
| Learned constructor-first XGBoost | 215/497 | 87/185 | 6/20 |
| Learned constructor-first XGBoost with win momentum | 222/497 | 89/185 | 6/20 |
| Direct winner XGBoost with win momentum | 217/497 | 88/185 | 7/20 |

The constructor-first model with win momentum picked one of Antonelli's four repeat wins in the five-race window. The version using the nine pace inputs picked two. Both first put Piastri first after the last of his repeat wins in that window. These results show that learning two conditional probabilities recovered the full-period winner accuracy of the circuit-pace model, with a slower response in the two episodes that motivated the heuristic.

## Reproduce

```sh
python scripts/compare_adaptive_pace.py --first-year 2000 --last-year 2026 \
  --output-dir /tmp/f1-adaptation
python scripts/backtest_breakouts.py --forecast adaptive /tmp/f1-adaptation/forecasts.csv \
  --forecast current-xgboost analysis/selected-xgboost/forecasts.csv \
  --output-dir /tmp/f1-adaptation/stress-test
```

Use `--following-races` and `--minimum-repeat-wins` to change the benchmark's episode definition. See [feature generation](../../modeling/adaptive_pace.py), [model comparison](../../scripts/compare_adaptive_pace.py), and [episode scoring](../../scripts/backtest_breakouts.py).

Add `--include-rule-baselines` to the comparison command to reproduce the historical deterministic rules. To compare just the learned win feature against the pace baseline, use `--bundle baseline --bundle win-momentum`. In the regular circuit winner and pairwise commands, enable the feature with `--win-momentum`. Use `--model circuit-pace-xgboost-winner` to select the tree winner model.

For the learned constructor-first result, run `python scripts/backtest_rankings.py --model circuit-pace-team-winner --win-momentum --first-year 2000 --last-year 2026 --exclude-season-openers --output-dir /tmp/f1-team-winner`.
