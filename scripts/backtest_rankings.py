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
from modeling.circuit_pace import CIRCUIT_PACE_MODELS
from modeling.constructor_history import DEFAULT_CONSTRUCTOR_HISTORY
from modeling.dataset import TRAIN_RACES, load_dataset, training_window
from modeling.matchups import (CONTEXT_HEAD_TO_HEAD_MODELS, DEFAULT_FORECAST_MODEL, FORECAST_RECENT_MEETINGS,
                               FORECAST_TARGET_MODELS, FORM_HEAD_TO_HEAD_MODELS,
                               HEAD_TO_HEAD_MODELS, SEQUENCE_HEAD_TO_HEAD_MODELS,
                               WINNER_MODELS, WINNER_PROFILE_MODELS, XGBOOST_AUC_MODELS, XGBOOST_CONSTRUCTOR_MODELS,
                               XGBOOST_DYNAMICS_MODELS,
                               XGBOOST_FEATURE_MODELS, XGBOOST_HEAD_TO_HEAD_MODEL, XGBOOST_RELIABILITY_MODEL,
                               default_recent_meetings)
from modeling.rankers import MODELS, forecast_field
from modeling.rank_history import DEFAULT_CIRCUIT_FINISH_HISTORY, DEFAULT_RANK_HISTORY

MATCHUP_METRICS = ("matchup_log_loss", "matchup_brier", "matchup_accuracy", "matchup_roc_auc")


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
    from scipy.stats import rankdata

    candidates = {driver: i for i, driver in enumerate(race.drivers)}
    actual = [candidates[driver] for driver in race.outcome if driver in candidates]
    observed_pairs = list(combinations(actual, 2))
    pairs = [float(probabilities[i, j]) for i, j in observed_pairs]
    if not pairs:
        return dict.fromkeys(MATCHUP_METRICS)

    # The winner-first orientation is positive and its reverse is negative.
    count = len(pairs)
    ranks = rankdata(pairs + [float(probabilities[j, i]) for i, j in observed_pairs])
    auc = (ranks[:count].sum() - count * (count + 1) / 2) / (count * count)
    return {
        "matchup_log_loss": mean(-log(max(p, 1e-15)) for p in pairs),
        "matchup_brier": mean((1 - p) ** 2 for p in pairs),
        "matchup_accuracy": mean(0.5 if p == 0.5 else float(p > 0.5) for p in pairs),
        "matchup_roc_auc": float(auc),
    }


def run_model(model, path, first_year, limit, use_finish_history=True, measure_matchups=False,
              head_to_head_meetings=None, record_window=False, constructor_history=None, last_year=None,
              exclude_season_openers=False, rank_history=DEFAULT_RANK_HISTORY,
              circuit_finish_history=DEFAULT_CIRCUIT_FINISH_HISTORY, use_expected_grid=False, use_traffic_pace=False,
              use_win_momentum=False):
    uses_matchups = model in HEAD_TO_HEAD_MODELS
    use_circuit_pace = model in CIRCUIT_PACE_MODELS
    use_expected_grid = use_circuit_pace and use_expected_grid
    use_traffic_pace = use_circuit_pace and use_traffic_pace
    use_win_momentum = use_circuit_pace and use_win_momentum
    team_window = constructor_history if model in XGBOOST_CONSTRUCTOR_MODELS else None
    matchup_window = head_to_head_meetings or default_recent_meetings(model)
    races = load_dataset(path, use_finish_history=use_finish_history, use_matchups=uses_matchups,
                         head_to_head_meetings=matchup_window,
                         use_race_context=model in CONTEXT_HEAD_TO_HEAD_MODELS,
                         use_race_form=model in FORM_HEAD_TO_HEAD_MODELS, constructor_history=team_window,
                         use_dynamics=model in XGBOOST_DYNAMICS_MODELS or model in WINNER_MODELS,
                         use_classification=model == XGBOOST_RELIABILITY_MODEL,
                         use_winner_profile=model in WINNER_PROFILE_MODELS,
                         use_circuit_pace=use_circuit_pace, rank_history=rank_history if use_circuit_pace else 0,
                         circuit_finish_history=circuit_finish_history if use_circuit_pace else 0,
                         use_expected_grid=use_expected_grid, use_traffic_pace=use_traffic_pace,
                         use_win_momentum=use_win_momentum)
    trial = f"{model} ({matchup_window} meetings)" if uses_matchups else model
    indices = [i for i, race in enumerate(races)
               if i >= TRAIN_RACES and race.season >= first_year and race.outcome
               and (not exclude_season_openers or race.round != 1)
               and (last_year is None or race.season <= last_year)]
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
            event["head_to_head_meetings"] = matchup_window if uses_matchups else None
        if constructor_history is not None:
            event["constructor_history"] = team_window
        if use_circuit_pace:
            event.update(rank_history=rank_history, circuit_finish_history=circuit_finish_history)
            event.update(expected_grid=int(use_expected_grid), traffic_pace=int(use_traffic_pace))
            event["win_momentum"] = int(use_win_momentum)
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
    group_keys = tuple(key for key in ("model", "head_to_head_meetings", "constructor_history") if key in rows[0])
    group_keys += tuple(key for key in ("rank_history", "circuit_finish_history", "expected_grid", "traffic_pace",
                                        "win_momentum")
                        if any(key in row for row in rows))
    for row in rows:
        trial = tuple(row.get(key) for key in group_keys)
        sections = ["all", str(row["season"]), "2018 onward" if row["season"] >= 2018 else "before 2018"]
        sections.append("season opener" if row["round"] == 1 else "within season")
        for section in sections:
            groups[trial, section].append(row)
    metrics = ("winner_correct", "podium_set_correct", "podium_order_correct", "podium_drivers_correct",
               "whole_order_correct", "place_mae", "pairwise_accuracy")
    metrics += tuple(key for key in MATCHUP_METRICS if key in rows[0])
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
    parser.add_argument("--model", action="append", choices=MODELS,
                        help=f"Model to evaluate. Repeat for comparisons (default {DEFAULT_FORECAST_MODEL}).")
    parser.add_argument("--head-to-head-meetings", type=int, action="append", metavar="N",
                        help=f"Recent meetings to use. Repeat to compare windows ({FORECAST_RECENT_MEETINGS} for the default model).")
    parser.add_argument("--constructor-history", type=int, metavar="K",
                        help=f"Recent races and meetings for constructor features (default {DEFAULT_CONSTRUCTOR_HISTORY})")
    parser.add_argument("--rank-history", type=int, metavar="N",
                        help=f"Recent driver and constructor ranks for circuit pace (default {DEFAULT_RANK_HISTORY})")
    parser.add_argument("--circuit-finish-history", type=int, metavar="K",
                        help=f"Driver finishes at the target circuit (default {DEFAULT_CIRCUIT_FINISH_HISTORY})")
    parser.add_argument("--expected-grid", action="store_true", help="Add the expected qualifying order features")
    parser.add_argument("--traffic-pace", action="store_true", help="Add historical pace in traffic")
    parser.add_argument("--win-momentum", action="store_true", help="Add smoothed driver and constructor win form")
    parser.add_argument("--first-year", type=int, default=1990)
    parser.add_argument("--last-year", type=int, help="Final test season")
    parser.add_argument("--exclude-season-openers", action="store_true", help="Score rounds two and later")
    parser.add_argument("--limit", type=int, help="Stop after this many test races for a smoke test")
    parser.add_argument("--jobs", type=int, default=1, help="Parallel model workers")
    args = parser.parse_args()
    if args.last_year is not None and args.last_year < args.first_year:
        parser.error("--last-year must be at least --first-year")

    explicit_window = args.head_to_head_meetings is not None
    windows = tuple(dict.fromkeys(args.head_to_head_meetings)) if explicit_window else (None,)
    models = args.model or (DEFAULT_FORECAST_MODEL,)
    record_window = explicit_window or DEFAULT_FORECAST_MODEL in models
    uses_head_to_head = any(model in HEAD_TO_HEAD_MODELS for model in models)
    target_experiment = any(model in FORECAST_TARGET_MODELS for model in models)
    circuit_experiment = any(model in CIRCUIT_PACE_MODELS for model in models)
    for window in (args.rank_history, args.circuit_finish_history):
        if window is not None and (window < 0 or not circuit_experiment):
            parser.error("Rank history options require a circuit pace model and nonnegative windows")
    if (args.expected_grid or args.traffic_pace or args.win_momentum) and not circuit_experiment:
        parser.error("--expected-grid, --traffic-pace and --win-momentum require a circuit pace model")
    rank_history = DEFAULT_RANK_HISTORY if args.rank_history is None else args.rank_history
    circuit_history = DEFAULT_CIRCUIT_FINISH_HISTORY if args.circuit_finish_history is None else args.circuit_finish_history
    measure_matchups = uses_head_to_head or target_experiment or circuit_experiment
    uses_constructor = any(model in XGBOOST_CONSTRUCTOR_MODELS for model in models)
    if args.constructor_history is not None and (not uses_constructor or args.constructor_history < 1):
        parser.error("--constructor-history requires a positive value and a constructor-history model")
    team_window = (args.constructor_history or DEFAULT_CONSTRUCTOR_HISTORY) if uses_constructor else None
    if explicit_window and (not uses_head_to_head or min(windows) < 1):
        parser.error("--head-to-head-meetings requires positive values and a head-to-head model")
    trials = [(model, window) for model in models
              for window in (windows if model in HEAD_TO_HEAD_MODELS else (None,))]
    settings = (args.training_data, args.first_year, args.limit, not args.without_finish_history, measure_matchups)
    feature_options = dict(exclude_season_openers=args.exclude_season_openers, rank_history=rank_history,
                           circuit_finish_history=circuit_history, use_expected_grid=args.expected_grid,
                           use_traffic_pace=args.traffic_pace, use_win_momentum=args.win_momentum)
    evaluated, predictions = [], []
    if args.jobs > 1:
        with ProcessPoolExecutor(max_workers=min(args.jobs, len(trials))) as work:
            futures = [work.submit(run_model, model, *settings, window, record_window, team_window, args.last_year,
                                   **feature_options)
                       for model, window in trials]
            for future in futures:
                metrics, forecasts = future.result()
                evaluated.extend(metrics)
                predictions.extend(forecasts)
    else:
        for model, window in trials:
            metrics, forecasts = run_model(model, *settings, window, record_window, team_window, args.last_year,
                                           **feature_options)
            evaluated.extend(metrics)
            predictions.extend(forecasts)

    experiment = "walk-forward" if args.without_finish_history else "finish-history"
    if measure_matchups:
        experiment = "head-to-head-windows" if explicit_window else "head-to-head"
    if XGBOOST_HEAD_TO_HEAD_MODEL in models:
        experiment = "xgboost-head-to-head"
    if any(model in XGBOOST_FEATURE_MODELS for model in models):
        experiment = "xgboost-feature-expansion"
    if any(model in SEQUENCE_HEAD_TO_HEAD_MODELS for model in models):
        experiment = "sequence-head-to-head"
    if uses_constructor:
        experiment = "xgboost-constructor-history"
    if any(model in XGBOOST_AUC_MODELS for model in models):
        experiment = "xgboost-auc-search"
    if target_experiment:
        experiment = "forecast-targets"
    if circuit_experiment:
        experiment = "circuit-pace"
    if tuple(models) == (DEFAULT_FORECAST_MODEL,):
        experiment = "selected-xgboost"
    output_dir = args.output_dir or ROOT / "analysis" / experiment
    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, rows in (("summary.csv", list(summaries(evaluated))),
                           ("by-race.csv", evaluated), ("forecasts.csv", predictions)):
        fields = dict.fromkeys(field for row in rows for field in row)
        write_table(output_dir / filename, tuple(fields), rows)


if __name__ == "__main__":
    main()
