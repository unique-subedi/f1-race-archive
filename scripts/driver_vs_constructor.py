"""Score driver-only and constructor-season ridge models on held-out races."""

import argparse
import csv
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from statistics import mean
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
FOLD_COUNT = 5
RIDGE_PENALTY = 2.0
SCORES_FILENAME = "driver-vs-constructor-by-season.csv"


class Entry(NamedTuple):
    driver: str
    constructor: str
    outcome: float


class Race(NamedTuple):
    season: int
    fold: int
    entries: list[Entry]


class SeasonScore(NamedTuple):
    season: int
    grand_prix_count: int
    classified_entries: int
    driver_r2_pct: float
    constructor_season_r2_pct: float


def classified_races(rows):
    by_race = defaultdict(list)
    for row in rows:
        if row["race_rank"].isdecimal():
            by_race[row["event_id"]].append(row)

    races = []
    for rows in by_race.values():
        size = len(rows)
        if size < 2:
            continue
        ordered = sorted(rows, key=lambda row: int(row["race_rank"]))
        entries = []
        for _, group in groupby(ordered, key=lambda row: int(row["race_rank"])):
            tied = list(group)
            midrank = len(entries) + (len(tied) - 1) / 2
            outcome = midrank / (size - 1) - 0.5
            entries.extend(Entry(row["driver_id"], row["team_id"], outcome) for row in tied)
        season = int(rows[0]["season"])
        fold = (int(rows[0]["round"]) - 1) % FOLD_COUNT
        races.append(Race(season, fold, entries))
    return races


def driver_key(race, entry):
    return entry.driver


def constructor_season_key(race, entry):
    return entry.constructor, race.season


def fit_effects(races, key):
    """Fit a ridge model after eliminating the unpenalized race intercepts."""
    indexes = {}
    outcome_sums = Counter()
    diagonal = Counter()
    race_designs = []
    for race in races:
        levels = []
        for entry in race.entries:
            category = key(race, entry)
            index = indexes.setdefault(category, len(indexes))
            levels.append(index)
            outcome_sums[index] += entry.outcome
        counts = list(Counter(levels).items())
        size = len(levels)
        for index, count in counts:
            diagonal[index] += count * (1 - count / size)
        race_designs.append((size, counts))

    def multiply(vector):
        # Apply X' M X + λI without allocating a dense matrix. M centers by race.
        result = [RIDGE_PENALTY * value for value in vector]
        for size, counts in race_designs:
            center = sum(vector[index] * count for index, count in counts) / size
            for index, count in counts:
                result[index] += count * (vector[index] - center)
        return result

    size = len(indexes)
    rhs = [outcome_sums[index] for index in range(size)]
    scale = [diagonal[index] + RIDGE_PENALTY for index in range(size)]
    effects = solve_ridge(multiply, rhs, scale)
    return {name: effects[index] for name, index in indexes.items()}


def solve_ridge(multiply, rhs, diagonal):
    """Solve the ridge normal equations with diagonal-preconditioned CG."""
    def dot(left, right):
        return sum(a * b for a, b in zip(left, right))

    coefficients = [0.0] * len(rhs)
    residual = rhs[:]
    preconditioned = [value / scale for value, scale in zip(residual, diagonal)]
    direction = preconditioned[:]
    gradient_product = dot(residual, preconditioned)
    target = dot(rhs, rhs) * 1e-18 + 1e-24
    for _ in range(350):
        if dot(residual, residual) <= target:
            return coefficients
        change = multiply(direction)
        step = gradient_product / dot(direction, change)
        coefficients = [value + step * delta for value, delta in zip(coefficients, direction)]
        residual = [value - step * delta for value, delta in zip(residual, change)]
        preconditioned = [value / scale for value, scale in zip(residual, diagonal)]
        updated_product = dot(residual, preconditioned)
        carry = updated_product / gradient_product
        direction = [value + carry * previous for value, previous in zip(preconditioned, direction)]
        gradient_product = updated_product
    raise RuntimeError("Ridge normal equations did not converge")


def season_scores(rows):
    races = classified_races(rows)
    counts = Counter(race.season for race in races)
    entries = Counter()
    baseline = Counter()
    for race in races:
        entries[race.season] += len(race.entries)
        baseline[race.season] += sum(entry.outcome**2 for entry in race.entries)

    driver_errors = Counter()
    constructor_errors = Counter()
    for fold in range(FOLD_COUNT):
        train = [race for race in races if race.fold != fold]
        test = [race for race in races if race.fold == fold]
        for key, errors in ((driver_key, driver_errors), (constructor_season_key, constructor_errors)):
            effects = fit_effects(train, key)
            for race in test:
                predictions = [effects.get(key(race, entry), 0.0) for entry in race.entries]
                center = mean(predictions)
                errors[race.season] += sum(
                    (entry.outcome - (prediction - center)) ** 2
                    for entry, prediction in zip(race.entries, predictions)
                )

    return [
        SeasonScore(season, counts[season], entries[season],
                    100 * (1 - driver_errors[season] / baseline[season]),
                    100 * (1 - constructor_errors[season] / baseline[season]))
        for season in sorted(counts)
    ]


def findings_lines(scores, last_complete_season, latest_race):
    partial = (f" The chart includes the partial {scores[-1].season} season."
               if scores[-1].season > last_complete_season else "")
    lines = [
        "## Driver vs. constructor by season",
        "",
        f"The full-history analysis uses **{sum(row.classified_entries for row in scores):,} "
        f"classified entries across {sum(row.grand_prix_count for row in scores):,} Grands Prix**, "
        f"from {scores[0].season} through the {latest_race['season']} {latest_race['grand_prix']}."
        f"{partial}",
        "",
        "![Two lines compare driver-only and constructor-season-only predictions of classified "
        "finishes by year](analysis/driver-vs-constructor-by-season.png)",
        "",
        "| Seasons | Driver-only mean annual R² | Constructor-season-only mean annual R² | Constructor led |",
        "| --- | ---: | ---: | ---: |",
    ]
    for first, last in ((1950, 1959), (1960, 1969), (1970, 1979), (1980, 1989),
                        (1990, 1999), (2000, last_complete_season)):
        period = [row for row in scores if first <= row.season <= last]
        if not period:
            continue
        driver = mean(row.driver_r2_pct for row in period)
        constructor = mean(row.constructor_season_r2_pct for row in period)
        led = sum(row.constructor_season_r2_pct > row.driver_r2_pct for row in period)
        lines.append(f"| {first}–{last} | {driver:.1f}% | {constructor:.1f}% | {led} of {len(period)} |")

    since_1990 = [row for row in scores if 1990 <= row.season <= last_complete_season]
    led_since_1990 = sum(row.constructor_season_r2_pct > row.driver_r2_pct for row in since_1990)
    if led_since_1990 == len(since_1990):
        recent = f"The constructor-season model led every complete season from 1990 through {last_complete_season}."
    else:
        recent = f"The constructor-season model led in {led_since_1990} of {len(since_1990)} complete seasons from 1990 onward."
    lines.extend([
        "",
        "Driver identity led throughout the 1960s. The models were closer in the 1970s and 1980s. "
        f"{recent} "
        "Each period in the table gives every season equal weight. "
        "[Annual scores and sample sizes](analysis/driver-vs-constructor-by-season.csv).",
        "",
        "### Method",
        "",
        "1. **Choose the race entries.** Read `data/grand_prix_results.csv` and retain entries with a "
        "numeric `race_rank`. Use all constructors and championship Grands Prix, including the "
        "Indianapolis 500 rounds. Keep separately listed shared-drive entries. Each event needs "
        "at least two classified entries. The outcome uses finishing positions, so it also includes "
        "classified entries with no recorded elapsed time.",
        "2. **Put finishing positions on a common scale.** Sort each event by race rank and assign "
        "zero-based positions. Entries tied on race rank share the mean of the positions they occupy. "
        "For an event with `n` classified entries, the outcome is `position / (n - 1) - 0.5`. "
        "Lower values indicate better finishes.",
        "3. **Fit two separate ridge regressions.** Both use a Grand Prix intercept. One adds an "
        "effect for each `driver_id`, held constant across the archive. The other adds an effect for "
        "each `(team_id, season)` pair. Minimize the sum of squared residuals plus twice the sum of "
        "squared driver or constructor-season coefficients. Race intercepts are unpenalized. "
        "Centering within races removes those intercepts from the solve.",
        "4. **Hold out whole weekends.** Assign each event to one of five folds using "
        "`(round - 1) % 5`. Fold zero holds out rounds 1, 6, 11, and so on in every season. "
        "Train each model on four folds pooled across the archive and predict the fifth. Use zero "
        "for a driver or constructor-season absent from training, then subtract the mean prediction "
        "within the held-out race. Each race is predicted once. Training can include races before "
        "and after a held-out weekend.",
        "5. **Score each season.** Sum the squared prediction errors over its held-out results. "
        "Compute `R² = 1 - squared prediction error / squared baseline error`. The baseline predicts "
        "zero, the mean relative finishing position, for every entry. A negative score means the "
        "model has more squared error than the baseline.",
        "",
        "The scores describe predictive performance within the archive. Driver assignments, car "
        "specifications, reliability, and the number of observations per constructor-season can "
        "all affect them.",
        "",
        "### Reproduce the chart and scores",
        "",
        "The model and report use the Python standard library. The chart renderer uses Matplotlib "
        "and the included Barlow fonts.",
        "",
        "```sh",
        "python3 scripts/driver_vs_constructor.py",
        "python3 scripts/analyze.py",
        "python3 -m pip install -r requirements-chart.txt",
        "python3 scripts/plot_driver_vs_constructor.py",
        "```",
    ])
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data" / "grand_prix_results.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "analysis" / SCORES_FILENAME)
    args = parser.parse_args()
    with args.input.open(encoding="utf-8", newline="") as source:
        scores = season_scores(csv.DictReader(source))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.writer(destination, lineterminator="\n")
        writer.writerow(SeasonScore._fields)
        for row in scores:
            writer.writerow((*row[:3], f"{row.driver_r2_pct:.3f}", f"{row.constructor_season_r2_pct:.3f}"))


if __name__ == "__main__":
    main()
