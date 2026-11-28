"""Compare learned short-term pace and win-form features."""

import argparse
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product
from pathlib import Path
import sys

import numpy as np
from scipy.special import softmax

from backtest_race_predictions import load_race_lap_pace, load_races
from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.adaptive_pace import MOMENTUM_BUNDLES, PACE_BUNDLES, adaptive_pace_inputs
from modeling.circuit_pace import CIRCUIT_PACE_LINEAR_MODELS, CIRCUIT_PACE_WINNER
from modeling.dataset import TRAIN_RACES, load_dataset, load_driver_features, training_window
from modeling.rankers import fit_scores
from modeling.winner_rankers import fit_tree_winner
from modeling.winner_profile import WIN_MOMENTUM_FIELDS, WIN_MOMENTUM_FILE

TREE_WINNER = "xgboost-winner"
BUNDLES = {**PACE_BUNDLES, **MOMENTUM_BUNDLES}
TEAM_THEN_DRIVER = "circuit-pace-team-then-last-winner"
TWO_OF_THREE = "pace-two-of-three"
TWO_OF_THREE_SAME_TEAM = "pace-two-of-three-same-team"
FORECAST_FIELDS = ("model", "event_id", "issued_after_event_id", "season", "round", "driver_id",
                   "forecast_rank", "win_probability", "winner_correct")


def forecast_rows(name, race, order, probabilities=None):
    for rank, driver in enumerate(order, 1):
        yield {
            "model": name, "event_id": race.event_id, "issued_after_event_id": race.after_event_id,
            "season": race.season, "round": race.round, "driver_id": race.drivers[driver], "forecast_rank": rank,
            "win_probability": probabilities[driver] if probabilities is not None else None,
            "winner_correct": int(rank == 1 and race.drivers[driver] == race.outcome[0]),
        }


def promote_driver(race, order, driver, same_team):
    if driver not in race.drivers:
        return order
    candidate = race.drivers.index(driver)
    if same_team and race.teams[candidate] != race.teams[order[0]]:
        return order
    return [candidate, *(index for index in order if index != candidate)]


def recent_winners(completed):
    by_cutoff = {}
    window = deque(maxlen=3)
    season = None
    for race in completed:
        if race.year != season:
            season = race.year
            window.clear()
        window.append(race.starters[0]["driver_id"])
        by_cutoff[race.event_id] = tuple(window)
    return by_cutoff


def run_trial(model, bundle, all_races, features, winners_by_cutoff, first_year, last_year):
    columns = BUNDLES[bundle]
    races = [
        replace(race, history=np.column_stack((race.inputs[:, :-1], values[:, columns],
                                              race.inputs[:, -1]))[:, None, :])
        for race, values in zip(all_races, features)
    ] if columns else all_races
    rows = []
    for index, race in enumerate(races):
        if index < TRAIN_RACES or not first_year <= race.season <= last_year or race.round == 1 or not race.outcome:
            continue
        history = training_window(races, index)
        scores = fit_tree_winner(history, race) if model == TREE_WINNER else fit_scores(model, history, race)
        order = np.argsort(-scores, kind="stable")
        probabilities = softmax(scores) if model in (CIRCUIT_PACE_WINNER, TREE_WINNER) else None
        rows.extend(forecast_rows(f"{model}:{bundle}", race, order, probabilities))
        if winners_by_cutoff is not None and (model, bundle) == (CIRCUIT_PACE_WINNER, "baseline"):
            winners = winners_by_cutoff[race.after_event_id]
            repeated = next((driver for driver, count in Counter(winners).items() if count >= 2), None)
            for name, driver, same_team in (
                (TEAM_THEN_DRIVER, winners[-1], True),
                (TWO_OF_THREE, repeated, False),
                (TWO_OF_THREE_SAME_TEAM, repeated, True),
            ):
                rows.extend(forecast_rows(name, race, promote_driver(race, order, driver, same_team)))
    print(f"{model} with {bundle} complete", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--training-data", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--first-year", type=int, default=2000)
    parser.add_argument("--last-year", type=int, default=2026)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--bundle", action="append", choices=BUNDLES,
                        help="Evaluate a feature bundle. Repeat to compare several.")
    parser.add_argument("--include-rule-baselines", action="store_true",
                        help="Include the earlier deterministic rules as historical comparators.")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.first_year > args.last_year or args.jobs < 1:
        parser.error("Use an ordered year range and at least one worker.")
    bundles = tuple(dict.fromkeys(args.bundle or BUNDLES))
    if args.include_rule_baselines and "baseline" not in bundles:
        parser.error("--include-rule-baselines requires the baseline bundle.")

    races = load_dataset(args.training_data, use_circuit_pace=True)
    completed = load_races(args.data_dir, 1982)
    lap_pace = load_race_lap_pace(args.data_dir, completed)
    signals = list(adaptive_pace_inputs(races, completed, lap_pace))
    if any(bundle in MOMENTUM_BUNDLES for bundle in bundles):
        momentum = load_driver_features(args.training_data, WIN_MOMENTUM_FILE, WIN_MOMENTUM_FIELDS)
        signals = [
            np.column_stack((pace, np.asarray([momentum[race.event_id, d] for d in race.drivers], dtype=np.float32)))
            for race, pace in zip(races, signals)
        ]
    winners = recent_winners(completed) if args.include_rule_baselines else None
    configurations = list(product((*CIRCUIT_PACE_LINEAR_MODELS, TREE_WINNER), bundles))
    settings = races, signals, winners, args.first_year, args.last_year
    if args.jobs == 1:
        rows = [row for model, bundle in configurations for row in run_trial(model, bundle, *settings)]
    else:
        with ProcessPoolExecutor(max_workers=min(args.jobs, len(configurations))) as workers:
            requests = [workers.submit(run_trial, model, bundle, *settings) for model, bundle in configurations]
            rows = [row for request in requests for row in request.result()]
    if not rows:
        parser.error("No races in the selected year range have enough training history.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / "forecasts.csv"
    write_table(output, FORECAST_FIELDS, rows)
    print(f"Wrote {len(rows):,} driver-level forecasts to {output}.")


if __name__ == "__main__":
    main()
