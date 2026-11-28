"""Fit one ranker at a chosen cutoff and export the next race's driver scores."""

import argparse
from itertools import combinations
from pathlib import Path
import sys

from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.circuit_pace import CIRCUIT_PACE_MODELS
from modeling.constructor_history import DEFAULT_CONSTRUCTOR_HISTORY
from modeling.dataset import load_dataset, training_window
from modeling.matchups import (CONTEXT_HEAD_TO_HEAD_MODELS, DEFAULT_FORECAST_MODEL, FORECAST_RECENT_MEETINGS,
                               FORM_HEAD_TO_HEAD_MODELS,
                               HEAD_TO_HEAD_MODELS, HISTORICAL_PROBABILITY, WINNER_MODELS, WINNER_PROFILE_MODELS,
                               XGBOOST_CONSTRUCTOR_MODELS,
                               XGBOOST_DYNAMICS_MODELS, XGBOOST_RELIABILITY_MODEL, default_recent_meetings)
from modeling.rankers import MODELS, forecast_field
from modeling.rank_history import DEFAULT_CIRCUIT_FINISH_HISTORY, DEFAULT_RANK_HISTORY


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS, default=DEFAULT_FORECAST_MODEL,
                        help=f"Model to fit (default {DEFAULT_FORECAST_MODEL}).")
    parser.add_argument("--training-data", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--without-finish-history", action="store_true", help="Use the original feature set")
    parser.add_argument("--event-id", help="Target event ID. Defaults to the last prepared snapshot.")
    parser.add_argument("--output", type=Path, default=Path("race-forecast.csv"))
    parser.add_argument("--matchups-output", type=Path, help="Export pair probabilities from the head-to-head model")
    parser.add_argument("--head-to-head-meetings", type=int, metavar="N",
                        help=f"Recent meetings to use for head-to-head fitting ({FORECAST_RECENT_MEETINGS} for the default model).")
    parser.add_argument("--constructor-history", type=int, metavar="K",
                        help=f"Recent races and meetings for constructor features (default {DEFAULT_CONSTRUCTOR_HISTORY})")
    parser.add_argument("--rank-history", type=int, metavar="N",
                        help=f"Recent driver and constructor ranks for circuit pace (default {DEFAULT_RANK_HISTORY})")
    parser.add_argument("--circuit-finish-history", type=int, metavar="K",
                        help=f"Driver finishes at the target circuit (default {DEFAULT_CIRCUIT_FINISH_HISTORY})")
    parser.add_argument("--expected-grid", action="store_true", help="Add the expected qualifying order features")
    parser.add_argument("--traffic-pace", action="store_true", help="Add historical pace in traffic")
    parser.add_argument("--win-momentum", action="store_true", help="Add smoothed driver and constructor win form")
    args = parser.parse_args()
    use_matchups = args.model in HEAD_TO_HEAD_MODELS
    uses_constructor = args.model in XGBOOST_CONSTRUCTOR_MODELS
    use_circuit_pace = args.model in CIRCUIT_PACE_MODELS
    for window in (args.rank_history, args.circuit_finish_history):
        if window is not None and (window < 0 or not use_circuit_pace):
            parser.error("Rank history options require a circuit pace model and nonnegative windows")
    if (args.expected_grid or args.traffic_pace or args.win_momentum) and not use_circuit_pace:
        parser.error("--expected-grid, --traffic-pace and --win-momentum require a circuit pace model")
    rank_history = DEFAULT_RANK_HISTORY if args.rank_history is None else args.rank_history
    circuit_history = DEFAULT_CIRCUIT_FINISH_HISTORY if args.circuit_finish_history is None else args.circuit_finish_history
    if args.constructor_history is not None and (not uses_constructor or args.constructor_history < 1):
        parser.error("--constructor-history requires a positive value and a constructor-history model")
    team_window = (args.constructor_history or DEFAULT_CONSTRUCTOR_HISTORY) if uses_constructor else None
    if args.matchups_output and not use_matchups:
        parser.error("--matchups-output requires a head-to-head model")
    if args.matchups_output and args.matchups_output.resolve() == args.output.resolve():
        parser.error("The rank and matchup outputs must use different paths")
    if args.head_to_head_meetings is not None and (not use_matchups or args.head_to_head_meetings < 1):
        parser.error("--head-to-head-meetings requires a positive value and a head-to-head model")
    matchup_window = args.head_to_head_meetings or default_recent_meetings(args.model)
    races = load_dataset(args.training_data, use_finish_history=not args.without_finish_history,
                         use_matchups=use_matchups,
                         head_to_head_meetings=matchup_window,
                         use_race_context=args.model in CONTEXT_HEAD_TO_HEAD_MODELS,
                         use_race_form=args.model in FORM_HEAD_TO_HEAD_MODELS, constructor_history=team_window,
                         use_dynamics=args.model in XGBOOST_DYNAMICS_MODELS or args.model in WINNER_MODELS,
                         use_classification=args.model == XGBOOST_RELIABILITY_MODEL,
                         use_winner_profile=args.model in WINNER_PROFILE_MODELS,
                         use_circuit_pace=use_circuit_pace, rank_history=rank_history if use_circuit_pace else 0,
                         circuit_finish_history=circuit_history if use_circuit_pace else 0,
                         use_expected_grid=args.expected_grid, use_traffic_pace=args.traffic_pace,
                         use_win_momentum=args.win_momentum)
    matches = [i for i, race in enumerate(races) if args.event_id is None or race.event_id == args.event_id]
    if not matches:
        parser.error("No prepared snapshot for the selected event")
    i = matches[-1]
    race = races[i]
    history = training_window(races, i)
    event = {
        "model": args.model, "event_id": race.event_id, "issued_after_event_id": race.after_event_id,
        "first_training_event_id": history[0].event_id, "last_training_event_id": history[-1].event_id,
    }
    if args.head_to_head_meetings is not None or args.model == DEFAULT_FORECAST_MODEL:
        event["head_to_head_meetings"] = matchup_window
    if team_window is not None:
        event["constructor_history"] = team_window
    if use_circuit_pace:
        event.update(rank_history=rank_history, circuit_finish_history=circuit_history)
        event.update(expected_grid=int(args.expected_grid), traffic_pace=int(args.traffic_pace))
        event["win_momentum"] = int(args.win_momentum)
    rankings, probabilities = forecast_field(args.model, history, race)
    rows = [{**event, **row} for row in rankings]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_table(args.output, tuple(rows[0]), rows)
    print(f"Wrote {len(rows)} driver scores for the {race.season} {race.name} to {args.output}.")
    if args.matchups_output:
        index = {driver: i for i, driver in enumerate(race.drivers)}
        pairs = []
        for first, second in combinations(sorted(index), 2):
            i, j = index[first], index[second]
            pairs.append({
                **event, "driver_1_id": first, "driver_2_id": second,
                HISTORICAL_PROBABILITY: (1 + float(race.matchups[i, j, -1])) / 2,
                "predicted_driver_1_ahead_probability": float(probabilities[i, j]),
            })
        args.matchups_output.parent.mkdir(parents=True, exist_ok=True)
        write_table(args.matchups_output, tuple(pairs[0]), pairs)
        print(f"Wrote {len(pairs)} matchup probabilities to {args.matchups_output}.")


if __name__ == "__main__":
    main()
