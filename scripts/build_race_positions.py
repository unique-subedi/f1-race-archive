"""Add historical and supplemental lap positions from a pinned lap-chart release."""

import argparse
import csv
import hashlib
import shutil
import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_data import (
    ARCHIVE_SHA256, ARCHIVE_URL, ROOT, completed_races, load_rows, publish_race_tables,
    race_data_path, select_races, write_race_coverage, write_table,
)
from verify_sources import cached_download, load_csv, normalize

SOURCE_URL = (
    "https://github.com/mclarenmp4-22/f1resultsdatabase/releases/download/"
    "v2.10.1%2B20260921/sessionresults.zip"
)
SOURCE_SHA256 = "27b0e561ecd7e9466e390abcb66dd03160629e7481edfd9ad2cddcea87b07fc3"
FIRST_TIMED_SEASON = 1982
# The timing feed credits laps to drivers who retired earlier or did not start in these races.
CHART_PREFERRED = {(2001, 13), (2001, 14), (2001, 15), (2001, 17), (2009, 13)}
# The historical chart identifies the actual driver in the car entered under Trintignant's name.
RESULT_ALIASES = {("14", "maurice-trintignant"): "jean-behra"}
# The upstream export assigned the wrong Behra to the 1959 Monaco chart.
CHART_ALIASES = {("76", "José Behra"): "jean-behra"}
CHART_FIELDS = ("event_id", "driver_id", "lap_number", "position")
COVERAGE_FIELDS = (
    "event_id", "season", "round", "session", "race_directory", "position_mode",
    "position_rows", "drivers_with_positions", "credited_laps_to_check", "credited_laps_without_position",
    "conflicting_chart_laps", "timing_position_rows", "chart_position_rows", "timing_position_file",
    "lap_chart_file",
)


def checked_source(path, url, checksum, offline):
    if not path.exists():
        cached_download(url, path, offline)
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise ValueError(f"Unexpected source checksum for {path}")
    return path


def position_entries(data, races, drivers):
    entries = {}
    race_by_key = {(race["year"], race["round"]): race for race in races}
    for session, filename in (("race", "grand_prix_results.csv"), ("sprint", "sprint_results.csv")):
        for key, rows in load_csv(data / filename, "race_result").items():
            if key not in race_by_key:
                continue
            race = race_by_key[key]
            names, births = defaultdict(set), defaultdict(set)
            credited = {}
            shared = set()
            shared_numbers = {
                row["race_car_number"] for row in rows if row["shared_car"] == "true" and row["race_car_number"]
            }
            for row in rows:
                archive_id = row["driver_id"]
                driver = RESULT_ALIASES.get((race["id"], archive_id), archive_id)
                person = drivers[driver]
                for name in (person["name"], person["fullName"]):
                    names[normalize(name)].add(driver)
                if person["dateOfBirth"]:
                    births[person["dateOfBirth"]].add(driver)
                credited[driver] = max(credited.get(driver, 0), int(row["laps_completed"] or 0))
                if row["shared_car"] == "true" or row["race_car_number"] in shared_numbers:
                    shared.add(driver)
            expected = {
                (driver, lap)
                for driver, count in credited.items() if driver not in shared
                for lap in range(1, count + 1)
            }
            entries[(*map(int, key), session)] = race, names, births, expected
    return entries


def read_recorded_positions(path):
    if not path.exists():
        return {}, set()
    known = {}
    unranked = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            key = row["driver_id"], int(row["lap_number"])
            if row["position"]:
                known[key] = int(row["position"])
            else:
                unranked.add(key)
    return known, unranked


def read_lap_charts(source, entries, timing, cache):
    positions = defaultdict(dict)
    ambiguous = defaultdict(set)
    matched_drivers = {}
    selected = set()
    for key, (_, _, _, expected) in entries.items():
        known, unranked = timing[key]
        if key[0] < FIRST_TIMED_SEASON or key[:2] in CHART_PREFERRED or unranked or expected - known.keys():
            selected.add(key)
    with TemporaryDirectory(dir=cache) as temporary, ZipFile(source) as archive:
        database = Path(temporary) / "sessionresults.db"
        with archive.open(database.name) as member, database.open("wb") as handle:
            shutil.copyfileobj(member, handle)
        connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            rows = connection.execute("""
                SELECT g.Season, g.RoundNumber, g.DateInDateTime, lower(x.Session), x.Driver,
                       d.Birthdate, x.Lap, x.Position
                FROM LapByLap AS x
                JOIN GrandsPrix AS g ON g.ID = x.GrandPrixID
                LEFT JOIN Drivers AS d ON d.ID = x.DriverID
                WHERE x.Session IN ('Race', 'Sprint') AND x.Position > 0 AND x.Lap > 0
            """)
            for year, round_number, day, session, name, birth, lap, position in rows:
                key = year, round_number, session
                if key not in selected:
                    continue
                race, names, births, expected = entries[key]
                if (key, name) not in matched_drivers:
                    if abs((date.fromisoformat(day) - date.fromisoformat(race["date"])).days) > 1:
                        raise ValueError(f"Lap chart date does not match the race for {key}")
                    alias = CHART_ALIASES.get((race["id"], name))
                    ids = {alias} if alias else names.get(normalize(name)) or births.get(birth, set())
                    if len(ids) != 1:
                        raise ValueError(f"Unknown or ambiguous lap chart driver {name!r} for {key}")
                    matched_drivers[key, name] = next(iter(ids))
                lap_key = matched_drivers[key, name], lap
                known, unranked = timing[key]
                if year >= FIRST_TIMED_SEASON and key[:2] not in CHART_PREFERRED:
                    # Supplement absent ranks on timed laps or laps credited in the classification.
                    if lap_key in known or (lap_key not in unranked and lap_key not in expected):
                        continue
                chart = positions[key]
                if lap_key in chart and chart[lap_key] != position:
                    ambiguous[key].add(lap_key)
                chart[lap_key] = position
        finally:
            connection.close()
    for key, keys in ambiguous.items():
        for lap_key in keys:
            del positions[key][lap_key]
    return positions, ambiguous


def build_positions(data, stage, source, entries, cache):
    timing = {
        key: read_recorded_positions(data / race_data_path(race, key[2]) / "laps.csv")
        for key, (race, _, _, _) in entries.items()
    }
    charts, ambiguous = read_lap_charts(source, entries, timing, cache)
    coverage = []
    for key, (race, _, _, expected) in sorted(entries.items()):
        year, round_number, session = key
        known, _ = timing[key]
        chart = charts.get(key, {})
        directory = race_data_path(race, session)
        chart_path = directory / "lap_chart.csv"
        if chart:
            target = stage / chart_path
            target.parent.mkdir(parents=True, exist_ok=True)
            rows = (
                dict(zip(CHART_FIELDS, (race["id"], driver, lap, position)))
                for (driver, lap), position in sorted(chart.items(), key=lambda item: (
                    item[0][1], item[1], item[0][0],
                ))
            )
            write_table(target, CHART_FIELDS, rows)
            if key[:2] in CHART_PREFERRED:
                known = {}
        if known:
            mode = "timing_and_chart" if chart else "timing"
        else:
            mode = "chart" if chart else "unavailable"
        visible = known.keys() | chart.keys()
        coverage.append(dict(zip(COVERAGE_FIELDS, (
            race["id"], year, round_number, session, directory.as_posix(), mode,
            len(visible), len({driver for driver, _ in visible}), len(expected), len(expected - visible),
            len(ambiguous.get(key, ())), len(known), len(chart),
            (directory / "laps.csv").as_posix() if known else "",
            chart_path.as_posix() if chart else "",
        ))))
    return coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data", help="Published results and lap timing")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache/position-audit")
    parser.add_argument("--archive", type=Path, default=ROOT / ".cache/source-audit/f1db.csv.zip")
    parser.add_argument("--season", type=int)
    parser.add_argument("--round", type=int, help="Select one round within --season")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()

    args.cache.mkdir(parents=True, exist_ok=True)
    args.archive.parent.mkdir(parents=True, exist_ok=True)
    archive_path = checked_source(args.archive, ARCHIVE_URL, ARCHIVE_SHA256, args.offline)
    source = checked_source(args.cache / "sessionresults.zip", SOURCE_URL, SOURCE_SHA256, args.offline)
    with ZipFile(archive_path) as archive:
        races = select_races(completed_races(archive), parser, args.season, args.round)
        drivers = {driver["id"]: driver for driver in load_rows(archive, "drivers")}
    entries = position_entries(args.data_dir, races, drivers)
    expected = {(int(race["year"]), int(race["round"]), "race") for race in races}
    expected.update((int(race["year"]), int(race["round"]), "sprint") for race in races if race["sprintRaceLaps"])
    if entries.keys() != expected:
        raise ValueError("Results CSVs do not cover the selected sessions in the F1DB release")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output_dir) as staging:
        stage = Path(staging)
        coverage = build_positions(args.data_dir, stage, source, entries, args.cache)
        filename = "lap_position_coverage.csv"
        write_race_coverage(args.output_dir / filename, stage / filename, COVERAGE_FIELDS, coverage)
        publish_race_tables(args.output_dir, stage, filename, coverage, {"lap_chart.csv": "chart_position_rows"})

    for kind in ("race", "sprint"):
        sessions = [row for row in coverage if row["session"] == kind]
        covered = [row for row in sessions if row["position_rows"]]
        print(f"{kind.title()}: {len(covered)}/{len(sessions)} sessions with positions, "
              f"{sum(row['position_rows'] for row in covered):,} driver-lap positions.")


if __name__ == "__main__":
    main()
