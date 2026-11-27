"""Measure first wins and titles on a calendar-adjusted scale."""

import argparse
from collections import Counter, defaultdict
from fractions import Fraction
from math import sqrt
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from analyze import read_rows
from build_data import ROOT, load_rows, write_table

LAST_SEASON = 2026
LAST_COHORT_SEASON = 2025
# The pinned archive ends at Las Vegas. The official calendar includes Qatar and Abu Dhabi.
PARTIAL_SEASON_CALENDAR = {2026: 23}
FIRST_DEBUT_SEASON = 1980
LAST_DEBUT_SEASON = 2015
ARCHIVE = ROOT / ".cache/source-audit/f1db.csv.zip"
OUTPUT = ROOT / "analysis/champions"


def race_rank(row):
    rank = row["race_rank"]
    return int(rank) if rank.isdigit() else float("inf")


def started(row):
    result = row["race_result"]
    return (
        result.isdigit()
        or result in {"DNF", "NC"}
        or (result == "DSQ" and (bool(row["laps_completed"]) or row["grid_rank"].isdigit()))
    )


def load_history(archive, results):
    with ZipFile(archive) as source:
        events = {
            row["id"]: row for row in load_rows(source, "races")
            if int(row["year"]) <= LAST_SEASON and row["grandPrixId"] != "indianapolis"
        }
        titles = defaultdict(list)
        for row in load_rows(source, "seasons-driver-standings"):
            year = int(row["year"])
            if year <= LAST_SEASON and row["championshipWon"] == "true":
                titles[row["driverId"]].append(year)

    starts = defaultdict(dict)
    qualifying = defaultdict(dict)
    for row in read_rows(results):
        if row["event_id"] not in events:
            continue
        event, driver, team = (row[field] for field in ("event_id", "driver_id", "team_id"))
        if row["qualifying_rank"].isdigit():
            ranks = qualifying[event, team]
            ranks[driver] = min(ranks.get(driver, float("inf")), int(row["qualifying_rank"]))
        if started(row):
            previous = starts[driver].get(event)
            if previous is None or race_rank(row) < race_rank(previous):
                starts[driver][event] = row
    return events, titles, starts, qualifying


def build_results(events, titles, starts, qualifying):
    calendar = Counter(int(row["year"]) for row in events.values())
    for year, race_count in PARTIAL_SEASON_CALENDAR.items():
        if year in calendar:
            calendar[year] = race_count
    clinches = {
        int(row["year"]): int(row["round"]) for row in events.values()
        if row["driversChampionshipDecider"] == "true"
    }
    champions = []
    cohorts = {True: Counter(), False: Counter()}

    def weekend(row):
        return int(row["season"]), int(row["round"])

    for driver, by_event in starts.items():
        rows = sorted(by_event.values(), key=weekend)
        debut = int(rows[0]["season"])
        exposure = Fraction(0)
        cohort_exposure = Fraction(0)
        first_win = None
        title_exposure = None
        early = []
        first_title = min(titles[driver]) if driver in titles else None
        for row in rows:
            year, round_number = weekend(row)
            exposure += Fraction(1, calendar[year])
            if race_rank(row) == 1 and first_win is None:
                first_win = exposure
            if first_title is not None and (year, round_number) <= (first_title, clinches[first_title]):
                title_exposure = exposure
            if year <= LAST_COHORT_SEASON:
                cohort_exposure = exposure
                if exposure <= 1:
                    early.append(row)

        if first_title is not None:
            if first_win is None or title_exposure is None:
                raise ValueError(f"Missing win or title milestone for {driver}")
            champions.append({
                "driver": rows[0]["driver"],
                "debut_season": debut,
                "first_title_season": first_title,
                "titles_through_2026": len(titles[driver]),
                "season_equivalents_to_first_win": first_win,
                "season_equivalents_to_first_title_clinch": title_exposure,
            })

        if not (FIRST_DEBUT_SEASON <= debut <= LAST_DEBUT_SEASON and cohort_exposure >= 1):
            continue
        group = cohorts[first_title is not None and first_title <= LAST_COHORT_SEASON]
        group["drivers"] += 1
        group["early_winners"] += any(race_rank(row) == 1 for row in early)
        group["early_podium_finishers"] += any(race_rank(row) <= 3 for row in early)
        pairs = []
        for row in early:
            ranks = qualifying[row["event_id"], row["team_id"]]
            if len(ranks) == 2 and driver in ranks and row["qualifying_rank"].isdigit():
                teammate = next(other for other in ranks if other != driver)
                if ranks[driver] != ranks[teammate]:
                    pairs.append(ranks[driver] < ranks[teammate])
        if len(pairs) >= 10:
            group["drivers_with_at_least_10_qualifying_pairs"] += 1
            group["drivers_ahead_in_majority"] += 2 * sum(pairs) > len(pairs)

    if len(champions) != len(titles):
        raise ValueError("At least one champion is missing from the race archive")
    return sorted(champions, key=lambda row: row["first_title_season"]), cohorts


def percentile(value, sample):
    slower = sum(other > value for other in sample)
    ties = sample.count(value) - 1
    return 100 * (slower + ties / 2) / (len(sample) - 1)


def correlation(first, second):
    first_mean, second_mean = mean(first), mean(second)
    first_centered = [value - first_mean for value in first]
    second_centered = [value - second_mean for value in second]
    return sum(x * y for x, y in zip(first_centered, second_centered)) / sqrt(
        sum(x * x for x in first_centered) * sum(y * y for y in second_centered)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--results", type=Path, default=ROOT / "data/grand_prix_results.csv")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()

    champions, cohorts = build_results(*load_history(args.archive, args.results))
    win_key = "season_equivalents_to_first_win"
    title_key = "season_equivalents_to_first_title_clinch"
    wins = [row[win_key] for row in champions]
    titles = [row[title_key] for row in champions]
    win_percentiles = [percentile(value, wins) for value in wins]
    title_percentiles = [percentile(value, titles) for value in titles]
    for row, win_rank, title_rank in zip(champions, win_percentiles, title_percentiles):
        row[win_key] = f"{float(row[win_key]):.6f}"
        row[title_key] = f"{float(row[title_key]):.6f}"
        row["first_win_pace_percentile"] = f"{win_rank:.6f}"
        row["first_title_pace_percentile"] = f"{title_rank:.6f}"

    args.output_dir.mkdir(parents=True, exist_ok=True)
    fields = (
        "driver", "debut_season", "first_title_season", "titles_through_2026",
        win_key, "first_win_pace_percentile", title_key, "first_title_pace_percentile",
    )
    write_table(args.output_dir / "championship-milestone-percentiles.csv", fields, champions)
    groups = [
        {"group": label, **cohorts[won]}
        for won, label in ((True, "champion"), (False, "no_title_through_2025"))
    ]
    write_table(args.output_dir / "early-career-cohorts.csv", list(groups[0]), groups)
    print(f"First-win vs. first-title Spearman correlation: {correlation(win_percentiles, title_percentiles):.6f}")


if __name__ == "__main__":
    main()
