"""Check weekend results, lap, pit and weather tables against the archive."""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from build_data import ROOT, completed_races, load_rows, race_data_path, weekend_result_path
from build_lap_data import read_pit_stops
from build_race_positions import position_entries, read_recorded_positions
from verify_sources import load_csv


def csv_rows(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def require(check, why):
    if not check:
        raise ValueError(why)


def coverage_by_session(path, expected):
    rows = csv_rows(path)
    coverage = {(row["event_id"], row["session"]): row for row in rows}
    require(len(coverage) == len(rows) and coverage.keys() == expected.keys(),
            f"{path} has duplicate, missing or unexpected sessions")
    for key, row in coverage.items():
        race = expected[key]
        require((row["season"], row["round"], row["race_directory"]) == (
            race["year"], race["round"], race_data_path(race, key[1]).as_posix(),
        ), f"Coverage points to the wrong weekend: {path}, {key}")
    return coverage


def verify_weekend_results(root, races, sessions):
    partitions = defaultdict(list)
    for table in ("grand_prix_results.csv", "sprint_results.csv", "qualifying_sessions.csv"):
        for row in csv_rows(root / table):
            path = weekend_result_path(races[row["event_id"]], table, row)
            partitions[path].append(row)

    required_paths = {
        race_data_path(race, session) / "results.csv" for (_, session), race in sessions.items()
    }
    require(required_paths <= partitions.keys(), "Summary tables lack results for a completed session")
    published = {
        path.relative_to(root) for path in (root / "seasons").glob("*/*/*/*.csv")
        if path.name in {"results.csv", "qualifying_sessions.csv"}
    }
    require(published == partitions.keys(), "Missing or unexpected separate weekend results")
    for path, rows in partitions.items():
        require(csv_rows(root / path) == rows, f"Weekend results disagree with the summary in {path}")


def verify_timing(path, timing, event, entries, expected_stops, totals):
    driver_rows = csv_rows(path / "drivers.csv")
    lap_rows = csv_rows(path / "laps.csv")
    stop_rows = csv_rows(path / "pit_stops.csv")
    drivers = {row["driver_id"] for row in entries}
    for rows in (driver_rows, lap_rows, stop_rows):
        require(all(row["event_id"] == event and row["driver_id"] in drivers for row in rows),
                f"Unexpected timing or pit-stop entry in {path}")

    laps = {(r["driver_id"], r["lap_number"]): int(r["lap_time_ms"]) for r in lap_rows}
    stop_keys = {(r["driver_id"], r["stop_number"]) for r in stop_rows}
    by_lap = Counter((r["driver_id"], r["lap_number"]) for r in stop_rows)
    timed = Counter(r["driver_id"] for r in lap_rows)
    stopped = Counter(r["driver_id"] for r in stop_rows)
    missing_positions = sum(not r["position"] for r in lap_rows)
    matched_stops = sum(n for key, n in by_lap.items() if key in laps)
    require(len(laps) == len(lap_rows) == int(timing["lap_rows"])
            and len(stop_keys) == len(stop_rows) == int(timing["pit_stop_rows"])
            and missing_positions == int(timing["missing_lap_positions"])
            and matched_stops == int(timing["pit_stop_rows_matched_to_laps"]),
            f"Duplicate entries or coverage mismatch in {path}")

    if expected_stops is not None:
        def stop_key(row):
            return tuple(str(row[field]) if row[field] is not None else "" for field in (
                "driver_id", "stop_number", "lap_number", "duration_ms",
            ))
        require({stop_key(row) for row in stop_rows} == {stop_key(row) for row in expected_stops},
                f"Pit-stop details differ from F1DB in {path}")

    has_data = bool(laps or stop_rows or timing["pit_stop_source"])
    require({r["driver_id"] for r in driver_rows} == (drivers if has_data else set())
            and len(driver_rows) == (len(drivers) if has_data else 0), f"Driver coverage mismatch in {path}")
    reported = {}
    for row in driver_rows:
        driver = row["driver_id"]
        result = totals.get((event, driver))
        reported[driver] = result
        require(int(row["timed_laps"]) == timed[driver] and int(row["recorded_pit_stops"]) == stopped[driver]
                and row["reported_pit_stops"] == (str(result) if result is not None else ""),
                f"Driver totals mismatch for {driver} in {path}")

    for row in lap_rows:
        driver = row["driver_id"]
        stops = by_lap[driver, row["lap_number"]]
        expected_count = str(stops) if stops or reported[driver] is not None else ""
        require(int(row["lap_number"]) > 0 and int(row["lap_time_ms"]) > 0
                and (not row["position"] or int(row["position"]) > 0)
                and row["pit_stop_count"] == expected_count, f"Invalid lap in {path}: {row}")
    return laps


def verify_weather(path, coverage, event):
    weather = csv_rows(path / "weather.csv")
    stamps = [row["observed_at_utc"] for row in weather]
    flags = [row["rainfall"] for row in weather if row["rainfall"]]
    observed = str(int("1" in flags)) if flags else ""
    require(all(row["event_id"] == event for row in weather) and stamps == sorted(set(stamps))
            and set(flags) <= {"0", "1"} and len(weather) == int(coverage["weather_rows"])
            and len(flags) == int(coverage["rainfall_samples"]) and observed == coverage["rain_observed"],
            f"Weather coverage mismatch in {path}")


def verify_positions(root, races, drivers, sessions):
    index = root / "lap_position_coverage.csv"
    if not index.exists():
        return
    coverage = coverage_by_session(index, sessions)
    entries = position_entries(root, races.values(), drivers)
    known_charts = set()
    for key, (race, _, _, expected) in entries.items():
        session = key[2]
        directory = race_data_path(race, session)
        row = coverage[race["id"], session]
        timing_path = directory / "laps.csv"
        chart_path = directory / "lap_chart.csv"
        require(row["timing_position_file"] in ("", timing_path.as_posix())
                and row["lap_chart_file"] in ("", chart_path.as_posix()),
                f"Position index points to the wrong source files for {key}")
        known, _ = read_recorded_positions(root / timing_path) if row["timing_position_file"] else ({}, set())
        chart_rows = csv_rows(root / chart_path)
        chart = {(r["driver_id"], int(r["lap_number"])): int(r["position"]) for r in chart_rows}
        if chart:
            known_charts.add(root / chart_path)
        mode = ("timing_and_chart" if chart else "timing") if known else ("chart" if chart else "unavailable")
        combined = known.keys() | chart.keys()
        require(len(chart) == len(chart_rows) and not known.keys() & chart.keys()
                and all(r["event_id"] == race["id"] for r in chart_rows)
                and all(lap > 0 and rank > 0 for (_, lap), rank in chart.items()),
                f"Invalid or overlapping chart entries for {key}")
        require(row["position_mode"] == mode and bool(row["lap_chart_file"]) == bool(chart)
                and bool(row["timing_position_file"]) == bool(known)
                and int(row["timing_position_rows"]) == len(known)
                and int(row["chart_position_rows"]) == len(chart)
                and int(row["position_rows"]) == len(combined)
                and int(row["drivers_with_positions"]) == len({driver for driver, _ in combined})
                and int(row["credited_laps_to_check"]) == len(expected)
                and int(row["credited_laps_without_position"]) == len(expected - combined),
                f"Position coverage totals disagree for {key}")
    published = set((root / "seasons").glob("*/*/*/lap_chart.csv"))
    require(published == known_charts, "Missing or unexpected lap chart files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--archive", type=Path, default=ROOT / ".cache/source-audit/f1db.csv.zip")
    args = parser.parse_args()
    root = args.data_dir
    results = {
        "race": load_csv(root / "grand_prix_results.csv", "race_result"),
        "sprint": load_csv(root / "sprint_results.csv", "race_result"),
    }
    with ZipFile(args.archive) as archive:
        races = {race["id"]: race for race in completed_races(archive)}
        drivers = {driver["id"]: driver for driver in load_rows(archive, "drivers")}
        official_stops, reported = read_pit_stops(archive, results["race"], races)
        fastest = defaultdict(list)
        for row in load_rows(archive, "races-fastest-laps"):
            if row["lap"] and row["timeMillis"]:
                fastest[row["raceId"]].append(row)

    expected = {(event, "race"): race for event, race in races.items()}
    expected.update({(event, "sprint"): race for event, race in races.items() if race["sprintRaceLaps"]})
    verify_weekend_results(root, races, expected)
    verify_positions(root, races, drivers, expected)
    timing = coverage_by_session(root / "lap_coverage.csv", expected)
    weather = coverage_by_session(root / "weather_coverage.csv", expected)
    known_paths = {root / row["race_directory"] for row in timing.values()}
    unexpected = {p.parent for p in (root / "seasons").glob("*/*/*/*.csv")} - known_paths
    require(not unexpected, f"Unexpected weekend directories: {sorted(unexpected)}")
    compared = defaultdict(Counter)
    for (event, session), race in expected.items():
        key = event, session
        path = root / timing[key]["race_directory"]
        entries = results[session][race["year"], race["round"]]
        laps = verify_timing(path, timing[key], event, entries,
                             official_stops[event] if session == "race" else None,
                             reported if session == "race" else {})
        verify_weather(path, weather[key], event)
        if session != "race" or not laps:
            continue
        by_source = compared[timing[key]["lap_source"]]
        for row in fastest[event]:
            lap_time = laps.get((row["driverId"], row["lap"]))
            if lap_time is None:
                by_source["missing"] += 1
            elif lap_time == int(row["timeMillis"]):
                by_source["exact"] += 1
            else:
                by_source["different"] += 1

    print(f"Verified tables and coverage for {len(races)} Grands Prix and {len(expected) - len(races)} Sprints.")
    print("F1DB fastest-lap rows in Grands Prix with timing:")
    for source, counts in sorted(compared.items()):
        print(f"  {source}: {counts['exact']:,} exact, "
              f"{counts['different']:,} different, {counts['missing']:,} absent.")


if __name__ == "__main__":
    main()
