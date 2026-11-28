"""Export reusable next-Grand-Prix features and finishing-order labels."""

import argparse
from pathlib import Path

from backtest_race_predictions import FEATURES, LAP_FORM, Race, load_races, load_race_lap_pace, prediction_rounds
from build_data import ROOT, write_table

FEATURE_NAMES = ("last_finish", *LAP_FORM)
FIRST_YEAR = 1982
FEATURE_FIELDS = ("event_id", "issued_after_event_id", "season", "round", "grand_prix", "circuit_id",
                  "driver_id", "driver", "team_id", "team", *(f"x_{name}" for name in FEATURE_NAMES),
                  "x_season_opener")
RESULT_FIELDS = ("event_id", "rank", "driver_id")


def prepare(data, output, upcoming=None):
    races = load_races(data, FIRST_YEAR)
    pace = load_race_lap_pace(data, races)
    if upcoming:
        if int(upcoming.event_id) <= int(races[-1].event_id):
            raise ValueError("The upcoming event ID must follow the most recent completed race")
        races.append(upcoming)
    rounds = prediction_rounds(races, pace, include_season_openers=True)
    columns = [FEATURES.index(name) for name in FEATURE_NAMES]

    features, results = [], []
    for race in rounds:
        target = race.target
        event = (target.event_id, race.after.event_id, target.year, target.round, target.name, target.circuit)
        for entry, values in zip(race.entrants, race.features[:, columns]):
            driver = tuple(entry[key] for key in ("driver_id", "driver", "team_id", "team"))
            row = (*event, *driver, *values, int(target.year != race.after.year))
            features.append(dict(zip(FEATURE_FIELDS, row)))
        for position, driver in enumerate(race.order, start=1):
            results.append(dict(zip(RESULT_FIELDS, (target.event_id, position, driver))))

    output.mkdir(parents=True, exist_ok=True)
    write_table(output / "race_rank_features.csv", FEATURE_FIELDS, features)
    write_table(output / "race_rank_results.csv", RESULT_FIELDS, results)
    print(f"Prepared {len(rounds)} forecast snapshots, {len(features):,} feature rows and {len(results):,} results.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--next-race", nargs=5, metavar=("EVENT_ID", "SEASON", "ROUND", "NAME", "CIRCUIT_ID"),
                        help="Append the next scheduled race as an unlabeled forecast")
    args = parser.parse_args()
    upcoming = None
    if args.next_race:
        event_id, season, round_number, name, circuit = args.next_race
        upcoming = Race(int(season), int(round_number), event_id, name, circuit, [])
    prepare(args.data_dir, args.output_dir, upcoming)


if __name__ == "__main__":
    main()
