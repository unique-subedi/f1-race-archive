"""Refit rankers at every historical cutoff and forecast the next Grand Prix."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from statistics import mean
import sys

from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.dataset import TRAIN_RACES, load_dataset, training_window
from modeling.rankers import MODELS, score_field


def evaluate(race, rows):
    predicted = [row["driver_id"] for row in rows]
    order = race.outcome
    podium_hits = len(set(predicted[:3]) & set(order[:3]))
    result = {
        "winner_correct": int(predicted[0] == order[0]),
        "podium_set_correct": int(podium_hits == 3),
        "podium_order_correct": int(predicted[:3] == order[:3]),
        "podium_drivers_correct": podium_hits,
        "full_field": int(race.full_field),
        "whole_order_correct": None, "place_mae": None, "pairwise_accuracy": None,
    }
    if race.full_field:
        placed = {driver: position for position, driver in enumerate(order, start=1)}
        outcomes = [placed[driver] for driver in predicted]
        result.update(
            whole_order_correct=int(predicted == order),
            place_mae=mean(abs(i - actual) for i, actual in enumerate(outcomes, start=1)),
            pairwise_accuracy=mean(int(a < b) for a, b in combinations(outcomes, 2)),
        )
    return result


def run_model(model, path, first_year, limit):
    races = load_dataset(path)
    indices = [i for i, race in enumerate(races)
               if i >= TRAIN_RACES and race.season >= first_year and race.outcome]
    if limit:
        indices = indices[:limit]
    if not indices:
        raise ValueError("No completed test races satisfy the selected cutoff")

    evaluated, predictions = [], []
    for count, index in enumerate(indices, start=1):
        race = races[index]
        window = training_window(races, index)
        forecast = score_field(model, window, race)
        event = {
            "model": model, "event_id": race.event_id, "issued_after_event_id": race.after_event_id,
            "first_training_event_id": window[0].event_id, "last_training_event_id": window[-1].event_id,
            "season": race.season, "round": race.round, "grand_prix": race.name,
        }
        evaluated.append({**event, **evaluate(race, forecast)})
        actual = {driver: rank for rank, driver in enumerate(race.outcome, start=1)}
        for driver in forecast:
            predictions.append({**event, **driver, "actual_rank": actual.get(driver["driver_id"])})
        if count % 100 == 0:
            print(f"{model}: {count}/{len(indices)}", flush=True)
    print(f"{model}: completed {len(indices)} forecasts", flush=True)
    return evaluated, predictions


def summaries(rows):
    groups = defaultdict(list)
    for row in rows:
        sections = ["all", str(row["season"]), "2018 onward" if row["season"] >= 2018 else "before 2018"]
        sections.append("season opener" if row["round"] == 1 else "within season")
        for section in sections:
            groups[row["model"], section].append(row)
    metrics = ("winner_correct", "podium_set_correct", "podium_order_correct", "podium_drivers_correct",
               "whole_order_correct", "place_mae", "pairwise_accuracy")
    for (model, section), group in groups.items():
        result = {"model": model, "sample": section, "races": len(group),
                  "full_field_races": sum(row["full_field"] for row in group)}
        for key in metrics:
            values = [row[key] for row in group if row[key] is not None]
            result[key] = mean(values) if values else None
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-data", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "analysis" / "walk-forward")
    parser.add_argument("--model", action="append", choices=MODELS)
    parser.add_argument("--first-year", type=int, default=1990)
    parser.add_argument("--limit", type=int, help="Stop after this many test races for a smoke test")
    parser.add_argument("--jobs", type=int, default=1, help="Parallel model workers")
    args = parser.parse_args()

    models = args.model or MODELS
    evaluated, predictions = [], []
    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=min(args.jobs, len(models))) as work:
            futures = [work.submit(run_model, model, args.training_data, args.first_year, args.limit)
                       for model in models]
            for future in futures:
                metrics, forecasts = future.result()
                evaluated.extend(metrics)
                predictions.extend(forecasts)
    else:
        for model in models:
            metrics, forecasts = run_model(model, args.training_data, args.first_year, args.limit)
            evaluated.extend(metrics)
            predictions.extend(forecasts)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for filename, rows in (("summary.csv", list(summaries(evaluated))),
                           ("by-race.csv", evaluated), ("forecasts.csv", predictions)):
        write_table(args.output_dir / filename, tuple(rows[0]), rows)


if __name__ == "__main__":
    main()
