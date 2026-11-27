"""Generate the findings report from the published CSVs."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

from driver_vs_constructor import findings_lines, season_scores

ROOT = Path(__file__).resolve().parents[1]
FIRST_SEASON = 2000
LAST_SEASON = 2025
NO_START = {"", "DNS", "DNQ", "DNPQ", "DNP"}


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def rate(count, total):
    return f"{count / total:.1%}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "FINDINGS.md")
    args = parser.parse_args()

    rows = read_rows(args.data_dir / "grand_prix_results.csv")
    sessions = read_rows(args.data_dir / "qualifying_sessions.csv")
    sprints = read_rows(args.data_dir / "sprint_results.csv")
    events = {row["event_id"]: row for row in rows}
    latest = max(events.values(), key=lambda row: row["race_date"])
    quali = [row for row in rows if row["qualifying_result"]]
    races = [row for row in rows if row["race_result"]]
    best_laps = sum(bool(row["qualifying_best_lap_ms"]) for row in quali)

    modern = [
        row for row in rows if FIRST_SEASON <= int(row["season"]) <= LAST_SEASON
    ]
    starts = defaultdict(list)
    knockout = defaultdict(list)
    for row in modern:
        if row["grid_rank"] and row["race_result"] not in NO_START:
            starts[int(row["grid_rank"])].append(row)
        if (int(row["season"]) >= 2006 and row["qualifying_format"] == "KNOCKOUT"
                and row["qualifying_rank"] and row["qualifying_best_lap_ms"]):
            knockout[row["event_id"]].append(row)

    comparisons = []
    for event in knockout.values():
        first = next((row for row in event if row["qualifying_rank"] == "1"), None)
        if first is None:
            continue
        quickest = min(event, key=lambda row: int(row["qualifying_best_lap_ms"]))
        difference = int(first["qualifying_best_lap_ms"]) - int(quickest["qualifying_best_lap_ms"])
        comparisons.append((difference, first, quickest))
    quicker = [item for item in comparisons if item[0] > 0]
    difference, first, quickest = max(quicker, key=lambda item: item[1]["race_date"])

    runners_up = [row for row in modern if row["race_rank"] == "2"]
    timed = [row for row in runners_up if row["gap_to_winner_ms"]]
    margins = [int(row["gap_to_winner_ms"]) for row in timed]
    closest = min(timed, key=lambda row: int(row["gap_to_winner_ms"]))
    close_winner = next(
        row for row in modern
        if row["event_id"] == closest["event_id"] and row["race_rank"] == "1"
    )

    lines = [
        "# First findings",
        "",
        f"The snapshot covers **{len(events):,} championship Grands Prix**, from 1950 through "
        f"the {latest['season']} {latest['grand_prix']}. It contains {len(races):,} Grand Prix "
        f"race result rows and {len(quali):,} main qualifying result rows. A single-lap best "
        f"is available on {best_laps:,} of the qualifying rows ({rate(best_laps, len(quali))}).",
        "",
        f"The additional CSVs contain {len(sessions):,} qualifying session result rows and "
        f"{len(sprints):,} sprint race result rows.",
        "",
        f"The grid, qualifying and winning-margin comparisons use complete seasons through {LAST_SEASON}.",
        "",
        "## Starting position and race results",
        "",
        "| Grid | Starts | Wins | Win rate | Podiums | Podium rate |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for rank in range(1, 11):
        entries = starts[rank]
        wins = sum(row["race_rank"] == "1" for row in entries)
        podiums = sum(row["race_rank"] in {"1", "2", "3"} for row in entries)
        lines.append(
            f"| {rank} | {len(entries)} | {wins} | {rate(wins, len(entries))} "
            f"| {podiums} | {rate(podiums, len(entries))} |"
        )
    lines.extend([
        "",
        f"The table uses numeric starting-grid positions in {FIRST_SEASON}–{LAST_SEASON}. "
        "Non-starters and pit-lane starts are excluded. Retirements and disqualifications after "
        "starting count in the denominator.",
        "",
        "### How often did the driver starting first win at each circuit?",
        "",
        "| Circuit | Wins from first | Starts from first | Win rate |",
        "| --- | ---: | ---: | ---: |",
    ])
    for circuit in ("monaco", "monza", "interlagos", "spa-francorchamps", "silverstone"):
        entries = [row for row in starts[1] if row["circuit_id"] == circuit]
        wins = sum(row["race_rank"] == "1" for row in entries)
        lines.append(
            f"| {entries[0]['circuit']} | {wins} | {len(entries)} | {rate(wins, len(entries))} |"
        )
    lines.extend([
        "",
        "These are historical rates from selected circuits. They also reflect which drivers "
        "and teams started first, plus race conditions and retirements.",
        "",
        "## The quickest qualifying lap sometimes came from someone other than P1",
        "",
        f"Across {len(comparisons)} knockout qualifying events from 2006–{LAST_SEASON}, "
        f"another classified driver set a strictly faster lap than P1 in {len(quicker)} "
        f"events ({rate(len(quicker), len(comparisons))}). The comparison uses each driver's "
        "quickest recorded time across Q1, Q2 and Q3. Each driver's qualifying rank comes "
        "from the session classification.",
        "",
        f"At the {first['season']} {first['grand_prix']}, {quickest['driver']} qualified "
        f"P{quickest['qualifying_rank']} and set a lap {difference / 1000:.3f} seconds "
        f"quicker than P1 qualifier {first['driver']}'s best.",
        "",
        "## How close was the race for the win?",
        "",
        f"Of {len(timed)} races with a timed runner-up in {FIRST_SEASON}–{LAST_SEASON}, "
        f"{sum(margin < 1000 for margin in margins)} had a winning margin under one second. "
        f"The median margin was {median(margins) / 1000:.3f} seconds. The smallest was "
        f"{int(closest['gap_to_winner_ms']) / 1000:.3f} seconds at the {closest['season']} "
        f"{closest['grand_prix']}, where {close_winner['driver']} beat {closest['driver']}.",
    ])
    lines.extend(["", *findings_lines(season_scores(rows), LAST_SEASON, latest)])
    lines.extend([
        "",
        "## Champions and race-time dominance",
        "",
        "See the [championship analysis](CHAMPIONS.md) for early-career percentiles, "
        "timing replays of the title races, and season and career dominance rankings.",
        "",
        "Regenerate this report with `python3 scripts/analyze.py`.",
    ])
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
