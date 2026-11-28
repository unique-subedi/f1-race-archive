"""Export reusable next-Grand-Prix features and finishing-order labels."""

import argparse
from collections import deque
from pathlib import Path
import sys

from backtest_race_predictions import (FEATURES, LAP_FORM, NON_STARTERS, Race, load_races,
                                       load_race_lap_pace, prediction_rounds)
from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.dataset import FINISH_HISTORY_FEATURES
from modeling.matchups import (MATCHUPS_FILE, PAIR_FIELDS, PREPARED_RECENT_MEETINGS, completed_orders,
                               matchup_rows, meeting_fields)

FEATURE_NAMES = ("last_finish", *LAP_FORM)
FIRST_YEAR = 1982
FEATURE_FIELDS = ("event_id", "issued_after_event_id", "season", "round", "grand_prix", "circuit_id",
                  "driver_id", "driver", "team_id", "team", *(f"x_{name}" for name in FEATURE_NAMES),
                  "x_season_opener", *FINISH_HISTORY_FEATURES)
RESULT_FIELDS = ("event_id", "rank", "driver_id")


def prepare(data, output, upcoming=None, max_head_to_head_meetings=PREPARED_RECENT_MEETINGS):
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
    event_fields, result_fields = meeting_fields(max_head_to_head_meetings)
    write_table(output / MATCHUPS_FILE, (*PAIR_FIELDS, *event_fields, *result_fields),
                matchup_rows(orders, rounds, max_head_to_head_meetings))
    print(f"Prepared {len(rounds)} forecast snapshots, {len(features):,} feature rows and {len(results):,} results.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--max-head-to-head-meetings", type=int, default=PREPARED_RECENT_MEETINGS,
                        help=f"Store up to this many prior meetings per pair (default {PREPARED_RECENT_MEETINGS})")
    parser.add_argument("--next-race", nargs=5, metavar=("EVENT_ID", "SEASON", "ROUND", "NAME", "CIRCUIT_ID"),
                        help="Append the next scheduled race as an unlabeled forecast")
    args = parser.parse_args()
    if args.max_head_to_head_meetings < 1:
        parser.error("--max-head-to-head-meetings must be at least 1")
    upcoming = None
    if args.next_race:
        event_id, season, round_number, name, circuit = args.next_race
        upcoming = Race(int(season), int(round_number), event_id, name, circuit, [])
    prepare(args.data_dir, args.output_dir, upcoming, args.max_head_to_head_meetings)


if __name__ == "__main__":
    main()
