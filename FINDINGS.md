# First findings

The snapshot covers **1,170 championship Grands Prix**, from 1950 through the 2026 Las Vegas Grand Prix. It contains 27,753 Grand Prix race result rows and 27,170 main qualifying result rows. A single-lap best is available on 26,571 of the qualifying rows (97.8%).

The additional CSVs contain 16,383 qualifying session result rows and 612 sprint race result rows.

The grid, qualifying and winning-margin comparisons use complete seasons through 2025.

## Starting position and race results

| Grid | Starts | Wins | Win rate | Podiums | Podium rate |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 501 | 259 | 51.7% | 395 | 78.8% |
| 2 | 497 | 121 | 24.3% | 327 | 65.8% |
| 3 | 500 | 53 | 10.6% | 260 | 52.0% |
| 4 | 499 | 24 | 4.8% | 169 | 33.9% |
| 5 | 502 | 10 | 2.0% | 100 | 19.9% |
| 6 | 500 | 11 | 2.2% | 74 | 14.8% |
| 7 | 498 | 7 | 1.4% | 50 | 10.0% |
| 8 | 500 | 3 | 0.6% | 25 | 5.0% |
| 9 | 500 | 1 | 0.2% | 17 | 3.4% |
| 10 | 496 | 5 | 1.0% | 21 | 4.2% |

The table uses numeric starting-grid positions in 2000–2025. Non-starters and pit-lane starts are excluded. Retirements and disqualifications after starting count in the denominator.

### How often did the driver starting first win at each circuit?

| Circuit | Wins from first | Starts from first | Win rate |
| --- | ---: | ---: | ---: |
| Circuit de Monaco | 15 | 24 | 62.5% |
| Autodromo Nazionale Monza | 16 | 26 | 61.5% |
| Autódromo José Carlos Pace | 11 | 25 | 44.0% |
| Circuit de Spa-Francorchamps | 11 | 24 | 45.8% |
| Silverstone Circuit | 9 | 27 | 33.3% |

These are historical rates from selected circuits. They also reflect which drivers and teams started first, plus race conditions and retirements.

## The quickest qualifying lap sometimes came from someone other than P1

Across 391 knockout qualifying events from 2006–2025, another classified driver set a strictly faster lap than P1 in 61 events (15.6%). The comparison uses each driver's quickest recorded time across Q1, Q2 and Q3. Each driver's qualifying rank comes from the session classification.

At the 2025 Hungarian Grand Prix, Lando Norris qualified P3 and set a lap 0.482 seconds quicker than P1 qualifier Charles Leclerc's best.

## How close was the race for the win?

Of 503 races with a timed runner-up in 2000–2025, 49 had a winning margin under one second. The median margin was 5.953 seconds. The smallest was 0.011 seconds at the 2002 United States Grand Prix, where Rubens Barrichello beat Michael Schumacher.

## Driver vs. constructor by season

The full-history analysis uses **16,812 classified entries across 1,170 Grands Prix**, from 1950 through the 2026 Las Vegas Grand Prix. The chart includes the partial 2026 season.

![Two lines compare driver-only and constructor-season-only predictions of classified finishes by year](analysis/driver-vs-constructor-by-season.png)

| Seasons | Driver-only mean annual R² | Constructor-season-only mean annual R² | Constructor led |
| --- | ---: | ---: | ---: |
| 1950–1959 | 23.4% | 17.9% | 2 of 10 |
| 1960–1969 | 25.5% | 4.4% | 0 of 10 |
| 1970–1979 | 24.1% | 20.8% | 4 of 10 |
| 1980–1989 | 34.0% | 38.1% | 6 of 10 |
| 1990–1999 | 41.8% | 53.8% | 10 of 10 |
| 2000–2025 | 40.6% | 59.0% | 26 of 26 |

Driver identity led throughout the 1960s. The models were closer in the 1970s and 1980s. The constructor-season model led every complete season from 1990 through 2025. Each period in the table gives every season equal weight. [Annual scores and sample sizes](analysis/driver-vs-constructor-by-season.csv).

### Method

1. **Choose the race entries.** Read `data/grand_prix_results.csv` and retain entries with a numeric `race_rank`. Use all constructors and championship Grands Prix, including the Indianapolis 500 rounds. Keep separately listed shared-drive entries. Each event needs at least two classified entries. The outcome uses finishing positions, so it also includes classified entries with no recorded elapsed time.
2. **Put finishing positions on a common scale.** Sort each event by race rank and assign zero-based positions. Entries tied on race rank share the mean of the positions they occupy. For an event with `n` classified entries, the outcome is `position / (n - 1) - 0.5`. Lower values indicate better finishes.
3. **Fit two separate ridge regressions.** Both use a Grand Prix intercept. One adds an effect for each `driver_id`, held constant across the archive. The other adds an effect for each `(team_id, season)` pair. Minimize the sum of squared residuals plus twice the sum of squared driver or constructor-season coefficients. Race intercepts are unpenalized. Centering within races removes those intercepts from the solve.
4. **Hold out whole weekends.** Assign each event to one of five folds using `(round - 1) % 5`. Fold zero holds out rounds 1, 6, 11, and so on in every season. Train each model on four folds pooled across the archive and predict the fifth. Use zero for a driver or constructor-season absent from training, then subtract the mean prediction within the held-out race. Each race is predicted once. Training can include races before and after a held-out weekend.
5. **Score each season.** Sum the squared prediction errors over its held-out results. Compute `R² = 1 - squared prediction error / squared baseline error`. The baseline predicts zero, the mean relative finishing position, for every entry. A negative score means the model has more squared error than the baseline.

The scores describe predictive performance within the archive. Driver assignments, car specifications, reliability, and the number of observations per constructor-season can all affect them.

### Reproduce the chart and scores

The model and report use the Python standard library. The chart renderer uses Matplotlib and the included Barlow fonts.

```sh
python3 scripts/driver_vs_constructor.py
python3 scripts/analyze.py
python3 -m pip install -r requirements-chart.txt
python3 scripts/plot_driver_vs_constructor.py
```

## Champions and race-time dominance

See the [championship analysis](CHAMPIONS.md) for early-career percentiles, timing replays of the title races, and season and career dominance rankings.

Regenerate this report with `python3 scripts/analyze.py`.
