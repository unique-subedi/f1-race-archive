"""Export reusable next-Grand-Prix features and finishing-order labels."""

import argparse
from collections import deque
from pathlib import Path
import sys

from backtest_race_predictions import (FEATURES, LAP_FORM, NON_STARTERS, Race, load_races,
                                       load_race_lap_pace, prediction_rounds)
from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.circuit_pace import (CIRCUIT_LAYOUT_FILE, CIRCUIT_PACE_FIELDS, CIRCUIT_PACE_FILE,
                                   circuit_pace_rows, load_layouts)
from modeling.constructor_history import (CONSTRUCTOR_HISTORY_FILE, CONSTRUCTOR_MATCHUPS_FILE, DRIVER_POINTS_FILE,
                                          HISTORY_IDS, MATCHUP_IDS, PREPARED_CONSTRUCTOR_HISTORY,
                                          constructor_history_fields, constructor_tables)
from modeling.dataset import CLASSIFICATION_FILE, FINISH_HISTORY_FEATURES
from modeling.driver_context import DRIVER_CONTEXT_FIELDS, DRIVER_CONTEXT_FILE, driver_context_rows
from modeling.matchups import (MATCHUPS_FILE, PAIR_FIELDS, PREPARED_RECENT_MEETINGS, completed_orders,
                               matchup_rows, meeting_fields)
from modeling.performance_dynamics import DYNAMICS_FIELDS, DYNAMICS_FILE, performance_rows
from modeling.race_form import RACE_FORM_FIELDS, RACE_FORM_FILE, race_form_rows
from modeling.rank_history import (PREPARED_CIRCUIT_FINISH_HISTORY, PREPARED_RANK_HISTORY, RANK_HISTORY_FILE,
                                   driver_rank_history_rows, rank_history_fields)
from modeling.starting_position import EXPECTED_GRID_FIELDS, EXPECTED_GRID_FILE, expected_grid_rows
from modeling.traffic_pace import TRAFFIC_PACE_FIELDS, TRAFFIC_PACE_FILE, traffic_pace_rows
from modeling.winner_profile import (WIN_MOMENTUM_FIELDS, WIN_MOMENTUM_FILE, WINNER_PROFILE_FILE,
                                     WINNER_PROFILE_FIELDS, winner_profile_rows)

FEATURE_NAMES = ("last_finish", *LAP_FORM)
FIRST_YEAR = 1982
FEATURE_FIELDS = ("event_id", "issued_after_event_id", "season", "round", "grand_prix", "circuit_id",
                  "driver_id", "driver", "team_id", "team", *(f"x_{name}" for name in FEATURE_NAMES),
                  "x_season_opener", *FINISH_HISTORY_FEATURES)
RESULT_FIELDS = ("event_id", "rank", "driver_id")


def prepare(data, output, upcoming=None, max_head_to_head_meetings=PREPARED_RECENT_MEETINGS,
            max_constructor_history=PREPARED_CONSTRUCTOR_HISTORY, max_rank_history=PREPARED_RANK_HISTORY,
            max_circuit_finish_history=PREPARED_CIRCUIT_FINISH_HISTORY):
    races = load_races(data, FIRST_YEAR)
    pace = load_race_lap_pace(data, races)
    if upcoming:
        if int(upcoming.event_id) <= int(races[-1].event_id):
            raise ValueError("The upcoming event ID must follow the most recent completed race")
        races.append(upcoming)
    rounds = prediction_rounds(races, pace, include_season_openers=True)
    columns = [FEATURES.index(name) for name in FEATURE_NAMES]
    orders = list(completed_orders(data / "grand_prix_results.csv", NON_STARTERS))

    features, results = [], []
    finish_history = deque(maxlen=len(FINISH_HISTORY_FEATURES))
    first_cutoff = int(rounds[0].after.event_id)
    for event, positions in orders:
        if event >= first_cutoff:
            break
        finish_history.appendleft(positions)
    for race in rounds:
        finish_history.appendleft({entry["driver_id"]: entry["race_rank"] for entry in race.after.starters})
        target = race.target
        event = (target.event_id, race.after.event_id, target.year, target.round, target.name, target.circuit)
        for entry, values in zip(race.entrants, race.features[:, columns]):
            driver = tuple(entry[key] for key in ("driver_id", "driver", "team_id", "team"))
            finishes = [positions.get(entry["driver_id"], "") for positions in finish_history]
            row = (*event, *driver, *values, int(target.year != race.after.year), *finishes)
            features.append(dict(zip(FEATURE_FIELDS, row)))
        for position, driver in enumerate(race.order, start=1):
            results.append(dict(zip(RESULT_FIELDS, (target.event_id, position, driver))))

    output.mkdir(parents=True, exist_ok=True)
    write_table(output / "race_rank_features.csv", FEATURE_FIELDS, features)
    write_table(output / "race_rank_results.csv", RESULT_FIELDS, results)
    write_table(output / CLASSIFICATION_FILE, ("event_id", "driver_id", "classified"), (
        {"event_id": race.target.event_id, "driver_id": row["driver_id"], "classified": int(bool(row["race_rank"]))}
        for race in rounds for row in race.target.starters
    ))
    event_fields, result_fields = meeting_fields(max_head_to_head_meetings)
    write_table(output / MATCHUPS_FILE, (*PAIR_FIELDS, *event_fields, *result_fields),
                matchup_rows(orders, rounds, max_head_to_head_meetings))
    write_table(output / DRIVER_CONTEXT_FILE, ("event_id", "driver_id", *DRIVER_CONTEXT_FIELDS),
                driver_context_rows(data / "grand_prix_results.csv", rounds, NON_STARTERS))
    write_table(output / RACE_FORM_FILE, ("event_id", "driver_id", *RACE_FORM_FIELDS),
                race_form_rows(data / "grand_prix_results.csv", rounds, NON_STARTERS))
    write_table(output / DYNAMICS_FILE, ("event_id", "driver_id", *DYNAMICS_FIELDS),
                performance_rows(data / "grand_prix_results.csv", rounds, NON_STARTERS, pace))
    winner_profiles = list(winner_profile_rows(data / "grand_prix_results.csv", rounds, NON_STARTERS,
                                              include_momentum=True))
    for file, fields in ((WINNER_PROFILE_FILE, WINNER_PROFILE_FIELDS), (WIN_MOMENTUM_FILE, WIN_MOMENTUM_FIELDS)):
        columns = ("event_id", "driver_id", *fields)
        write_table(output / file, columns, ({key: row[key] for key in columns} for row in winner_profiles))
    layouts_path = data / CIRCUIT_LAYOUT_FILE
    if layouts_path.is_file():
        layouts = load_layouts(layouts_path)
        circuit_pace = list(circuit_pace_rows(rounds, pace, layouts))
        write_table(output / CIRCUIT_PACE_FILE, ("event_id", "driver_id", *CIRCUIT_PACE_FIELDS), circuit_pace)
        write_table(output / EXPECTED_GRID_FILE, ("event_id", "driver_id", *EXPECTED_GRID_FIELDS),
                    expected_grid_rows(rounds, circuit_pace, layouts))
        write_table(output / TRAFFIC_PACE_FILE, ("event_id", "driver_id", *TRAFFIC_PACE_FIELDS),
                    traffic_pace_rows(data, rounds))
    finish, qualifying, circuit = rank_history_fields(max_rank_history, max_circuit_finish_history)
    write_table(output / RANK_HISTORY_FILE, ("event_id", "driver_id", *finish, *qualifying, *circuit),
                driver_rank_history_rows(data / "grand_prix_results.csv", rounds, NON_STARTERS,
                                         max_rank_history, max_circuit_finish_history))
    points_path = data / DRIVER_POINTS_FILE
    if points_path.is_file():
        ranks, sizes, points, events, results_fields = constructor_history_fields(max_constructor_history)
        constructor_ranks, constructor_matchups = constructor_tables(points_path, rounds, NON_STARTERS,
                                                                     max_constructor_history)
        write_table(output / CONSTRUCTOR_HISTORY_FILE, (*HISTORY_IDS, *ranks, *sizes, *points), constructor_ranks)
        write_table(output / CONSTRUCTOR_MATCHUPS_FILE, (*MATCHUP_IDS, *events, *results_fields), constructor_matchups)
    print(f"Prepared {len(rounds)} forecast snapshots, {len(features):,} feature rows and {len(results):,} results.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--max-head-to-head-meetings", type=int, default=PREPARED_RECENT_MEETINGS,
                        help=f"Store up to this many prior meetings per pair (default {PREPARED_RECENT_MEETINGS})")
    parser.add_argument("--max-constructor-history", type=int, default=PREPARED_CONSTRUCTOR_HISTORY,
                        help=f"Store up to this many constructor races (default {PREPARED_CONSTRUCTOR_HISTORY})")
    parser.add_argument("--max-rank-history", type=int, default=PREPARED_RANK_HISTORY,
                        help=f"Store driver ranks for up to this many weekends (default {PREPARED_RANK_HISTORY})")
    parser.add_argument("--max-circuit-finish-history", type=int, default=PREPARED_CIRCUIT_FINISH_HISTORY,
                        help=f"Store up to this many finishes per circuit (default {PREPARED_CIRCUIT_FINISH_HISTORY})")
    parser.add_argument("--next-race", nargs=5, metavar=("EVENT_ID", "SEASON", "ROUND", "NAME", "CIRCUIT_ID"),
                        help="Append the next scheduled race as an unlabeled forecast")
    args = parser.parse_args()
    if args.max_head_to_head_meetings < 1:
        parser.error("--max-head-to-head-meetings must be at least 1")
    if args.max_constructor_history < 1:
        parser.error("--max-constructor-history must be at least 1")
    if args.max_rank_history < 1 or args.max_circuit_finish_history < 1:
        parser.error("--max-rank-history and --max-circuit-finish-history must be at least 1")
    upcoming = None
    if args.next_race:
        event_id, season, round_number, name, circuit = args.next_race
        upcoming = Race(int(season), int(round_number), event_id, name, circuit, [])
    prepare(args.data_dir, args.output_dir, upcoming, args.max_head_to_head_meetings, args.max_constructor_history,
            args.max_rank_history, args.max_circuit_finish_history)


if __name__ == "__main__":
    main()
