"""Prepare season-aware pace, finishing strength and reliability at each cutoff."""

from collections import defaultdict, deque
from math import exp2, log
from statistics import mean, median

from .driver_context import completed_races
from .race_form import percentile

DYNAMICS_FILE = "race_rank_performance_dynamics.csv"
DYNAMICS_FIELDS = (
    "x_constructor_qualifying_gap_short", "x_constructor_qualifying_gap_long",
    "x_constructor_classified_finish_short", "x_constructor_classified_finish_long",
    "x_constructor_classification_short", "x_constructor_classification_long",
    "x_constructor_recent_clean_lap_pace", "x_driver_qualifying_gap_vs_constructor",
    "x_driver_classified_finish_vs_constructor", "x_driver_classification_long",
    "x_constructor_current_season_finish", "x_constructor_target_circuit_finish",
    "x_driver_target_circuit_finish_vs_constructor", "x_recent_field_classification",
)
DYNAMICS_PAIR_MEAN_FIELDS = (
    "x_constructor_classified_finish_long", "x_constructor_classification_long",
    "x_driver_classification_long", "x_recent_field_classification",
)


def values_mean(values):
    present = [value for value in values if value is not None]
    return mean(present) if present else None


def estimate(history, column, cutoff, half_life, prior, prior_weight):
    total, weight = prior * prior_weight, prior_weight
    for event, values in history:
        value = values[column]
        if value is not None:
            decay = exp2(-(cutoff - event) / half_life)
            total += decay * value
            weight += decay
    return total / weight


def race_dynamics(starters, pace):
    lap_times = {driver: int(row["qualifying_best_lap_ms"]) for driver, row in starters.items()
                 if row["qualifying_best_lap_ms"] and int(row["qualifying_best_lap_ms"]) > 0}
    reference = median(lap_times.values()) if lap_times else 1
    at_race = defaultdict(dict)
    for driver, row in starters.items():
        gap = max(-5.0, min(5.0, 100 * log(reference / lap_times[driver]))) if driver in lap_times else None
        finish = percentile(row["race_rank"], len(starters) - 1)
        at_race[row["team_id"]][driver] = (gap, finish, float(finish is not None), pace.get(driver))
    return at_race


def performance_rows(path, rounds, non_starters, lap_pace):
    races = iter(completed_races(path, non_starters))
    observed = next(races, None)
    constructor = defaultdict(lambda: deque(maxlen=40))
    driver = defaultdict(lambda: deque(maxlen=40))
    season = defaultdict(lambda: deque(maxlen=30))
    constructor_circuit = defaultdict(lambda: deque(maxlen=8))
    driver_circuit = defaultdict(lambda: deque(maxlen=8))
    field = deque(maxlen=30)
    for race in rounds:
        target = race.target
        cutoff = int(race.after.event_id)
        while observed is not None and observed[0] <= cutoff:
            event, starters = observed
            first = next(iter(starters.values()))
            circuit, year = first["circuit_id"], int(first["season"])
            for team, rows in race_dynamics(starters, lap_pace.get(str(event), {})).items():
                team_form = tuple(values_mean(column) for column in zip(*rows.values()))
                constructor[team].append((event, team_form))
                season[team, year].append((event, team_form))
                constructor_circuit[team, circuit].append((event, team_form))
                for name, values in rows.items():
                    gap, finish, classified, _ = values
                    deltas = (
                        gap - team_form[0] if gap is not None else None,
                        finish - team_form[1] if finish is not None else None,
                        classified,
                    )
                    driver[name].append((event, deltas))
                    driver_circuit[name, circuit].append((event, deltas))
            field.append((event, (mean(bool(row["race_rank"]) for row in starters.values()),)))
            observed = next(races, None)

        for entrant in race.entrants:
            name, team = entrant["driver_id"], entrant["team_id"]
            team_rows, driver_rows = constructor[team], driver[name]
            long_finish = estimate(team_rows, 1, cutoff, 14, 0.5, 2)
            values = (
                estimate(team_rows, 0, cutoff, 3, 0, 1), estimate(team_rows, 0, cutoff, 14, 0, 2),
                estimate(team_rows, 1, cutoff, 3, 0.5, 1), long_finish,
                estimate(team_rows, 2, cutoff, 3, 0.85, 2), estimate(team_rows, 2, cutoff, 14, 0.85, 3),
                estimate(team_rows, 3, cutoff, 8, 0, 2),
                estimate(driver_rows, 0, cutoff, 9, 0, 3), estimate(driver_rows, 1, cutoff, 9, 0, 3),
                estimate(driver_rows, 2, cutoff, 14, 0.85, 3),
                estimate(season[team, target.year], 1, cutoff, 25, long_finish, 2),
                estimate(constructor_circuit[team, target.circuit], 1, cutoff, 70, long_finish, 3) - long_finish,
                estimate(driver_circuit[name, target.circuit], 1, cutoff, 70, 0, 3),
                estimate(field, 0, cutoff, 8, 0.85, 3),
            )
            yield {"event_id": target.event_id, "driver_id": name, **dict(zip(DYNAMICS_FIELDS, values))}
