"""Refit rankers at every historical cutoff and forecast the next Grand Prix."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from math import log
from pathlib import Path
from statistics import mean
import sys

from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.dataset import TRAIN_RACES, load_dataset, training_window
from modeling.matchups import DEFAULT_RECENT_MEETINGS, HEAD_TO_HEAD_MODEL
from modeling.rankers import DEFAULT_MODELS, MODELS, forecast_field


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


def evaluate_matchups(race, probabilities):
    candidates = {driver: i for i, driver in enumerate(race.drivers)}
    actual = [candidates[driver] for driver in race.outcome if driver in candidates]
    pairs = [float(probabilities[i, j]) for i, j in combinations(actual, 2)]
    return {
        "matchup_log_loss": mean(-log(max(p, 1e-15)) for p in pairs) if pairs else None,
        "matchup_brier": mean((1 - p) ** 2 for p in pairs) if pairs else None,
    }


def run_model(model, path, first_year, limit, use_finish_history=True, measure_matchups=False,
              head_to_head_meetings=None, record_window=False):
    uses_matchups = model == HEAD_TO_HEAD_MODEL
    races = load_dataset(path, use_finish_history=use_finish_history, use_matchups=uses_matchups,
                         head_to_head_meetings=head_to_head_meetings or DEFAULT_RECENT_MEETINGS)
    trial = f"{model} ({head_to_head_meetings} meetings)" if head_to_head_meetings else model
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
        forecast, probabilities = forecast_field(model, window, race)
        event = {
            "model": model, "event_id": race.event_id, "issued_after_event_id": race.after_event_id,
            "first_training_event_id": window[0].event_id, "last_training_event_id": window[-1].event_id,
            "season": race.season, "round": race.round, "grand_prix": race.name,
        }
        if record_window:
            event["head_to_head_meetings"] = head_to_head_meetings
        metrics = evaluate(race, forecast)
        if measure_matchups:
            metrics.update(evaluate_matchups(race, probabilities))
        evaluated.append({**event, **metrics})
        actual = {driver: rank for rank, driver in enumerate(race.outcome, start=1)}
        for driver in forecast:
            predictions.append({**event, **driver, "actual_rank": actual.get(driver["driver_id"])})
        if count % 100 == 0:
            print(f"{trial}: {count}/{len(indices)}", flush=True)
    print(f"{trial}: completed {len(indices)} forecasts", flush=True)
    return evaluated, predictions


def summaries(rows):
    groups = defaultdict(list)
    group_keys = ("model", "head_to_head_meetings") if "head_to_head_meetings" in rows[0] else ("model",)
    for row in rows:
        trial = tuple(row[key] for key in group_keys)
        sections = ["all", str(row["season"]), "2018 onward" if row["season"] >= 2018 else "before 2018"]
        sections.append("season opener" if row["round"] == 1 else "within season")
        for section in sections:
            groups[trial, section].append(row)
    metrics = ("winner_correct", "podium_set_correct", "podium_order_correct", "podium_drivers_correct",
               "whole_order_correct", "place_mae", "pairwise_accuracy")
    if "matchup_log_loss" in rows[0]:
        metrics += ("matchup_log_loss", "matchup_brier")
    for (trial, section), group in groups.items():
        result = {**dict(zip(group_keys, trial)), "sample": section, "races": len(group),
                  "full_field_races": sum(row["full_field"] for row in group)}
        for key in metrics:
            values = [row[key] for row in group if row[key] is not None]
            result[key] = mean(values) if values else None
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-data", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--without-finish-history", action="store_true", help="Reproduce the original feature set")
    parser.add_argument("--model", action="append", choices=MODELS)
    parser.add_argument("--head-to-head-meetings", type=int, action="append", metavar="N",
                        help=f"Recent meetings to use. Repeat to compare windows (default {DEFAULT_RECENT_MEETINGS}).")
    parser.add_argument("--first-year", type=int, default=1990)
    parser.add_argument("--limit", type=int, help="Stop after this many test races for a smoke test")
    parser.add_argument("--jobs", type=int, default=1, help="Parallel model workers")
    args = parser.parse_args()

    record_window = args.head_to_head_meetings is not None
    windows = tuple(dict.fromkeys(args.head_to_head_meetings)) if record_window else (None,)
    models = args.model or ((HEAD_TO_HEAD_MODEL,) if record_window else DEFAULT_MODELS)
    measure_matchups = HEAD_TO_HEAD_MODEL in models
    if record_window and (not measure_matchups or min(windows) < 1):
        parser.error(f"--head-to-head-meetings requires positive values and model {HEAD_TO_HEAD_MODEL}")
    trials = [(model, window) for model in models
              for window in (windows if model == HEAD_TO_HEAD_MODEL else (None,))]
    settings = (args.training_data, args.first_year, args.limit, not args.without_finish_history, measure_matchups)
    evaluated, predictions = [], []
    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=min(args.jobs, len(trials))) as work:
            futures = [work.submit(run_model, model, *settings, window, record_window) for model, window in trials]
            for future in futures:
                metrics, forecasts = future.result()
                evaluated.extend(metrics)
                predictions.extend(forecasts)
    else:
        for model, window in trials:
            metrics, forecasts = run_model(model, *settings, window, record_window)
            evaluated.extend(metrics)
            predictions.extend(forecasts)

    experiment = "walk-forward" if args.without_finish_history else "finish-history"
    if measure_matchups:
        experiment = "head-to-head-windows" if record_window else "head-to-head"
    output_dir = args.output_dir or ROOT / "analysis" / experiment
    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, rows in (("summary.csv", list(summaries(evaluated))),
                           ("by-race.csv", evaluated), ("forecasts.csv", predictions)):
        write_table(output_dir / filename, tuple(rows[0]), rows)


if __name__ == "__main__":
    main()
