"""Build short-term changes in prior car and teammate-relative pace."""

from collections import defaultdict, deque

import numpy as np

from .circuit_pace import recent_form
from .performance_dynamics import race_dynamics, values_mean
from .winner_profile import WIN_MOMENTUM_FIELDS

PACE_BUNDLES = {
    "baseline": (),
    "fast-car": (0, 1, 2),
    "both-cars-improving": (3, 4),
    "fast-driver": (5, 6, 7),
    "combined": tuple(range(8)),
}
MOMENTUM_BUNDLES = {
    "win-momentum": tuple(range(8, 8 + len(WIN_MOMENTUM_FIELDS))),
    "win-momentum-and-pace": tuple(range(8 + len(WIN_MOMENTUM_FIELDS))),
}


def fast_minus_slow(history, cutoff, season, column, prior, slow_half_life, season_weight):
    slow = recent_form(history, cutoff, season, column, slow_half_life, prior, 2, season_weight)
    fast = recent_form(history, cutoff, season, column, 1.5, slow, 1, season_weight)
    return fast - slow


def conservative_gains(members, cars, drivers, event, season):
    gains = []
    for column in (0, 3):
        car_form = recent_form(cars, event - 1, season, column, 8, 0, 1, 0.5)
        each_car = [
            values[column] - car_form - recent_form(drivers[driver], event - 1, season, column, 12, 0, 3)
            for driver, values in members.items() if values[column] is not None
        ]
        gains.append(min(each_car) if len(each_car) >= 2 else None)
    return tuple(gains)


def adaptive_pace_inputs(forecasts, completed, lap_pace):
    cars = defaultdict(lambda: deque(maxlen=40))
    drivers = defaultdict(lambda: deque(maxlen=40))
    common = defaultdict(lambda: deque(maxlen=40))
    observed = iter(completed)
    source = next(observed, None)
    for forecast in forecasts:
        cutoff = int(forecast.after_event_id)
        while source is not None and int(source.event_id) <= cutoff:
            event = int(source.event_id)
            starters = {row["driver_id"]: row for row in source.starters}
            for team, members in race_dynamics(starters, lap_pace.get(source.event_id, {})).items():
                team_mean = tuple(values_mean(column) for column in zip(*members.values()))
                common[team].append((event, source.year, conservative_gains(members, cars[team], drivers,
                                                                           event, source.year)))
                cars[team].append((event, source.year, team_mean))
                for driver, values in members.items():
                    residuals = tuple(value - center if value is not None and center is not None else None
                                      for value, center in zip(values, team_mean))
                    drivers[driver].append((event, source.year, residuals))
            source = next(observed, None)

        season = forecast.season
        features = []
        for driver, team in zip(forecast.drivers, forecast.teams):
            car = [fast_minus_slow(cars[team], cutoff, season, column, prior, 8, 0.5)
                   for column, prior in ((0, 0), (3, 0), (1, 0.5))]
            both = [recent_form(common[team], cutoff, season, column, 3, 0, 2, 0.5) for column in (0, 1)]
            individual = [fast_minus_slow(drivers[driver], cutoff, season, column, 0, 12, 1)
                          for column in (0, 3, 1)]
            features.append((*car, *both, *individual))
        yield np.asarray(features, dtype=np.float32)
