# Formula 1 champions and race-time dominance

The cohort, timing replay, and dominance analyses use complete World Championship seasons through 2025. The milestone chart also includes Kimi Antonelli, who clinched his first title in 2026. See the [pinned F1DB release](https://github.com/f1db/f1db/releases/tag/v2026.21.0) and [data and source acknowledgments](ATTRIBUTION.md).

## What eventual champions did early

Among drivers who debuted in 1980–2015 and accumulated at least one season-equivalent of starts, **4 of 14 eventual champions** won during that first season-equivalent, compared with **1 of 128 drivers without a title through 2025**. The corresponding podium counts were 7 of 14 and 25 of 128. Among drivers with at least ten paired qualifying results, 6 of 14 champions and 39 of 116 other drivers outqualified their teammate in a majority of those sessions. [Early-career counts](analysis/champions/early-career-cohorts.csv).

Among the 36 champions through the 2026 Mexico City Grand Prix, the calendar-adjusted first-win and first-title percentiles have a Spearman correlation of **0.55**. Verstappen reached his first win at the 63rd percentile and his first title at the 10th. Keke Rosberg reached those milestones at the 20th and 66th percentiles respectively. Rosberg clinched the 1982 title two starts after his first win. [Milestone data](analysis/champions/championship-milestone-percentiles.csv), [1982 Swiss Grand Prix](https://www.formula1.com/en/results/1982/races/450/switzerland/race-result), [1982 standings](https://www.formula1.com/en/results/1982/drivers).

![Calendar-adjusted percentiles for time to first Grand Prix win and first title, labeled by surname with the five champions on the 2026 grid in red](analysis/champions/championship-milestone-percentiles.png)

The red labels mark the champions on the November 27, 2026 grid. Reading left to right, the Hill labels are Graham, Phil, and Damon. The Rosberg labels are Nico and Keke. [Official Formula 1 driver lineup](https://www.formula1.com/en/drivers).

### Milestone method

- Each driver start contributes one divided by that season's Grand Prix count. The 2026 weight uses all 23 rounds on the official calendar, including Qatar and Abu Dhabi. The Indianapolis 500 is excluded from both starts and calendar counts. Missed races contribute zero. Classified results and retirements count as starts, as do disqualifications with a recorded lap count or numeric grid position. For a driver with multiple entries at one event, use their best classified finish and count one start. [Official 2026 calendar](https://www.formula1.com/en/racing/2026).
- Accumulate these weights through the first race win and through the weekend identified by F1DB as the driver's first championship clinch. For each milestone, the percentile is the share of the other 35 champions who took longer, with ties counted at half weight. Higher values mean the milestone was reached sooner. The inaugural 1950 season marks the earliest start observable in this archive. [Antonelli's title clinch](https://www.formula1.com/en/latest/article/what-the-teams-said-race-day-in-mexico-city-2026.5jvq4rkRMEYHkdIE7wxK).
- The early-career comparison takes all starts with cumulative exposure at or below one season-equivalent. The debut cutoff leaves at least ten calendar years to observe a title. A qualifying pair requires exactly two drivers with numeric qualifying ranks for the same constructor at the Grand Prix. The comparison uses official qualifying ranks.

## How much time would flip a title?

Adding **183.216 seconds across 42 Grand Prix results** is enough to flip all seven of Lewis Hamilton's titles in this replay. **Leaving 2020 untouched, 96.013 seconds across 32 race results flips the other six titles and leaves Hamilton with one.**

| Hamilton title season | Minimum added time | Grand Prix results changed | Replay champion |
| --- | ---: | ---: | --- |
| 2008 | 0.493 s | 1 of 18 | Felipe Massa |
| 2014 | 11.791 s | 5 of 19 | Nico Rosberg |
| 2015 | 7.517 s | 4 of 19 | Nico Rosberg |
| 2017 | 13.202 s | 6 of 20 | Sebastian Vettel |
| 2018 | 38.588 s | 7 of 21 | Sebastian Vettel |
| 2019 | 24.422 s | 9 of 21 | Valtteri Bottas |
| 2020 | 87.203 s | 10 of 17 | Valtteri Bottas |

In 2008, the cheapest intervention is **0.493 seconds at Turkey**. Hamilton drops from second to third and Massa wins the championship 97–96. Adding 5.462 seconds in Brazil also flips the title, with Massa winning on race wins at 97–97. [Turkey result](https://www.formula1.com/en/results/2008/races/829/turkey/race-result), [Brazil result](https://www.formula1.com/en/results/2008/races/842/brazil/race-result), [2008 standings](https://www.formula1.com/en/results/2008/drivers).

Across 1991–2025, **11 of 35 titles** could flip with one edited race and **five** could flip with less than one second in total. Verstappen's 2021 title flips to Hamilton with **1.334 seconds at Austin**. His 2023 title takes **308.397 seconds across 16 of 22 races** to flip to Sergio Pérez. It is the largest minimum in the sample even after dividing by calendar length. In 2025, adding **0.699 seconds at Hungary** gives the race win to Oscar Piastri and the title to Verstappen. [2021 Austin result](https://www.formula1.com/en/results/2021/races/1102/usa/race-result), [2023 standings](https://www.formula1.com/en/results/2023/drivers), [2025 Hungary result](https://www.formula1.com/en/results/2025/races/1266/hungary/race-result), [2025 standings](https://www.formula1.com/en/results/2025/drivers).

| Driver | Titles in sample | Minimum added time across those seasons | Added seconds per Grand Prix held in title seasons |
| --- | ---: | ---: | ---: |
| Lewis Hamilton | 7 | 183.216 s | 1.357 |
| Michael Schumacher | 7 | 285.969 s | 2.423 |
| Sebastian Vettel | 4 | 208.048 s | 2.702 |
| Max Verstappen | 4 | 387.976 s | 4.311 |

### Timing replay method

The replay adds whole milliseconds only to the actual champion's classified lead-lap Grand Prix finishes. It fixes opponents' clocks, lap counts, sprint results, disqualifications, and fastest-lap identities. A move costs one millisecond more than the published gap to the last lead-lap finisher passed. Promoted drivers move up one place. The replay applies the scoring rules for each race, including shortened and double-points races, and reevaluates top-ten eligibility for a fastest-lap point where applicable.

For each eligible challenger, the optimizer searches the combinations of finishing-position changes and minimizes total added time. Equal points are resolved by race-result countback, comparing wins, then second places, and so on. A full countback tie does not guarantee a change of champion. The unedited replay reproduces the recorded points and top two in every season. This measures how sensitive the published results are to clock changes under fixed race conditions. [FIA sporting regulations, section 7](https://api.fia.com/system/files/documents/fia_2025_formula_1_sporting_regulations_-_issue_5_-_2025-04-30.pdf), [season minima](analysis/champions/timing/championship_timing_seasons.csv), [individual race changes](analysis/champions/timing/championship_timing_edits.csv).

## Who was most dominant on the clock?

| Comparison | Leader | Result |
| --- | --- | --- |
| Field, 1950–2025 | Jim Clark, 1963 | 7 wins in 10 races. Median timed winning margin **35.09 seconds per race hour**. Average across all 10 races **27.75**. |
| Field, 2006–2025 | Max Verstappen, 2023 | 19 wins in 22 races. Median winning margin **6.11 seconds per race hour**. Average across all 22 races **6.67**. |
| Teammate race season | Max Verstappen, 2025 | Ahead in all 16 comparable finishes, by a median **35.68 seconds per race hour**. He was second in the championship. |
| Field career | Jim Clark | **6.723 seconds per race hour** averaged over his starts. Clark leads at a 45-start minimum with either start weighting or equal weighting of full seasons. Including 31-start Alberto Ascari produces a virtual tie per start. Ascari leads with equal season weights. |
| Teammate race career | Max Verstappen | Median **11.01 seconds per race hour** ahead of teammates across 139 comparable finishes. He finished ahead in 118. |
| Teammate Q1 career, 2006–2025 | Max Verstappen | Median lap **0.396% faster** across 226 paired sessions. |

Clark and Verstappen retain their field season leads after each driver's biggest winning margin is removed. Verstappen's 2025 teammate results include 15 comparisons with Yuki Tsunoda and one with Liam Lawson. [1963 results](https://www.formula1.com/en/results/1963/races), [1963 Belgium race](https://www.formula1.com/en/results/1963/races/206/belgium/race-result), [2023 season review](https://www.formula1.com/en/latest/article/end-of-year-report-dominance-from-start-to-finish-as-red-bull-and-verstappen.1UJg61FM0B4pjdmp4ly30a), [2025 teammate review](https://www.formula1.com/en/latest/article/end-of-year-report-red-bulls-best-and-worst-moments-from-2025-and-driver.1XDbCCnn3UtyWfm3Dez6D5), [2025 standings](https://www.formula1.com/en/results/2025/drivers).

### Dominance method

- **Race time.** Divide the official finish gap by the winner's elapsed time and multiply by 3,600 to get seconds per race hour. Use drivers who finish on the winner's lap. Exclude the Indianapolis 500, shared-car timings, and races that ran less than 75% of scheduled laps. If the scheduled lap count is missing, use the race's reported lap count. This gives **1,097 usable runner-up time gaps across 1,138 Grands Prix**.
- **Field.** Average the winner-to-runner-up gap across the calendar for season scores and across starts for career scores, counting non-wins and wins without usable margins as zero. Compare seasons with at least four wins and careers with at least 45 starts. The equal-season alternative averages years where the driver started at least 75% of the calendar.
- **Teammates.** Compare two drivers from the same entrant and constructor. For races, use the median signed finish gap across eligible pairs, with at least half the calendar matched for a season ranking and at least 40 pairs for a career ranking. For qualifying, divide the difference in best Q1 lap times by their average and use a minimum of 75 pairs for a career ranking. The race metric reflects strategy, penalties, incidents and reliability alongside pace.

[Season data](analysis/champions/pace/seasons.csv), [career data](analysis/champions/pace/careers.csv), [race and qualifying pairs](analysis/champions/pace/comparisons.csv), [calendar coverage](analysis/champions/pace/calendar.csv).

## Reproduce the analyses

From the repository root, download the pinned archive and pass it to the data builder to verify the checksum. The analysis scripts use Python 3.9 or later. Only the chart requires Matplotlib.

```sh
mkdir -p .cache/source-audit
curl -fL https://github.com/f1db/f1db/releases/download/v2026.21.0/f1db-csv.zip \
  -o .cache/source-audit/f1db.csv.zip
python3 scripts/build_data.py --archive .cache/source-audit/f1db.csv.zip
python3 scripts/championship_milestones.py
python3 scripts/championship_timing.py
python3 scripts/pace_dominance.py
python3 -m pip install -r requirements-chart.txt
python3 scripts/plot_championship_milestones.py
```

The outputs are under [analysis/champions](analysis/champions). Use `python3 scripts/pace_dominance.py --first-year 2006 --output /path/to/output` to reproduce the modern-era field ranking separately.
