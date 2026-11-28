"""Estimate how past race pace changed when a car followed another closely."""

import csv
from bisect import bisect_left
from collections import defaultdict, deque
from statistics import mean, median

from .circuit_pace import recent_form

TRAFFIC_PACE_FILE = "race_rank_traffic_pace.csv"
TRAFFIC_PACE_FIELDS = ("x_car_traffic_pace_loss", "x_driver_traffic_pace_loss_vs_car")


def lap_observations(directory, credited):
    laps = defaultdict(dict)
    with (directory / "laps.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            driver, lap = row["driver_id"], int(row["lap_number"])
            if lap <= credited.get(driver, 0):
                laps[driver][lap] = int(row["lap_time_ms"]), int(row["position"] or 0)
    return laps


def pit_history(directory):
    stops = defaultdict(list)
    with (directory / "pit_stops.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["lap_number"]:
                stops[row["driver_id"]].append(int(row["lap_number"]))
    with (directory / "drivers.csv").open(encoding="utf-8", newline="") as handle:
        return {row["driver_id"]: sorted(stops[row["driver_id"]]) for row in csv.DictReader(handle)
                if row["reported_pit_stops"]
                and len(stops[row["driver_id"]]) == int(row["reported_pit_stops"])}


def crossing_gaps(laps, pit_zones):
    crossings = []
    for driver, records in laps.items():
        elapsed = 0
        previous_lap = 0
        # One missing lap invalidates later elapsed times for this driver.
        for lap, (duration, position) in sorted(records.items()):
            if lap != 1 + previous_lap or duration <= 0:
                break
            elapsed += duration
            crossings.append((elapsed, driver, lap, position))
            previous_lap = lap
    gaps = {}
    crossings.sort()
    for first, second in zip(crossings, crossings[1:]):
        time_a, driver_a, lap_a, position_a = first
        time_b, driver_b, lap_b, position_b = second
        if driver_a == driver_b or driver_a not in pit_zones or lap_a in pit_zones[driver_a]:
            continue
        if lap_a == lap_b and position_a and position_b and position_a != position_b - 1:
            continue
        if time_b > time_a:
            gaps[driver_b, lap_b] = time_b - time_a
    return gaps


def race_traffic_losses(race, directory):
    credited = {row["driver_id"]: int(row["laps_completed"] or 0) for row in race.starters
                if row["race_result"] != "DSQ"}
    laps = lap_observations(directory, credited)
    stops = pit_history(directory)
    pit_zones = {driver: {lap + offset for lap in visits for offset in (-1, 0, 1)}
                 for driver, visits in stops.items()}
    gaps = crossing_gaps(laps, pit_zones)
    by_lap = defaultdict(list)
    for driver, records in laps.items():
        if driver in pit_zones:
            for lap, (duration, _) in records.items():
                if lap > 1 and duration > 0 and lap not in pit_zones[driver]:
                    by_lap[lap].append((driver, duration))
    references = {lap: median(time for _, time in records) for lap, records in by_lap.items() if len(records) >= 8}
    if not references:
        return {}
    slow_lap = 1.12 * median(references.values())
    race_distance = max(credited.values())
    comparisons = defaultdict(lambda: defaultdict(lambda: ([], [])))
    for lap, reference in references.items():
        if reference > slow_lap:
            continue
        for driver, duration in by_lap[lap]:
            gap = gaps.get((driver, lap - 1))
            if gap is None or 1500 < gap < 3000 or not 0.93 * reference <= duration <= 1.07 * reference:
                continue
            pit_index = bisect_left(stops[driver], lap)
            stint_laps = lap - (stops[driver][pit_index - 1] if pit_index else 0)
            bucket = ((lap - 1) * 3 // race_distance, (stint_laps - 1) // 8)
            comparisons[driver][bucket][int(gap >= 3000)].append(100 * (duration - reference) / reference)
    losses = {}
    for driver, buckets in comparisons.items():
        differences = [median(close) - median(clear) for close, clear in buckets.values()
                       if len(close) >= 2 and len(clear) >= 2]
        if differences:
            losses[driver] = median(differences)
    return losses


def traffic_pace_rows(data, rounds):
    coverage = data / "lap_coverage.csv"
    directories = {}
    if coverage.is_file():
        with coverage.open(encoding="utf-8", newline="") as handle:
            directories = {row["event_id"]: data / row["race_directory"] for row in csv.DictReader(handle)
                           if row["session"] == "race" and row["lap_rows"] != "0" and row["pit_stop_rows"] != "0"
                           and row["pit_stop_source"]}
    cars = defaultdict(lambda: deque(maxlen=40))
    drivers = defaultdict(lambda: deque(maxlen=40))
    for forecast in rounds:
        observed, target = forecast.after, forecast.target
        cutoff = int(observed.event_id)
        directory = directories.get(observed.event_id)
        if directory is not None:
            losses = race_traffic_losses(observed, directory)
            teams = defaultdict(dict)
            for row in observed.starters:
                driver = row["driver_id"]
                if driver in losses:
                    teams[row["team_id"]][driver] = losses[driver]
            for team, measures in teams.items():
                average = mean(measures.values())
                cars[team].append((cutoff, observed.year, (average,)))
                if len(measures) > 1:
                    for driver, loss in measures.items():
                        drivers[driver].append((cutoff, observed.year, (loss - average,)))
        for entry in forecast.entrants:
            team, driver = entry["team_id"], entry["driver_id"]
            yield {
                "event_id": target.event_id,
                "driver_id": driver,
                "x_car_traffic_pace_loss": recent_form(cars[team], cutoff, target.year, 0, 8, 0, 3, 0.5),
                "x_driver_traffic_pace_loss_vs_car": recent_form(drivers[driver], cutoff, target.year, 0, 12, 0, 3),
            }
