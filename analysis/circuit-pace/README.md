# Circuit pace forecasts

The winner model and pairwise ranker each fit a linear score to the same inputs and training races. Both forecast from the end of the preceding Grand Prix and use the scheduled circuit layout. The candidate roster comes from the preceding weekend.

The [adaptation comparison](ADAPTATION.md) tests how quickly the models respond to early wins and changes in car pace.

## Shared inputs

| Inputs | How they are computed |
| --- | --- |
| Four constructor inputs | Recent qualifying pace, clean-lap race pace, classified finishing percentile and classification rate. The half-life is three races for pace and finishes and ten races for classification. Prior-season observations receive half weight. |
| Three driver inputs | Qualifying pace, clean-lap pace and classified finish relative to the driver’s constructor mean in each past race. These estimates have a 12-race half-life. |
| Two circuit adjustments | Constructor qualifying and race pace on earlier visits minus its short-term form before each visit. Weight each residual by course similarity and recency, with a 24-race half-life and half weight for earlier seasons. Shrink both adjustments toward zero. |
| Recent driver and constructor ranks (optional) | Driver finishing and qualifying ranks, and the constructor’s Grand Prix points rank, for the preceding `N` calendar rounds. Constructor ranks sum the two highest-scoring drivers’ Grand Prix points, use average ranks for ties, and enter the model as within-race percentiles. |
| Driver finishes at the target circuit (optional) | The driver's `K` most recent classified finishes at the same circuit. This history follows the circuit ID across layout changes. |

Same-layout similarity is 1. For different layouts, similarity is `exp(-distance / 2)`. Distance is the sum of squared differences in log lap length (scale 0.25), corners per kilometre (scale 1.25) and past qualifying speed (scale 25 km/h). Add 2 when the layouts have different circuit types. Qualifying speed averages the fastest valid lap speed from up to three already completed visits per layout. Omit the speed difference if either layout has no such observation. If the target layout is unavailable, both circuit adjustments are zero. The scale values are fixed in this comparison. [F1DB layouts](../../data/grand_prix_circuits.csv) · [Features](../../modeling/training-data/race_rank_circuit_pace.csv) · [Implementation](../../modeling/circuit_pace.py)

The calendar window retains each race’s slot when a driver misses the race or has a missing rank. Circuit finish history only advances with a classified finish. Every rank has an availability flag and uses zero as the encoded value when missing. A five-race calendar window and three-finish circuit window produce 45 inputs, including the availability flags. [Driver rank table](../../modeling/training-data/race_rank_recent_ranks.csv) · [Constructor rank table](../../modeling/training-data/race_rank_constructor_history.csv)

Set `--rank-history N --circuit-finish-history K` when fitting or backtesting. Each window defaults to zero. The checked-in tables support up to ten for each window. For larger windows, regenerate prepared data with `--max-rank-history N --max-constructor-history N --max-circuit-finish-history K` using positive export sizes.

### Expected grid and pace in traffic

`--expected-grid` uses three inputs for each driver. It estimates their expected qualifying percentile, chance of qualifying in the top two, and that chance multiplied by how much more often a top-two qualifier wins at this layout than across all recent races. The projected qualifying pace sums the constructor's recent qualifying pace, the driver adjustment and the circuit adjustment. The estimator simulates 1,024 qualifying orders, with the noise scale estimated from the last 500 available centered qualifying errors. It uses qualifying order as the starting-position proxy. The layout statistic uses up to 12 earlier visits and shrinks toward the rate across the last 120 Grands Prix. [Implementation](../../modeling/starting_position.py)

`--traffic-pace` estimates how much slower a constructor's cars ran when close behind another car, plus the driver's difference from their constructor's average. For each completed race, it reconstructs crossing times from contiguous lap durations and estimates the gap to the preceding car at the start of the lap. It compares gaps of at most 1.5 seconds with gaps of at least 3 seconds within the same driver, race third and eight-lap stint-age band. Stint age is estimated from recorded pit stops. A band needs at least two laps in each condition. The comparison uses lap time relative to the same-lap field median, filtering pit-adjacent laps and unusually slow laps. Historical tyre compounds are unavailable in these tables. Results are descriptive estimates rather than causal effects. [Implementation](../../modeling/traffic_pace.py) · [Lap and pit timing sources](../../data/seasons/README.md#sources-and-acknowledgments)

## Training objectives

Both models use the previous 120 Grands Prix. They fit on the subset where the actual winner was on the forecast roster, with the same feature standardization and L2 penalty. Both score every forecast entrant.

- `circuit-pace-winner` learns one choice per race. It assigns the winner label 1 and the other forecast entrants label 0. The race-wide softmax yields win probabilities, and the loss is the negative log probability of the actual winner. The export includes `win_probability`.
- `circuit-pace-pairwise` learns whether one observed starter finished ahead of another from the difference in their features. Each training race has equal total weight. The model sorts drivers by their fitted scores. A score difference defines the head-to-head probability through a sigmoid.

## Backtest

The table excludes season openers to match the championship-leader comparison. All other completed Grands Prix from 2000 through Las Vegas 2026 are included. Head-to-head AUC averages race-level AUC over pairs whose drivers both started.

| Metric | Winner model | Pairwise model |
| --- | ---: | ---: |
| Winner picks, all 497 races | 221/497 | 214/497 |
| Winner picks, 2018–2025 | 84/165 | 86/165 |
| Winner picks, 2018 through Las Vegas 2026 | 91/185 | 91/185 |
| Winner picks, 2026 through Las Vegas | 7/20 | 5/20 |
| All three podium drivers, all races | 59/497 | 63/497 |
| Exact podium order, all races | 23/497 | 17/497 |
| Head-to-head AUC, all races | 0.79698 | 0.79736 |

The championship leader picked 197 of 497 winners, including 85 of 185 since 2018 and 7 of 20 in 2026. The season-bootstrap 95% interval for the winner model’s advantage over the pairwise model across all 497 races was −1.43 to +4.32 percentage points.

### Optional rank histories

| Inputs | Winner model, all | Pairwise model, all | Winner model, 2026 | Pairwise model, 2026 |
| --- | ---: | ---: | ---: | ---: |
| Nine base features | 221/497 | 214/497 | 7/20 | 5/20 |
| Add five recent rounds | 192/497 | 201/497 | 5/20 | 6/20 |
| Add three circuit finishes | 217/497 | 202/497 | 7/20 | 5/20 |
| Add both windows | 191/497 | 204/497 | 6/20 | 6/20 |

The histories are opt-in. Both expanded models picked fewer winners than their nine-feature versions over the 497 races.

### Expected grid and traffic experiments

| Inputs | Winner model, all | Pairwise model, all | Winner model, 2026 | Pairwise model, 2026 |
| --- | ---: | ---: | ---: | ---: |
| Nine base features | 221/497 | 214/497 | 7/20 | 5/20 |
| Add expected grid | 223/497 | 215/497 | 6/20 | 5/20 |
| Add pace in traffic | 213/497 | 213/497 | 6/20 | 5/20 |
| Add both | 213/497 | 215/497 | 6/20 | 5/20 |

Expected grid added two and one correct winner picks respectively over the full sample. From 2018 through Las Vegas 2026 it reduced winner picks from 91 to 89 in the winner model and from 91 to 87 in the pairwise model. Both feature blocks are opt-in. To reproduce an experiment, append `--expected-grid`, `--traffic-pace` or both to the backtest command and write each result to its own output directory.

## Reproduce

```sh
python scripts/build_data.py
python scripts/prepare_ranking_data.py
python scripts/backtest_rankings.py --model circuit-pace-winner --model circuit-pace-pairwise \
  --first-year 2000 --last-year 2026 --exclude-season-openers --output-dir /tmp/f1-circuit-backtest

python scripts/prepare_ranking_data.py --output-dir /tmp/f1-circuit-next \
  --next-race 1171 2026 22 'Qatar Grand Prix' lusail
python scripts/fit_ranking_model.py --model circuit-pace-winner \
  --training-data /tmp/f1-circuit-next --output /tmp/f1-circuit-winner.csv
python scripts/fit_ranking_model.py --model circuit-pace-pairwise \
  --training-data /tmp/f1-circuit-next --output /tmp/f1-circuit-pairwise.csv
```

F1DB supplies circuit layout metadata. The idea of a circuit-specific car estimate draws on Racinglines’ public methodology. This project estimates the adjustment from earlier constructor pace residuals. [Data attribution](../../ATTRIBUTION.md) · [Racinglines methodology](https://racinglines.bet/docs/f1/)
