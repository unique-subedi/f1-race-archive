"""Build race and Sprint weather CSVs from OpenF1."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from zipfile import ZipFile

from build_data import (
    ARCHIVE_SHA256, ARCHIVE_URL, ROOT, completed_races, publish_race_tables, race_data_path, select_races,
    write_race_coverage, write_table,
)
from verify_sources import cached_download

OPENF1 = "https://api.openf1.org/v1"
FIRST_SEASON = 2023
WEATHER_FIELDS = {
    "air_temperature_c": "air_temperature",
    "track_temperature_c": "track_temperature",
    "humidity_pct": "humidity",
    "pressure_mbar": "pressure",
    "rainfall": "rainfall",
    "wind_speed_mps": "wind_speed",
    "wind_direction_deg": "wind_direction",
}
COVERAGE_FIELDS = (
    "event_id", "season", "round", "session", "race_directory", "weather_rows",
    "rainfall_samples", "rain_observed", "openf1_session_key",
)


def utc_timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def get_weather_json(cache, offline, resource, filename, **params):
    url = f"{OPENF1}/{resource}?{urlencode(params)}"
    payload = json.loads(cached_download(url, cache / filename, offline))
    if not isinstance(payload, list):
        raise ValueError(f"Unexpected OpenF1 response for {resource}")
    return payload


def sessions_by_date(cache, offline, season, name, prefix):
    sessions = defaultdict(list)
    if season >= FIRST_SEASON:
        for session in get_weather_json(
            cache, offline, "sessions", f"{prefix}-{season}.json", year=season, session_name=name,
        ):
            if session["session_name"] == name and not session.get("is_cancelled"):
                day = utc_timestamp(session["date_start"]).date().isoformat()
                sessions[day].append(session)
    return sessions


def observations_for_session(event, session, cache, offline):
    key = session["session_key"]
    samples = get_weather_json(cache, offline, "weather", f"weather-{key}.json", session_key=key)
    by_timestamp = {}
    race_start = utc_timestamp(session["date_start"])
    for sample in samples:
        if sample["session_key"] != key:
            raise ValueError(f"OpenF1 weather session mismatch for event {event}")
        timestamp = utc_timestamp(sample["date"])
        # The OpenF1 feed also includes pre-session observations.
        if timestamp < race_start:
            continue
        row = {field: sample.get(source) for field, source in WEATHER_FIELDS.items()}
        if row["rainfall"] not in (None, 0, 1):
            raise ValueError(f"Invalid rainfall flag for event {event}: {row['rainfall']}")
        if timestamp in by_timestamp and by_timestamp[timestamp] != row:
            raise ValueError(f"Conflicting weather observations for event {event}")
        by_timestamp[timestamp] = row
    return [
        {"event_id": event, "observed_at_utc": timestamp.isoformat(timespec="milliseconds"), **row}
        for timestamp, row in sorted(by_timestamp.items())
    ]


def build_weather(events, cache, offline):
    races_by_season = defaultdict(list)
    for row in events:
        races_by_season[int(row["year"])].append(row)

    weather = {}
    coverage = []
    for season, races in sorted(races_by_season.items()):
        race_dates = sessions_by_date(cache, offline, season, "Race", "sessions")
        sprint_dates = {}
        if any(race["sprintRaceLaps"] for race in races):
            sprint_dates = sessions_by_date(cache, offline, season, "Sprint", "sprints")

        for race in races:
            sessions = [("race", race_dates.get(race["date"], []))]
            if race["sprintRaceLaps"]:
                meetings = {session["meeting_key"] for session in sessions[0][1]}
                sprint_date = race["sprintRaceDate"]
                sprint_candidates = sprint_dates.get(sprint_date, []) if sprint_date else [
                    session for items in sprint_dates.values() for session in items
                    if session["meeting_key"] in meetings
                ]
                sprint = [
                    session for session in sprint_candidates
                    if not meetings or session["meeting_key"] in meetings
                ]
                sessions.append(("sprint", sprint))

            for kind, candidates in sessions:
                if len(candidates) > 1:
                    raise ValueError(f"Ambiguous {kind} session for event {race['id']}")
                session = candidates[0] if candidates else None
                observations = observations_for_session(
                    race["id"], session, cache, offline,
                ) if session else []
                directory = race_data_path(race, kind)
                if observations:
                    weather[directory] = observations
                rainfall = [row["rainfall"] for row in observations if row["rainfall"] is not None]
                coverage.append({
                    "event_id": race["id"], "season": season, "round": race["round"], "session": kind,
                    "race_directory": directory.as_posix(), "weather_rows": len(observations),
                    "rainfall_samples": len(rainfall), "rain_observed": int(any(rainfall)) if rainfall else "",
                    "openf1_session_key": session["session_key"] if session else "",
                })
    return weather, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Pinned F1DB archive path. Defaults to the cache.")
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache/openf1")
    parser.add_argument("--offline", action="store_true", help="Use cached OpenF1 inputs only")
    parser.add_argument("--season", type=int, help="Build or update only this season")
    parser.add_argument("--round", type=int, help="Build or update only this round within --season")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    args = parser.parse_args()

    args.cache.mkdir(parents=True, exist_ok=True)
    archive_path = args.archive or ROOT / ".cache/source-audit/f1db.csv.zip"
    if args.archive is None and not archive_path.exists():
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        cached_download(ARCHIVE_URL, archive_path, args.offline)
    if hashlib.sha256(archive_path.read_bytes()).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("F1DB archive checksum differs from the pinned release")
    with ZipFile(archive_path) as archive:
        events = select_races(completed_races(archive), parser, args.season, args.round)
    weather, coverage = build_weather(events, args.cache, args.offline)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output_dir) as staging:
        stage = Path(staging)
        fields = ("event_id", "observed_at_utc", *WEATHER_FIELDS)
        for directory, rows in weather.items():
            target = stage / directory
            target.mkdir(parents=True)
            write_table(target / "weather.csv", fields, rows)
        filename = "weather_coverage.csv"
        write_race_coverage(args.output_dir / filename, stage / filename, COVERAGE_FIELDS, coverage)
        publish_race_tables(args.output_dir, stage, filename, coverage, {"weather.csv": "weather_rows"})

    event_counts = Counter(row["session"] for row in coverage if row["weather_rows"])
    print(f"Built {sum(map(len, weather.values())):,} observations across "
          f"{event_counts['race']} Grands Prix and {event_counts['sprint']} Sprints.")


if __name__ == "__main__":
    main()
