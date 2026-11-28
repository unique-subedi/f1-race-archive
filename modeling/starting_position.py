"""Estimate the next qualifying order using prior weekends' pace."""

from collections import defaultdict, deque
from functools import lru_cache
from statistics import median

import numpy as np

from .performance_dynamics import race_dynamics

EXPECTED_GRID_FILE = "race_rank_expected_grid.csv"
EXPECTED_GRID_FIELDS = ("x_expected_grid_percentile", "x_front_row_probability", "x_front_row_circuit_advantage")
QUALIFYING_FIELDS = ("x_car_qualifying_pace", "x_driver_qualifying_vs_car", "x_car_circuit_qualifying_adjustment")


@lru_cache(maxsize=12)
def qualifying_noise(field_size):
    return np.random.default_rng(2026).standard_normal((1024, field_size))


def expected_order(pace, scale):
    simulated = pace + scale * qualifying_noise(len(pace))
    order = np.argsort(-simulated, axis=1)
    ranks = np.empty_like(order)
    np.put_along_axis(ranks, order, np.arange(len(pace))[None, :], axis=1)
    return 1 - ranks.mean(axis=0) / max(1, len(pace) - 1), (ranks < 2).mean(axis=0)


def expected_grid_rows(rounds, pace_rows, layouts):
    inputs = {(row["event_id"], row["driver_id"]): sum(row[name] for name in QUALIFYING_FIELDS)
              for row in pace_rows}
    errors = deque(maxlen=500)
    winner_qualifying = deque(maxlen=120)
    circuit_winners = defaultdict(lambda: deque(maxlen=12))
    previous_forecast = {}

    for race in rounds:
        observed = race.after
        starters = {row["driver_id"]: row for row in observed.starters}
        actual = race_dynamics(starters, {})
        differences = [values[0] - previous_forecast[driver]
                       for team in actual.values() for driver, values in team.items()
                       if driver in previous_forecast and values[0] is not None]
        if len(differences) >= 8:
            center = median(differences)
            errors.extend(abs(value - center) for value in differences)

        winner_rank = observed.starters[0]["qualifying_rank"]
        if winner_rank:
            front_row = int(winner_rank) <= 2
            winner_qualifying.append(front_row)
            layout = layouts.get(observed.event_id)
            if layout is not None:
                circuit_winners[layout.id].append(front_row)

        scale = min(2.5, max(0.25, 1.4826 * median(errors))) if len(errors) >= 40 else 0.65
        target = race.target.event_id
        layout = layouts.get(target)
        field_rate = (sum(winner_qualifying) + 3) / (len(winner_qualifying) + 5)
        record = circuit_winners[layout.id] if layout is not None else ()
        circuit_rate = (sum(record) + 4 * field_rate) / (len(record) + 4)
        # Draw with a fixed driver order so changing the input row order does
        # not change which driver receives a particular simulation draw.
        drivers = sorted(race.ids)
        previous_forecast = {driver: inputs[target, driver] for driver in drivers}
        percentile, front_row = expected_order(np.array(list(previous_forecast.values())), scale)
        for driver, rank, chance in zip(drivers, percentile, front_row):
            yield {
                "event_id": target,
                "driver_id": driver,
                "x_expected_grid_percentile": rank,
                "x_front_row_probability": chance,
                "x_front_row_circuit_advantage": chance * (circuit_rate - field_rate),
            }
