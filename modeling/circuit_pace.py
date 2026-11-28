"""Build cutoff-safe car, driver and circuit features for both race objectives."""

import csv
from collections import defaultdict, deque
from dataclasses import dataclass
from math import exp, exp2, log
from statistics import mean

from .performance_dynamics import race_dynamics, values_mean

CIRCUIT_LAYOUT_FILE = "grand_prix_circuits.csv"
CIRCUIT_PACE_FILE = "race_rank_circuit_pace.csv"
CIRCUIT_PACE_WINNER = "circuit-pace-winner"
CIRCUIT_PACE_PAIRWISE = "circuit-pace-pairwise"
CIRCUIT_PACE_TREE_WINNER = "circuit-pace-xgboost-winner"
CIRCUIT_PACE_TEAM_WINNER = "circuit-pace-team-winner"
CIRCUIT_PACE_LINEAR_MODELS = (CIRCUIT_PACE_WINNER, CIRCUIT_PACE_PAIRWISE)
CIRCUIT_PACE_MODELS = (*CIRCUIT_PACE_LINEAR_MODELS, CIRCUIT_PACE_TREE_WINNER, CIRCUIT_PACE_TEAM_WINNER)
CIRCUIT_PACE_FIELDS = (
    "x_car_qualifying_pace", "x_car_clean_lap_pace", "x_car_classified_finish", "x_car_classification_rate",
    "x_driver_qualifying_vs_car", "x_driver_clean_lap_vs_car", "x_driver_classified_finish_vs_car",
    "x_car_circuit_qualifying_adjustment", "x_car_circuit_race_adjustment",
)

CAR_FORM = ((0, 3, 0, 1), (3, 3, 0, 1), (1, 3, 0.5, 1), (2, 10, 0.9, 2))
DRIVER_FORM = ((0, 12, 0, 3), (3, 12, 0, 3), (1, 12, 0, 3))
PACE_COLUMNS = (0, 3)


@dataclass(frozen=True)
class Layout:
    id: str
    length_km: float
    turns: int
    circuit_type: str


def load_layouts(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            row["event_id"]: Layout(row["layout_id"], float(row["length_km"]), int(row["turns"]), row["circuit_type"])
            for row in csv.DictReader(handle)
            if row["layout_id"] and row["length_km"] and row["turns"] and float(row["length_km"]) > 0
        }


def track_similarity(first, second):
    layout_a, speed_a = first
    layout_b, speed_b = second
    if layout_a.id == layout_b.id:
        return 1.0
    distance = (log(layout_a.length_km / layout_b.length_km) / 0.25) ** 2
    distance += ((layout_a.turns / layout_a.length_km - layout_b.turns / layout_b.length_km) / 1.25) ** 2
    distance += 2 * (layout_a.circuit_type != layout_b.circuit_type)
    if speed_a is not None and speed_b is not None:
        distance += ((speed_a - speed_b) / 25) ** 2
    return exp(-distance / 2)


def recent_form(history, cutoff, season, column, half_life, prior, prior_weight, season_weight=1):
    total, weight = prior * prior_weight, prior_weight
    for event, year, measurements in history:
        value = measurements[column]
        if value is not None:
            decay = exp2(-(cutoff - event) / half_life)
            if year != season:
                decay *= season_weight
            total += value * decay
            weight += decay
    return total / weight


def circuit_adjustments(history, target, cutoff, season):
    if target is None:
        return 0.0, 0.0
    totals, weights = [0.0, 0.0], [2.0, 2.0]
    for event, year, track, residuals in history:
        weight = exp2(-(cutoff - event) / 24) * track_similarity(target, track)
        if year != season:
            weight *= 0.5
        for column, value in enumerate(residuals):
            if value is not None:
                totals[column] += weight * value
                weights[column] += weight
    return tuple(total / weight for total, weight in zip(totals, weights))


def circuit_pace_rows(rounds, lap_pace, layouts):
    cars = defaultdict(lambda: deque(maxlen=40))
    drivers = defaultdict(lambda: deque(maxlen=40))
    circuit_form = defaultdict(lambda: deque(maxlen=60))
    speeds = defaultdict(lambda: deque(maxlen=3))

    def profile(event_id):
        layout = layouts.get(event_id)
        return (layout, values_mean(speeds[layout.id])) if layout else None

    for forecast in rounds:
        observed, target = forecast.after, forecast.target
        cutoff = int(observed.event_id)
        previous_track = profile(observed.event_id)
        starters = {row["driver_id"]: row for row in observed.starters}
        for team, measures in race_dynamics(starters, lap_pace.get(observed.event_id, {})).items():
            averages = tuple(values_mean(column) for column in zip(*measures.values()))
            if previous_track:
                residuals = tuple(
                    averages[column] - recent_form(cars[team], cutoff - 1, observed.year, column, 3, 0, 1, 0.5)
                    if averages[column] is not None else None for column in PACE_COLUMNS
                )
                circuit_form[team].append((cutoff, observed.year, previous_track, residuals))
            cars[team].append((cutoff, observed.year, averages))
            for driver, values in measures.items():
                residuals = tuple(value - reference if value is not None and reference is not None else None
                                  for value, reference in zip(values, averages))
                drivers[driver].append((cutoff, observed.year, residuals))

        if previous_track:
            layout, _ = previous_track
            fastest = min((int(row["qualifying_best_lap_ms"]) for row in starters.values()
                           if row["qualifying_best_lap_ms"] and int(row["qualifying_best_lap_ms"]) > 0), default=0)
            if fastest:
                speed = layout.length_km * 3_600_000 / fastest
                if 120 <= speed <= 280:
                    speeds[layout.id].append(speed)

        target_track = profile(target.event_id)
        team_form = {
            team: (
                tuple(recent_form(cars[team], cutoff, target.year, *params, season_weight=0.5) for params in CAR_FORM),
                circuit_adjustments(circuit_form[team], target_track, cutoff, target.year),
            )
            for team in {entry["team_id"] for entry in forecast.entrants}
        }
        for entry in forecast.entrants:
            driver = entry["driver_id"]
            car_values, track_values = team_form[entry["team_id"]]
            driver_values = tuple(recent_form(drivers[driver], cutoff, target.year, *params) for params in DRIVER_FORM)
            yield {
                "event_id": target.event_id,
                "driver_id": driver,
                **dict(zip(CIRCUIT_PACE_FIELDS, (*car_values, *driver_values, *track_values))),
            }
