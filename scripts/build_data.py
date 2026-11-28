"""Build the published CSVs from a pinned F1DB release."""

import argparse
import csv
import hashlib
import io
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "v2026.21.0"
RELEASE_URL = f"https://github.com/f1db/f1db/releases/tag/{RELEASE}"
ARCHIVE_URL = f"https://github.com/f1db/f1db/releases/download/{RELEASE}/f1db-csv.zip"
ARCHIVE_SHA256 = "8c33f41f7e095e995634305a33b28bd8638366056f877109ffc290d06d341950"

ADDITIONAL_QUALIFYING = {
    "pre_qualifying": ("races-pre-qualifying-results", "preQualifyingDate"),
    "qualifying_session_1": ("races-qualifying-1-results", "qualifying1Date"),
    "qualifying_session_2": ("races-qualifying-2-results", "qualifying2Date"),
    "sprint_qualifying": ("races-sprint-qualifying-results", "sprintQualifyingDate"),
}
# See VERIFICATION.md for the published decisions behind these exclusions.
QUALIFYING_TIME_EXCLUSIONS = {
    ("qualifying_session_1", "737", "juan-pablo-montoya"): ("timeMillis", "74858"),
    ("sprint_qualifying", "1153", "alexander-albon"): ("q2Millis", "90216"),
}

EVENT_FIELDS = (
    "event_id", "season", "round", "race_date", "grand_prix", "circuit",
    "circuit_id", "driver_id", "driver", "team_id", "team",
)
QUALIFYING_FIELDS = (
    "qualifying_car_number", "qualifying_rank", "qualifying_result",
    "qualifying_classification_ms", "qualifying_best_lap_ms",
    "q1_ms", "q2_ms", "q3_ms",
)
RACE_FIELDS = (
    "race_car_number", "grid_rank", "grid_result", "race_rank", "race_result",
    "race_elapsed_ms", "gap_to_winner_ms", "laps_behind", "laps_completed",
    "shared_car", "retirement_reason",
)
DRIVER_POINTS_FIELDS = ("event_id", "driver_id", "team_id", "car_number", "race_result", "race_points")
CIRCUIT_FIELDS = ("event_id", "circuit_id", "layout_id", "length_km", "turns", "circuit_type")


def driver_points_rows(races):
    for row in races:
        values = (row["raceId"], row["driverId"], row["constructorId"], row["driverNumber"],
                  row["positionText"], row["points"])
        yield dict(zip(DRIVER_POINTS_FIELDS, values))


def load_rows(archive, name):
    with archive.open(f"f1db-{name}.csv") as member:
        return list(csv.DictReader(io.TextIOWrapper(member, encoding="utf-8-sig")))


def car_key(row):
    return row["raceId"], row["driverId"], row["constructorId"], row["driverNumber"]


def keyed_by_car(rows):
    by_car = {car_key(row): row for row in rows}
    if len(by_car) != len(rows):
        raise ValueError("Duplicate event, driver, constructor and car number")
    return by_car


def winner_times(rows):
    times = defaultdict(set)
    for row in rows:
        if row["positionNumber"] == "1" and row["timeMillis"]:
            times[row["raceId"]].add(int(row["timeMillis"]))
    if any(len(values) != 1 for values in times.values()):
        raise ValueError("Conflicting winner times in source")
    return {event: next(iter(values)) for event, values in times.items()}


def qualifying_fields(row, qualifying_format, session_times=()):
    stage_times = [row["q1Millis"], row["q2Millis"], row["q3Millis"]]
    if qualifying_format in ("AGGREGATE", "FOUR_LAPS"):
        # The classification time is the sum of multiple laps in these formats.
        best_lap = min(session_times, default=None)
    else:
        timed_laps = [int(value) for value in [row["timeMillis"], *stage_times] if value]
        best_lap = min(timed_laps, default=None)
    return dict(zip(QUALIFYING_FIELDS, (
        row["driverNumber"], row["positionNumber"], row["positionText"],
        row["timeMillis"], best_lap, *stage_times,
    )))


def race_fields(row, winner_time):
    gap = None
    if row["positionNumber"] == "1":
        gap = 0
    elif row["positionNumber"] and not row["gapLaps"]:
        if row["timeMillis"] and winner_time is not None:
            gap = int(row["timeMillis"]) - winner_time
            if gap < 0:
                raise ValueError(f"Classified result ahead of winner in event {row['raceId']}")
        else:
            gap = row["gapMillis"] or None
    return dict(zip(RACE_FIELDS, (
        row["driverNumber"], row["gridPositionNumber"], row["gridPositionText"],
        row["positionNumber"], row["positionText"], row["timeMillis"], gap,
        row["gapLaps"], row["laps"], row["sharedCar"], row["reasonRetired"],
    )))


def align_results(race_rows, qualifying_rows):
    """Pair exact entries, then unique driver and team matches across car changes."""
    race = keyed_by_car(race_rows)
    qualifying = keyed_by_car(qualifying_rows)
    race_counts = Counter(key[:3] for key in race)
    qualifying_counts = Counter(key[:3] for key in qualifying)
    unique_qualifying = {
        key[:3]: key for key in qualifying if qualifying_counts[key[:3]] == 1
    }
    used_qualifying = set()
    for key, race_row in race.items():
        match = key
        if key not in qualifying and race_counts[key[:3]] == 1:
            match = unique_qualifying.get(key[:3])
        qualifying_row = qualifying.get(match)
        if qualifying_row is not None:
            used_qualifying.add(match)
        yield race_row, qualifying_row
    for key in qualifying.keys() - used_qualifying:
        yield None, qualifying[key]


def write_table(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def race_data_path(race, session):
    return Path("seasons") / race["year"] / f"{int(race['round']):02d}-{race['grandPrixId']}" / session


def weekend_result_path(race, table, row):
    if table == "qualifying_sessions.csv":
        session = "sprint" if row["session"] == "sprint_qualifying" else "race"
        return race_data_path(race, session) / table
    session = "sprint" if table == "sprint_results.csv" else "race"
    return race_data_path(race, session) / "results.csv"


def write_results(output, table, fields, rows, events):
    write_table(output / table, fields, rows)
    by_weekend = defaultdict(list)
    for row in rows:
        path = weekend_result_path(events[row["event_id"]], table, row)
        by_weekend[path].append(row)
    for path, entries in by_weekend.items():
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        write_table(target, fields, entries)


def select_races(races, parser, season, round_number):
    if round_number is not None and season is None:
        parser.error("--round requires --season")
    selected = [
        race for race in races
        if (season is None or int(race["year"]) == season)
        and (round_number is None or int(race["round"]) == round_number)
    ]
    if not selected:
        parser.error("no races match the requested selection in the F1DB snapshot")
    return selected


def completed_races(archive):
    classified = {row["raceId"] for row in load_rows(archive, "races-race-results")}
    return [race for race in load_rows(archive, "races") if race["id"] in classified]


def write_race_coverage(output, staged, fields, coverage):
    indexed = {}
    if output.exists():
        with output.open(encoding="utf-8", newline="") as handle:
            indexed.update(((row["event_id"], row.get("session", "race")), row) for row in csv.DictReader(handle))
    indexed.update(((row["event_id"], row["session"]), row) for row in coverage)
    rows = sorted(indexed.values(), key=lambda row: (int(row["season"]), int(row["round"]), row.get("session", "race")))
    write_table(staged, fields, rows)


def publish_weekend_tables(output, stage):
    for path in (stage / "seasons").glob("*/*/*/*.csv"):
        target = output / path.relative_to(stage)
        target.parent.mkdir(parents=True, exist_ok=True)
        path.replace(target)


def publish_race_tables(output, stage, coverage_file, coverage, tables):
    for row in coverage:
        for name, row_count in tables.items():
            path = Path(row["race_directory"]) / name
            if not row[row_count] and (output / path).exists():
                raise ValueError(f"The source has no rows for existing {path}; check the source snapshot")
    publish_weekend_tables(output, stage)
    (stage / coverage_file).replace(output / coverage_file)


def build_tables(archive, output_dir):
    races = load_rows(archive, "races-race-results")
    write_table(output_dir / "grand_prix_driver_points.csv", DRIVER_POINTS_FIELDS, driver_points_rows(races))
    qualifying = load_rows(archive, "races-qualifying-results")
    sprints = load_rows(archive, "races-sprint-race-results")
    additional = {
        kind: load_rows(archive, name)
        for kind, (name, _) in ADDITIONAL_QUALIFYING.items()
    }
    for kind, entries in additional.items():
        for row in entries:
            exclusion = QUALIFYING_TIME_EXCLUSIONS.get((kind, row["raceId"], row["driverId"]))
            if exclusion is not None:
                field, original = exclusion
                if row[field] == original:
                    row[field] = ""
    events = {row["id"]: row for row in load_rows(archive, "races")}
    write_table(output_dir / "grand_prix_circuits.csv", CIRCUIT_FIELDS, (
        dict(zip(CIRCUIT_FIELDS, (row["id"], row["circuitId"], row["circuitLayoutId"],
                                  row["courseLength"], row["turns"], row["circuitType"])))
        for row in events.values()
    ))
    gps = {row["id"]: row["fullName"] for row in load_rows(archive, "grands-prix")}
    circuits = {row["id"]: row["fullName"] for row in load_rows(archive, "circuits")}
    drivers = {row["id"]: row["name"] for row in load_rows(archive, "drivers")}
    teams = {row["id"]: row["name"] for row in load_rows(archive, "constructors")}

    def event_fields(entry):
        event = events[entry["raceId"]]
        return dict(zip(EVENT_FIELDS, (
            event["id"], event["year"], event["round"], event["date"],
            gps[event["grandPrixId"]], circuits[event["circuitId"]], event["circuitId"],
            entry["driverId"], drivers[entry["driverId"]],
            entry["constructorId"], teams[entry["constructorId"]],
        )))

    historical_times = defaultdict(list)
    for kind in ("qualifying_session_1", "qualifying_session_2"):
        for row in additional[kind]:
            if row["timeMillis"]:
                historical_times[car_key(row)].append(int(row["timeMillis"]))

    gp_winners = winner_times(races)
    gp_results = []
    for race, quali in align_results(races, qualifying):
        row = event_fields(race or quali)
        event = events[row["event_id"]]
        row["qualifying_date"] = event["qualifyingDate"]
        row["qualifying_format"] = event["qualifyingFormat"]
        if quali is not None:
            row.update(qualifying_fields(
                quali, row["qualifying_format"], historical_times[car_key(quali)],
            ))
        if race is not None:
            row.update(race_fields(race, gp_winners.get(row["event_id"])))
        order = (race or quali)["positionDisplayOrder"]
        gp_results.append((int(row["event_id"]), race is None, int(order), row))

    session_results = []
    for kind, entries in additional.items():
        _, date_field = ADDITIONAL_QUALIFYING[kind]
        for entry in entries:
            row = event_fields(entry)
            row["session"] = kind
            row["session_date"] = events[row["event_id"]][date_field]
            # These rows describe one session each, even on aggregate weekends.
            row.update(qualifying_fields(entry, None))
            session_results.append(row)

    sprint_winners = winner_times(sprints)
    sprint_results = []
    for entry in sprints:
        row = event_fields(entry)
        row["sprint_date"] = events[row["event_id"]]["sprintRaceDate"]
        row.update(race_fields(entry, sprint_winners.get(row["event_id"])))
        sprint_results.append(row)

    write_results(
        output_dir, "grand_prix_results.csv",
        EVENT_FIELDS + ("qualifying_date", "qualifying_format") + QUALIFYING_FIELDS + RACE_FIELDS,
        [row for *_, row in sorted(gp_results, key=lambda entry: entry[:3])], events,
    )
    write_results(
        output_dir, "qualifying_sessions.csv", EVENT_FIELDS + ("session", "session_date") + QUALIFYING_FIELDS,
        session_results, events,
    )
    write_results(
        output_dir, "sprint_results.csv", EVENT_FIELDS + ("sprint_date",) + RACE_FIELDS,
        sprint_results, events,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Use a local copy of the F1DB ZIP")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    if args.archive:
        contents = args.archive.read_bytes()
    else:
        with urlopen(ARCHIVE_URL, timeout=60) as response:
            contents = response.read()
    if hashlib.sha256(contents).hexdigest() != ARCHIVE_SHA256:
        raise SystemExit(f"Source archive checksum differs from the pinned {RELEASE} ZIP")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output_dir) as staging, ZipFile(io.BytesIO(contents)) as archive:
        stage = Path(staging)
        build_tables(archive, stage)
        publish_weekend_tables(args.output_dir, stage)
        for path in stage.glob("*.csv"):
            path.replace(args.output_dir / path.name)
    print(f"Built CSVs in {args.output_dir} from F1DB {RELEASE}")


if __name__ == "__main__":
    main()
