"""Build race and Sprint timing from TracingInsights, Jolpica-F1 and F1DB."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_data import (
    ARCHIVE_SHA256, ARCHIVE_URL, ROOT, completed_races, load_rows, publish_race_tables,
    race_data_path, select_races,
    write_race_coverage, write_table,
)
from verify_sources import (
    API, DUMP_URL, PAGE_SIZE, api_entries, api_row, cached_download, dump_driver_identity,
    dump_rows, dump_table, load_csv, match_entries, milliseconds,
)

FIRST_HISTORICAL_LAP_SEASON = 1982
FIRST_JOLPICA_LAP_SEASON = 1996
HISTORICAL_REVISION = "41ab91c48792bfd6e81ccb8c4458d881d3133ef1"
HISTORICAL_URL = (
    f"https://raw.githubusercontent.com/TracingInsights/RaceData/{HISTORICAL_REVISION}"
    "/f1db-csv/f1db-races-lap-times.csv"
)
HISTORICAL_SHA256 = "4845edb0059188e78f20400e564e9d8262fda6e7bc26811f241232a22bd7a390"
HISTORICAL_DUPLICATE_EVENTS = {"453", "469"}  # 1988 and 1989 Brazilian Grands Prix
LAP_FIELDS = ("event_id", "driver_id", "lap_number", "lap_time_ms", "position", "pit_stop_count")
PIT_FIELDS = ("event_id", "driver_id", "stop_number", "lap_number", "duration_ms")
DRIVER_FIELDS = ("event_id", "driver_id", "timed_laps", "recorded_pit_stops", "reported_pit_stops")
COVERAGE_FIELDS = (
    "event_id", "season", "round", "session", "race_directory", "archive_reported_laps", "lap_rows",
    "lap_source",
    "missing_lap_positions", "pit_stop_rows", "pit_stop_source", "pit_stop_rows_matched_to_laps",
)


def read_historical_laps(path, events):
    entries = {
        rows[0]["event_id"]: (key, {row["driver_id"] for row in rows})
        for key, rows in events.items()
        if key[2] == "race" and FIRST_HISTORICAL_LAP_SEASON <= int(key[0]) < FIRST_JOLPICA_LAP_SEASON
    }
    laps = defaultdict(dict)
    seen_duplicates = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            year = int(row["year"])
            if year >= FIRST_JOLPICA_LAP_SEASON or row["raceId"] not in entries:
                continue
            event, driver = row["raceId"], row["driverId"]
            key, drivers = entries[event]
            if key[:2] != (row["year"], row["round"]) or driver not in drivers:
                raise ValueError(f"Historical lap has no matching race entry: {event}, {driver}")
            lap_key = driver, int(row["lap"])
            if event in HISTORICAL_DUPLICATE_EVENTS and lap_key in laps[key]:
                if (event, lap_key) in seen_duplicates:
                    raise ValueError(f"Unexpected third historical lap record: {event}, {lap_key}")
                # The first series reproduces the official elapsed time of the leaders of both races.
                seen_duplicates.add((event, lap_key))
                continue
            save_lap(laps[key], key, driver, row["lap"], row["time"], row["position"])
    if missing := {key for key, _ in entries.values()} - laps.keys():
        raise ValueError(f"Missing historical timing for {sorted(missing)}")
    return laps


def read_jolpica_sessions(archive, events, archive_drivers):
    seasons = dump_table(archive, "season")
    rounds = dump_table(archive, "round")
    sessions = dump_table(archive, "session")
    drivers = dump_table(archive, "driver")
    memberships = dump_table(archive, "teamdriver")
    round_entries = dump_table(archive, "roundentry")

    race_entries = defaultdict(list)
    session_types = {"R": "race", "SR": "sprint"}
    for entry in dump_rows(archive, "sessionentry"):
        session = sessions[entry["session_id"]]
        if session["type"] not in session_types or session["is_cancelled"] == "t":
            continue
        race = rounds[session["round_id"]]
        key = seasons[race["season_id"]]["year"], race["number"], session_types[session["type"]]
        if race["is_cancelled"] == "t" or key not in events or int(key[0]) < FIRST_JOLPICA_LAP_SEASON:
            continue
        identity = dump_driver_identity(round_entries[entry["round_entry_id"]], memberships, drivers)
        race_entries[key].append({"session_entry_id": entry["id"], **identity})

    matched_entries = {}
    for key, entries in race_entries.items():
        matches, _, unmatched = match_entries(events[key], entries, archive_drivers, "race")
        for local, source in matches:
            matched_entries[source["session_entry_id"]] = (key, local["driver_id"])
        for source in unmatched:
            matched_entries[source["session_entry_id"]] = (key, None)

    laps = defaultdict(dict)
    sprint_lap_keys = {}
    for row in dump_rows(archive, "lap"):
        entry = matched_entries.get(row["session_entry_id"])
        if entry is None or not row["number"]:
            continue
        key, driver = entry
        if key[2] == "sprint":
            sprint_lap_keys[row["id"]] = row["session_entry_id"], int(row["number"])
        if row["is_deleted"] != "f" or not row["time"]:
            continue
        if driver is None:
            raise ValueError(f"Timed Jolpica race entry {row['session_entry_id']} in {key} has no archive match")
        save_lap(laps[key], key, driver, row["number"], row["time"], row["position"])
    sprint_stops = defaultdict(list)
    sprint_stop_keys = set()
    for row in dump_rows(archive, "pitstop"):
        entry = matched_entries.get(row["session_entry_id"])
        if entry is None or entry[0][2] != "sprint":
            continue
        key, driver = entry
        if driver is None:
            raise ValueError(f"Jolpica Sprint pit stop {row['id']} in {key} has no archive match")
        linked_lap = sprint_lap_keys.get(row["lap_id"])
        if linked_lap and linked_lap[0] != row["session_entry_id"]:
            raise ValueError(f"Jolpica Sprint pit stop {row['id']} belongs to a different driver")
        stop_number = int(row["number"])
        stop_key = key, driver, stop_number
        if stop_number < 1 or stop_key in sprint_stop_keys:
            raise ValueError(f"Invalid or repeated Jolpica Sprint pit stop: {stop_key}")
        sprint_stop_keys.add(stop_key)
        event = events[key][0]["event_id"]
        data = (event, driver, stop_number, linked_lap[1] if linked_lap else None,
                milliseconds(row["duration"]))
        sprint_stops[key].append(dict(zip(PIT_FIELDS, data)))
    return laps, sprint_stops


def save_lap(laps, event, driver, lap_number, lap_time, position):
    number = int(lap_number)
    time = milliseconds(lap_time)
    place = int(position) if position else None
    if number < 1 or time is None or time < 1 or (place is not None and place < 1):
        raise ValueError(f"Invalid lap timing for {event}, {driver}, lap {number}")
    lap_key = driver, number
    if lap_key in laps and laps[lap_key] != (time, place):
        raise ValueError(f"Conflicting lap timings for {event}, {driver}, lap {number}")
    laps[lap_key] = time, place


def read_api_laps(event, entries, archive_drivers, cache, offline):
    year, round_number = event
    endpoint = f"{year}/{round_number}/laps"
    total = None
    offset = 0
    reference = {}
    laps = {}
    while total is None or offset < total:
        url = f"{API}/{endpoint}/?limit={PAGE_SIZE}&offset={offset}"
        path = cache / f"jolpica-{year}-{round_number}-laps-{offset}.json"
        page = json.loads(cached_download(url, path, offline))["MRData"]
        page_total = int(page["total"])
        if int(page["offset"]) != offset or total not in (None, page_total):
            raise ValueError(f"Unexpected pagination for Jolpica laps at {event}")
        total = page_total
        count = 0
        for race in page["RaceTable"]["Races"]:
            if (race["season"], race["round"]) != event:
                raise ValueError(f"Unexpected event in Jolpica lap results for {event}")
            for group in race["Laps"]:
                for timing in group["Timings"]:
                    count += 1
                    save_lap(laps, event, timing["driverId"], group["number"], timing["time"], timing["position"])
        if count == 0 and offset < total:
            raise ValueError(f"Missing Jolpica lap page for {event} at offset {offset}")
        offset += count

    if not laps:
        return laps
    for key, result in api_entries(f"{year}/{round_number}/results", "Results", cache, offline):
        if key != event:
            raise ValueError(f"Unexpected event in Jolpica race results for {event}")
        identity = api_row(result, "race")
        reference[identity["driver_id"]] = identity
    matches, _, _ = match_entries(entries, list(reference.values()), archive_drivers, "race")
    driver_ids = {other["driver_id"]: local["driver_id"] for local, other in matches}
    if missing := {driver for driver, _ in laps} - driver_ids.keys():
        raise ValueError(f"Timed Jolpica drivers without archive matches in {event}: {sorted(missing)}")
    return {(driver_ids[driver], number): value for (driver, number), value in laps.items()}


def read_pit_stops(archive, events, selected_event_ids):
    race_entries = {(r["event_id"], r["driver_id"]) for entries in events.values() for r in entries}
    stops = defaultdict(list)
    counts = Counter()
    seen = set()
    for row in load_rows(archive, "races-pit-stops"):
        event, driver = row["raceId"], row["driverId"]
        if event not in selected_event_ids:
            continue
        if (event, driver) not in race_entries:
            raise ValueError(f"Pit stop without a matching archive result: {event}, {driver}")
        stop_number, lap_number = int(row["stop"]), int(row["lap"])
        duration = int(row["timeMillis"]) if row["timeMillis"] else None
        key = event, driver, stop_number
        if key in seen or min(stop_number, lap_number) < 1 or (duration is not None and duration < 1):
            raise ValueError(f"Invalid or repeated pit stop: {key}")
        seen.add(key)
        counts[event, driver] += 1
        stops[event].append(dict(zip(PIT_FIELDS, (event, driver, stop_number, lap_number, duration))))

    # F1DB can export an all-zero column for a race whose stops are missing.
    reported_counts = {}
    for row in load_rows(archive, "races-race-results"):
        event, driver = row["raceId"], row["driverId"]
        if event in stops and row["pitStops"] and (event, driver) in race_entries:
            reported_counts[event, driver] = int(row["pitStops"])
    if any(counts[key] != n for key, n in reported_counts.items()) or counts.keys() - reported_counts.keys():
        raise ValueError("F1DB pit-stop detail does not reconcile with reported driver totals")
    return stops, reported_counts


def coverage_and_laps(events, race_metadata, laps, lap_sources, race_stops, sprint_stops, reported_pits):
    race_laps = {}
    pit_stops = {}
    driver_coverage = {}
    coverage = []
    reported_pit_events = {event for event, _ in reported_pits}
    for key, entries in sorted(events.items(), key=lambda item: (
        int(item[0][0]), int(item[0][1]), item[0][2],
    )):
        season, round_number, session = key
        event_ids = {r["event_id"] for r in entries}
        if len(event_ids) != 1:
            raise ValueError(f"Ambiguous archive event for round {season}/{round_number}")
        event = next(iter(event_ids))
        observed = laps.get(key, {})
        lap_counts = {}
        for row in entries:
            if row["laps_completed"]:
                driver = row["driver_id"]
                lap_counts[driver] = max(lap_counts.get(driver, 0), int(row["laps_completed"]))

        if session == "race":
            stops = race_stops.get(event, [])
            pit_source = "f1db" if event in reported_pit_events else None
        else:
            stops = sprint_stops.get(key, [])
            pit_source = "jolpica_dump" if stops else None
        stops_by_lap = Counter((row["driver_id"], row["lap_number"]) for row in stops)
        directory = race_data_path(race_metadata[event], session)
        if observed or stops or pit_source:
            timed_by_driver = Counter(driver for driver, _ in observed)
            recorded_by_driver = Counter(row["driver_id"] for row in stops)
            driver_coverage[directory] = [
                dict(zip(DRIVER_FIELDS, (
                    event, driver, timed_by_driver[driver], recorded_by_driver[driver],
                    reported_pits.get((event, driver)) if session == "race" else None,
                )))
                for driver in sorted({row["driver_id"] for row in entries})
            ]
        coverage.append(dict(zip(COVERAGE_FIELDS, (
            event, season, round_number, session, directory.as_posix(),
            sum(lap_counts.values()) if lap_counts else None,
            len(observed), lap_sources.get(key),
            sum(position is None for _, position in observed.values()),
            len(stops), pit_source, sum(n for key, n in stops_by_lap.items() if key in observed),
        ))))
        if stops:
            pit_stops[directory] = sorted(stops, key=lambda row: (row["driver_id"], row["stop_number"]))
        if observed:
            rows = []
            for (driver, number), (time, position) in sorted(observed.items()):
                stop_count = stops_by_lap[driver, number]
                has_total = session == "race" and (event, driver) in reported_pits
                count = stop_count if stop_count or has_total else None
                rows.append((event, driver, number, time, position, count))
            race_laps[directory] = rows
    return race_laps, pit_stops, driver_coverage, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Pinned F1DB archive path. Defaults to the cache.")
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache/source-audit")
    parser.add_argument("--sprint-results", type=Path, default=ROOT / "data/sprint_results.csv")
    parser.add_argument("--season", type=int, help="Build or update only this season")
    parser.add_argument("--round", type=int, help="Build or update only this round within --season")
    parser.add_argument("--results", type=Path, default=ROOT / "data/grand_prix_results.csv")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--offline", action="store_true", help="Use cached source inputs only")
    parser.add_argument("--dump-only", action="store_true", help="Skip API supplements for races missing from the dump")
    args = parser.parse_args()

    args.cache.mkdir(parents=True, exist_ok=True)
    archive_path = args.archive or args.cache / "f1db.csv.zip"
    if args.archive is None and not archive_path.exists():
        cached_download(ARCHIVE_URL, archive_path, args.offline)
    if hashlib.sha256(archive_path.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("F1DB archive checksum differs from the pinned release")
    dump_path = args.cache / "jolpica.csv.zip"
    if not dump_path.exists():
        cached_download(DUMP_URL, dump_path, args.offline)

    with ZipFile(archive_path) as archive:
        race_metadata = {r["id"]: r for r in select_races(
            completed_races(archive), parser, args.season, args.round,
        )}
        selected_keys = {(r["year"], r["round"]) for r in race_metadata.values()}
        race_entries = {
            key: entries for key, entries in load_csv(args.results, "race_result").items()
            if key in selected_keys
        }
        if set(race_entries) != selected_keys:
            raise ValueError("The race classification CSV is missing selected events. Rebuild it first.")
        events = {(*key, "race"): entries for key, entries in race_entries.items()}
        events.update({
            (*key, "sprint"): entries for key, entries in load_csv(args.sprint_results, "race_result").items()
            if key in selected_keys
        })
        expected_sprints = {
            (r["year"], r["round"], "sprint") for r in race_metadata.values() if r["sprintRaceLaps"]
        }
        if not expected_sprints <= events.keys():
            raise ValueError("The sprint classification CSV is missing selected sprints. Rebuild it first.")
        archive_drivers = {r["id"]: r for r in load_rows(archive, "drivers")}
        race_stops, reported_pits = read_pit_stops(archive, race_entries, race_metadata)
    with ZipFile(dump_path) as archive:
        laps, sprint_stops = read_jolpica_sessions(archive, events, archive_drivers)

    sources = {key: "jolpica_dump" for key in laps}
    if any(FIRST_HISTORICAL_LAP_SEASON <= int(key[0]) < FIRST_JOLPICA_LAP_SEASON for key in race_entries):
        historical_path = args.cache / "tracing-insights-laps.csv"
        if not historical_path.exists():
            cached_download(HISTORICAL_URL, historical_path, args.offline)
        if hashlib.sha256(historical_path.read_bytes()).hexdigest() != HISTORICAL_SHA256:
            raise ValueError("Historical lap archive checksum differs from the pinned revision")
        historical_laps = read_historical_laps(historical_path, events)
        laps.update(historical_laps)
        sources.update((key, "tracing_insights") for key in historical_laps)

    if not args.dump_only:
        for key, entries in sorted(race_entries.items()):
            session_key = (*key, "race")
            if int(key[0]) >= FIRST_JOLPICA_LAP_SEASON and not laps.get(session_key):
                if supplement := read_api_laps(key, entries, archive_drivers, args.cache, args.offline):
                    laps[session_key] = supplement
                    sources[session_key] = "jolpica_api"

    race_laps, pit_stops, driver_coverage, coverage = coverage_and_laps(
        events, race_metadata, laps, sources, race_stops, sprint_stops, reported_pits,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output_dir) as staging:
        stage = Path(staging)
        for directory, drivers in driver_coverage.items():
            target = stage / directory
            target.mkdir(parents=True)
            write_table(target / "drivers.csv", DRIVER_FIELDS, drivers)
            if directory in race_laps:
                rows = (dict(zip(LAP_FIELDS, row)) for row in race_laps[directory])
                write_table(target / "laps.csv", LAP_FIELDS, rows)
            if directory in pit_stops:
                write_table(target / "pit_stops.csv", PIT_FIELDS, pit_stops[directory])
        filename = "lap_coverage.csv"
        write_race_coverage(args.output_dir / filename, stage / filename, COVERAGE_FIELDS, coverage)
        publish_race_tables(args.output_dir, stage, filename, coverage, {
            "laps.csv": "lap_rows", "pit_stops.csv": "pit_stop_rows",
        })

    for session in ("race", "sprint"):
        sessions = [row for row in coverage if row["session"] == session]
        total_laps = sum(row["lap_rows"] for row in sessions)
        total_stops = sum(row["pit_stop_rows"] for row in sessions)
        covered = sum(bool(row["lap_rows"]) for row in sessions)
        print(f"{session.title()}: {total_laps:,} timed laps in {covered} sessions and {total_stops:,} pit stops.")
    print(f"Jolpica dump SHA-256: {hashlib.sha256(dump_path.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
