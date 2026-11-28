"""Score how quickly race forecasts respond after a driver's first win of a season."""

import argparse
import csv
from collections import defaultdict, deque
from pathlib import Path
from statistics import mean

from build_data import ROOT, write_table


def read_winners(path, first_year, last_year):
    seasons = defaultdict(dict)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            year = int(row["season"])
            if first_year <= year <= last_year and row["race_rank"] == "1":
                # The archive preserves some shared wins as multiple rows.
                # Exclude those from single-winner episodes.
                seasons[year].setdefault(int(row["round"]), []).append(row)
    return seasons


def first_win_episodes(seasons, first_year, horizon, minimum_repeats, available):
    previous_rounds = deque(maxlen=horizon)
    for season, rounds in sorted(seasons.items()):
        seen = set()
        for round_number, result in sorted(rounds.items()):
            prior_wins = None
            if len(result) == 1 and len(previous_rounds) == horizon:
                prior_wins = sum(result[0]["driver_id"] in drivers for drivers in previous_rounds)
            previous_rounds.append({row["driver_id"] for row in result})
            if season < first_year:
                continue
            if len(result) != 1:
                seen.update(row["driver_id"] for row in result)
                continue
            win = result[0]
            driver = win["driver_id"]
            if driver in seen:
                continue
            seen.add(driver)
            following = [rounds.get(round_number + i, []) for i in range(1, horizon + 1)]
            if any(len(rows) != 1 or rows[0]["event_id"] not in available for rows in following):
                continue
            races = [rows[0] for rows in following]
            repeats = sum(row["driver_id"] == driver for row in races)
            category = "breakout" if repeats >= minimum_repeats else "isolated" if repeats == 0 else "other"
            yield {
                "season": season,
                "driver_id": driver,
                "driver": win["driver"],
                "first_win": win["grand_prix"],
                "first_win_event_id": win["event_id"],
                "category": category,
                "follow_up_wins": repeats,
                "prior_window_wins": prior_wins,
            }, win, races


def load_forecasts(sources, cutoffs):
    trials = defaultdict(lambda: defaultdict(dict))
    with_probabilities = set()
    for label, path in sources:
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                trial = (label, row["model"])
                cutoff = row.get("issued_after_event_id")
                expected = cutoffs.get(row["event_id"])
                if cutoff and expected and cutoff != expected:
                    raise ValueError(f"{path} uses an unexpected cutoff for event {row['event_id']}.")
                event = trials[trial][row["event_id"]]
                driver = row["driver_id"]
                if driver in event:
                    raise ValueError(f"{path} contains duplicate driver forecasts for {row['model']}; "
                                     "export each configuration to a separate file.")
                probability = row.get("win_probability")
                if probability:
                    with_probabilities.add(trial)
                event[driver] = int(row["forecast_rank"]), float(probability) if probability else None
    return trials, with_probabilities


def score_episode(episode, win, races, forecasts, with_probabilities):
    driver = win["driver_id"]
    rows = []
    baseline = ("baseline", "previous-race-winner")
    for label, model in (*forecasts, baseline):
        trial = (label, model)
        first_favorite = None
        winning_probabilities = []
        correct = 0
        previous = win["driver_id"]
        for offset, race in enumerate(races, start=1):
            if trial == baseline:
                favorite, probability = previous == driver, None
            else:
                rank, probability = forecasts[trial][race["event_id"]].get(driver, (None, None))
                favorite = rank == 1
            if favorite and first_favorite is None:
                first_favorite = offset
            if race["driver_id"] == driver:
                correct += favorite
                if trial in with_probabilities:
                    winning_probabilities.append(probability if probability is not None else 0.0)
            previous = race["driver_id"]
        rows.append({
            **episode, "source": label, "model": model, "first_favorite_offset": first_favorite,
            "picked_follow_up_wins": correct,
            "mean_probability_on_follow_up_wins": mean(winning_probabilities) if winning_probabilities else None,
        })
    return rows


def summarize(episodes):
    groups = defaultdict(list)
    for row in episodes:
        cohorts = ("all", "at most one prior win") if row["prior_window_wins"] is not None and (
            row["prior_window_wins"] <= 1) else ("all",)
        for period in ("all", "before 2025" if row["season"] < 2025 else "2025 onward"):
            for cohort in cohorts:
                groups[row["source"], row["model"], period, cohort, row["category"]].append(row)
    for (source, model, period, cohort, category), rows in sorted(groups.items()):
        probabilities = [(r["mean_probability_on_follow_up_wins"], r["follow_up_wins"]) for r in rows
                         if r["mean_probability_on_follow_up_wins"] is not None]
        yield {
            "source": source, "model": model, "period": period, "cohort": cohort,
            "category": category, "episodes": len(rows),
            "favorite_next_race": sum(r["first_favorite_offset"] == 1 for r in rows),
            "favorite_within_three": sum(0 < (r["first_favorite_offset"] or 0) <= 3 for r in rows),
            "favorite_in_window": sum(r["first_favorite_offset"] is not None for r in rows),
            "follow_up_wins": sum(r["follow_up_wins"] for r in rows),
            "picked_follow_up_wins": sum(r["picked_follow_up_wins"] for r in rows),
            "mean_probability_on_follow_up_wins": (
                sum(probability * count for probability, count in probabilities) / sum(count for _, count in probabilities)
                if probabilities else None
            ),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forecast", action="append", nargs=2, metavar=("LABEL", "CSV"), required=True,
                        help="Compare a forecast export. Repeat to compare multiple configurations.")
    parser.add_argument("--results", type=Path, default=ROOT / "data" / "grand_prix_results.csv")
    parser.add_argument("--first-year", type=int, default=2000)
    parser.add_argument("--last-year", type=int, default=2026)
    parser.add_argument("--following-races", type=int, default=5)
    parser.add_argument("--minimum-repeat-wins", type=int, default=2)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.first_year > args.last_year or not 1 <= args.minimum_repeat_wins <= args.following_races:
        parser.error("Use an ordered year range and a repeat-win threshold within the following-race window.")
    seasons = read_winners(args.results, args.first_year - 1, args.last_year)
    cutoffs = {}
    for rounds in seasons.values():
        results = [result for _, result in sorted(rounds.items())]
        cutoffs.update((current[0]["event_id"], previous[0]["event_id"])
                       for previous, current in zip(results, results[1:]))
    trials, probabilities = load_forecasts([(label, Path(path)) for label, path in args.forecast], cutoffs)
    if not trials:
        parser.error("The forecast exports are empty.")
    available = set.intersection(*(set(events) for events in trials.values()))
    rows = []
    for episode, anchor, following in first_win_episodes(
        seasons, args.first_year, args.following_races, args.minimum_repeat_wins, available
    ):
        rows.extend(score_episode(episode, anchor, following, trials, probabilities))
    if not rows:
        parser.error("No first-win episodes have forecasts for the entire following-race window.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    report = list(summarize(rows))
    write_table(args.output_dir / "episodes.csv", tuple(rows[0]), rows)
    write_table(args.output_dir / "summary.csv", tuple(report[0]), report)
    print(f"Scored {len(rows) // (len(trials) + 1)} episodes across {len(trials)} forecast configurations and the baseline.")


if __name__ == "__main__":
    main()
