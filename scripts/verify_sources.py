"""Compare the CSV archive with Jolpica's public dump and results API."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from time import sleep
from unicodedata import normalize as unicode_normalize
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from build_data import ARCHIVE_SHA256, ARCHIVE_URL, ROOT, load_rows

DUMP_URL = "https://api.jolpi.ca/data/dumps/download/delayed/?dump_type=csv"
API = "https://api.jolpi.ca/ergast/f1"
PAGE_SIZE = 100
DRIVER_ALIASES = {
    "birabongse-bhanudej": "Prince Bira",
    "carlos-sainz-jr": "Carlos Sainz",
    "jj-lehto": "Jyrki Järvilehto",
    "yves-giraud-cabantous": "Yves Cabantous",
}
STAGES = {"Q1": "q1_ms", "Q2": "q2_ms", "Q3": "q3_ms",
          "SQ1": "q1_ms", "SQ2": "q2_ms", "SQ3": "q3_ms"}


def cached_download(url, path, offline):
    if path.exists():
        return path.read_bytes()
    if offline:
        raise FileNotFoundError(f"Missing cached input: {path}")

    for attempt in range(3):
        sleep(0.5)
        request = Request(url, headers={"User-Agent": "F1-Race-Archive/1.0"})
        try:
            with urlopen(request, timeout=45) as response:
                contents = response.read()
        except HTTPError as error:
            if attempt == 2 or error.code not in (429, 500, 502, 503, 504):
                raise
            sleep(int(error.headers.get("Retry-After", "5")))
        else:
            path.write_bytes(contents)
            return contents


def api_entries(endpoint, field, cache, offline):
    offset = 0
    total = None
    while total is None or offset < total:
        url = f"{API}/{endpoint}/?limit={PAGE_SIZE}&offset={offset}"
        key = endpoint.replace("/", "-")
        path = cache / f"jolpica-{key}-{offset}.json"
        page = json.loads(cached_download(url, path, offline))["MRData"]
        if int(page["offset"]) != offset:
            raise ValueError(f"Unexpected pagination offset for {endpoint}: {page['offset']}")
        if total is not None and int(page["total"]) != total:
            raise ValueError(f"{endpoint} changed during pagination. Refresh its cached pages.")
        total = int(page["total"])
        races = page["RaceTable"]["Races"]
        count = 0
        for race in races:
            for entry in race[field]:
                count += 1
                yield (race["season"], race["round"]), entry
        if count == 0 and offset < total:
            raise ValueError(f"Missing page at offset {offset} for {endpoint}")
        offset += count


def milliseconds(time):
    if not time:
        return None
    seconds = Decimal(0)
    for component in time.split(":"):
        seconds = seconds * 60 + Decimal(component)
    return int(seconds * 1000)


def normalize(name):
    return "".join(
        char for char in unicode_normalize("NFKD", name.casefold())
        if char.isalnum()
    )


def number(value):
    return str(int(value)) if value.isdecimal() else value


def api_row(row, kind):
    driver = row["Driver"]
    constructor = row["Constructor"]
    qualifying = kind == "qualifying"
    rank_field = "position" if qualifying else "positionText"
    lap_times = [milliseconds(row.get(stage)) for stage in ("Q1", "Q2", "Q3")]
    lap_values = [value for value in lap_times if value is not None]
    return {
        "driver_id": driver["driverId"],
        "name": driver["givenName"] + " " + driver["familyName"],
        "family_name": driver["familyName"],
        "birth": driver.get("dateOfBirth", ""),
        "team": constructor["name"],
        "team_id": constructor["constructorId"],
        "car": number(row["number"]),
        "rank": row.get(rank_field) or "",
        "time_ms": min(lap_values, default=None),
        "elapsed_ms": row.get("Time", {}).get("millis"),
        "laps": row.get("laps", ""),
        "grid": row.get("grid", ""),
        "stage_ms": dict(zip(("q1_ms", "q2_ms", "q3_ms"), lap_times)),
    }


def dump_rows(archive, name):
    with archive.open(f"formula_one_{name}.csv") as member:
        yield from csv.DictReader(io.TextIOWrapper(member, encoding="utf-8"))


def dump_table(archive, name):
    return {row["id"]: row for row in dump_rows(archive, name)}


def dump_driver_identity(entry, memberships, drivers):
    driver = drivers[memberships[entry["team_driver_id"]]["driver_id"]]
    return {
        "driver_id": driver["reference"],
        "name": driver["forename"] + " " + driver["surname"],
        "family_name": driver["surname"],
        "birth": driver["date_of_birth"],
        "car": number(entry["car_number"]),
    }


def read_dump(path):
    groups = {kind: defaultdict(list) for kind in
              ("race", "qualifying", "sprint", "sprint_qualifying")}
    with ZipFile(path) as archive:
        seasons = dump_table(archive, "season")
        rounds = dump_table(archive, "round")
        sessions = dump_table(archive, "session")
        drivers = dump_table(archive, "driver")
        teams = dump_table(archive, "team")
        memberships = dump_table(archive, "teamdriver")
        round_entries = dump_table(archive, "roundentry")
        session_entries = dump_table(archive, "sessionentry")

        qualifying_entries = {
            row["id"] for row in session_entries.values()
            if sessions[row["session_id"]]["type"].startswith(("Q", "SQ"))
        }
        lap_times = {}
        for lap in dump_rows(archive, "lap"):
            entry_id = lap["session_entry_id"]
            if (entry_id in qualifying_entries and lap["time"]
                    and lap["is_entry_fastest_lap"] == "t" and lap["is_deleted"] == "f"):
                time = milliseconds(lap["time"])
                lap_times[entry_id] = min(time, lap_times.get(entry_id, time))

    def identity(entry):
        membership = memberships[entry["team_driver_id"]]
        team = teams[membership["team_id"]]
        return {
            **dump_driver_identity(entry, memberships, drivers),
            "team": team["name"],
            "team_id": team["reference"],
        }

    stages_by_entry = defaultdict(list)
    for row in session_entries.values():
        session = sessions[row["session_id"]]
        if session["is_cancelled"] == "t":
            continue
        session_type = session["type"]
        if row["id"] in qualifying_entries and row["position"]:
            kind = "sprint_qualifying" if session_type.startswith("SQ") else "qualifying"
            stages_by_entry[kind, row["round_entry_id"]].append((session, row))
        if session_type not in ("R", "SR"):
            continue
        entry = round_entries[row["round_entry_id"]]
        race = rounds[session["round_id"]]
        event = seasons[race["season_id"]]["year"], race["number"]
        kind = "race" if session_type == "R" else "sprint"
        groups[kind][event].append({
            **identity(entry),
            "rank": row["position"] if row["is_classified"] == "t" else "",
            "elapsed_ms": milliseconds(row["time"]),
            "laps": row["laps_completed"],
            "grid": row["grid"],
        })

    for (kind, entry_id), stages in stages_by_entry.items():
        entry = round_entries[entry_id]
        race = rounds[entry["round_id"]]
        event = seasons[race["season_id"]]["year"], race["number"]
        # Jolpica's classification uses the driver's last recorded qualifying stage.
        latest = max(stages, key=lambda item: int(item[0]["number"]))[1]
        laps = [lap_times[row["id"]] for _, row in stages if row["id"] in lap_times]
        groups[kind][event].append({
            **identity(entry),
            "rank": latest["position"],
            "time_ms": min(laps, default=None),
            "stage_ms": {
                STAGES[session["type"]]: lap_times[row["id"]]
                for session, row in stages
                if session["type"] in STAGES and row["id"] in lap_times
            },
        })
    return groups


def same_driver(archive_driver, reference):
    names = {
        normalize(archive_driver[key]) for key in ("name", "fullName")
    }
    alias = DRIVER_ALIASES.get(archive_driver["id"])
    if alias:
        names.add(normalize(alias))
    if normalize(reference["name"]) in names:
        return True
    return (
        bool(reference["birth"])
        and reference["birth"] == archive_driver["dateOfBirth"]
        and normalize(reference["family_name"]) == normalize(archive_driver["lastName"])
    )


def match_entries(local, reference, drivers, kind):
    """Match an event's drivers by name or surname and birth date, using car numbers."""
    prefix = "qualifying" if kind.endswith("qualifying") else "race"
    candidates = {
        li: [
            ri for ri, other in enumerate(reference)
            if same_driver(drivers[row["driver_id"]], other)
        ]
        for li, row in enumerate(local)
    }
    exact = {
        li: [ri for ri in choices
             if number(local[li][f"{prefix}_car_number"]) == reference[ri]["car"]]
        for li, choices in candidates.items()
    }
    matches = {}
    used = set()
    for options in (exact, candidates):
        remaining = {li: [ri for ri in choices if ri not in used]
                     for li, choices in options.items() if li not in matches}
        frequencies = Counter(ri for choices in remaining.values() for ri in choices)
        for li, choices in remaining.items():
            if len(choices) == 1 and frequencies[choices[0]] == 1:
                matches[li] = choices[0]
                used.add(choices[0])
    return (
        [(local[li], reference[ri]) for li, ri in matches.items()],
        [row for li, row in enumerate(local) if li not in matches],
        [row for ri, row in enumerate(reference) if ri not in used],
    )


def integer(value):
    return int(value) if value not in (None, "") else None


def winner_time(rows):
    times = {integer(row["elapsed_ms"]) for row in rows if row["rank"] == "1"}
    times.discard(None)
    return next(iter(times)) if len(times) == 1 else None


def load_csv(path, result_field, session=None):
    events = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row[result_field] and (session is None or row["session"] == session):
                events[row["season"], row["round"]].append(row)
    return events


def compare(kind, local, reference, drivers):
    totals = Counter()
    metrics = defaultdict(Counter)
    details = []
    qualifying = kind.endswith("qualifying")
    rank = "qualifying_rank" if qualifying else "race_rank"
    result = "qualifying_result" if qualifying else "race_result"
    for event, entries in sorted(local.items(), key=lambda entry: tuple(map(int, entry[0]))):
        others = reference.get(event, [])
        if not others:
            details.append((*event, kind, "", "Session missing in Jolpica", len(entries), ""))
            continue
        totals["events"] += 1
        totals["archive_entries"] += len(entries)
        totals["reference_entries"] += len(others)
        pairs, left, right = match_entries(entries, others, drivers, kind)
        totals["matched_entries"] += len(pairs)
        winner = winner_time(others) if not qualifying else None
        if not qualifying:
            winners_match = (
                not any(row[rank] == "1" for row in left)
                and not any(row["rank"] == "1" for row in right)
                and any(row[rank] == "1" for row in entries)
                and all((row[rank] == "1") == (other["rank"] == "1") for row, other in pairs)
            )
            metrics["Race winner set"]["checked"] += 1
            metrics["Race winner set"]["agreed"] += winners_match
            if not winners_match:
                details.append((*event, kind, "", "Race winner set",
                                ", ".join(row["driver"] for row in entries if row[rank] == "1"),
                                ", ".join(row["name"] for row in others if row["rank"] == "1")))
        for row in left:
            details.append((*event, kind, row["driver"], "Archive-only entry", row[result], ""))
        for other in right:
            details.append((*event, kind, other["name"], "Reference-only entry", "", other["rank"]))

        for row, other in pairs:
            def check(metric, value, external, include=True):
                if include:
                    metrics[metric]["checked"] += 1
                    if value == external:
                        metrics[metric]["agreed"] += 1
                    else:
                        details.append((*event, kind, row["driver"], metric, value, external))

            check("Numeric rank", row[rank], other["rank"],
                  row[rank].isdecimal() and other["rank"].isdecimal())
            same_team = (normalize(row["team"]) == normalize(other["team"])
                         or normalize(row["team_id"]) == normalize(other["team_id"]))
            check("Constructor label or ID", row["team"], row["team"] if same_team else other["team"])
            if qualifying:
                is_lap_format = row.get("qualifying_format") not in ("AGGREGATE", "FOUR_LAPS")
                check("Best qualifying lap (ms)", integer(row["qualifying_best_lap_ms"]),
                      other["time_ms"], is_lap_format
                      and bool(row["qualifying_best_lap_ms"]) and other["time_ms"] is not None)
                for stage, stage_time in other["stage_ms"].items():
                    check(f"{stage[:2].upper()} time (ms)", integer(row[stage]), stage_time,
                          bool(row[stage]) and stage_time is not None)
                continue

            check("Numeric classification present", row[rank].isdecimal(), other["rank"].isdecimal())
            check("Numeric grid rank", row["grid_rank"], other["grid"],
                  bool(row["grid_rank"]) and other["grid"].isdecimal() and other["grid"] != "0")
            check("Laps completed", row["laps_completed"], other["laps"],
                  bool(row["laps_completed"]) and bool(other["laps"]))
            elapsed = integer(other["elapsed_ms"])
            check("Elapsed finish time (ms)", integer(row["race_elapsed_ms"]), elapsed,
                  row[rank].isdecimal() and other["rank"].isdecimal()
                  and bool(row["race_elapsed_ms"]) and elapsed is not None)
            gap = elapsed - winner if elapsed is not None and winner is not None else None
            check("Gap to classified winner (ms)", integer(row["gap_to_winner_ms"]), gap,
                  row[rank].isdecimal() and other["rank"].isdecimal()
                  and bool(row["gap_to_winner_ms"]) and gap is not None)
    return totals, metrics, details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache" / "source-audit")
    parser.add_argument("--offline", action="store_true", help="Use cached inputs only")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--details", type=Path, help="Write discrepancies to this local CSV")
    args = parser.parse_args()
    cache = args.cache
    cache.mkdir(parents=True, exist_ok=True)
    driver_zip = cached_download(ARCHIVE_URL, cache / "f1db.csv.zip", args.offline)
    if hashlib.sha256(driver_zip).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("F1DB driver metadata archive checksum changed")
    with ZipFile(io.BytesIO(driver_zip)) as archive:
        drivers = {row["id"]: row for row in load_rows(archive, "drivers")}

    dump = cached_download(DUMP_URL, cache / "jolpica.csv.zip", args.offline)
    print(f"Jolpica dump SHA-256 {hashlib.sha256(dump).hexdigest()}")
    reference = read_dump(io.BytesIO(dump))
    main_csv = args.data_dir / "grand_prix_results.csv"
    sprints_csv = args.data_dir / "sprint_results.csv"
    local = {
        "race": load_csv(main_csv, "race_result"),
        "qualifying": load_csv(main_csv, "qualifying_result"),
        "sprint": load_csv(sprints_csv, "race_result"),
        "sprint_qualifying": load_csv(args.data_dir / "qualifying_sessions.csv",
                                     "qualifying_result", "sprint_qualifying"),
    }
    missing_races = local["race"].keys() - reference["race"].keys()
    for kind, endpoint, field, events in (
        ("race", "results", "Results", missing_races),
        ("qualifying", "qualifying", "QualifyingResults", missing_races),
        ("sprint", "sprint", "SprintResults", local["sprint"].keys() - reference["sprint"].keys()),
    ):
        for event in sorted(events):
            for key, entry in api_entries("/".join((*event, endpoint)), field, cache, args.offline):
                reference[kind][key].append(api_row(entry, kind))
    differences = []
    for kind in local:
        totals, metrics, details = compare(kind, local[kind], reference[kind], drivers)
        differences.extend(details)
        print(f"\n{kind.replace('_', ' ').title()} — {totals['events']:,}/{len(local[kind]):,} events")
        print(f"Entry matches: {totals['matched_entries']:,} of {totals['archive_entries']:,} "
              f"archive entries and {totals['reference_entries']:,} reference entries in overlap")
        for label, counts in metrics.items():
            agreed, checked = counts["agreed"], counts["checked"]
            print(f"{label}: {agreed:,}/{checked:,} ({agreed / checked:.2%})")
    if args.details:
        with args.details.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(("season", "round", "session", "driver", "check", "archive", "jolpica"))
            writer.writerows(differences)


if __name__ == "__main__":
    main()
