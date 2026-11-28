"""Aggregate driver racecraft and reliability over recent completed starts."""

from collections import defaultdict, deque
from statistics import pstdev

from .driver_context import completed_races

RACE_FORM_FILE = "race_rank_race_form.csv"
RECENT_STARTS = 6
RACE_FORM_FIELDS = (
    "x_recent_qualifying_percentile", "x_recent_finish_percentile", "x_qualifying_to_finish_change",
    "x_recent_distance_fraction", "x_finish_percentile_trend", "x_finish_percentile_volatility",
    "x_teammate_race_ahead_rate", "x_teammate_qualifying_ahead_rate",
)


def percentile(rank, width):
    return max(0, 1 - (int(rank) - 1) / max(1, width)) if rank else None


def smoothed_mean(values, prior, prior_count):
    known = [value for value in values if value is not None]
    return (sum(known) + prior * prior_count) / (len(known) + prior_count)


def race_observations(starters):
    qualifying = {driver: int(row["qualifying_rank"]) for driver, row in starters.items() if row["qualifying_rank"]}
    qualifying_width = max(qualifying.values(), default=1) - 1
    race_order = {driver: order for order, driver in enumerate(starters)}
    distance = {driver: int(row["laps_completed"]) for driver, row in starters.items() if row["laps_completed"]}
    race_distance = max(distance.values(), default=0)
    teams = defaultdict(list)
    for driver, row in starters.items():
        teams[row["team_id"]].append(driver)

    for driver, row in starters.items():
        qualified = qualifying.get(driver)
        qualifier = percentile(qualified, qualifying_width)
        finish = percentile(row["race_rank"], len(starters) - 1)
        conversion = finish - qualifier if finish is not None and qualifier is not None else None
        completion = distance[driver] / race_distance if race_distance and driver in distance else None
        teammates = [other for other in teams[row["team_id"]] if other != driver]
        race_pairs = [race_order[driver] < race_order[other] for other in teammates
                      if not row["race_rank"] or row["race_rank"] != starters[other]["race_rank"]]
        quali_pairs = [qualified < qualifying[other] for other in teammates
                       if qualified and other in qualifying and qualified != qualifying[other]]
        race_rate = sum(race_pairs) / len(race_pairs) if race_pairs else None
        quali_rate = sum(quali_pairs) / len(quali_pairs) if quali_pairs else None
        yield driver, (qualifier, finish, conversion, completion, race_rate, quali_rate)


def form_features(history):
    qualifying, finish, conversion, distance, teammate_race, teammate_quali = zip(*history) if history else ((),) * 6
    recent = [value for value in finish[:3] if value is not None]
    earlier = [value for value in finish[3:] if value is not None]
    trend = smoothed_mean(recent, 0.5, 1) - smoothed_mean(earlier, 0.5, 1) if recent and earlier else 0.0
    observed = recent + earlier
    return (smoothed_mean(qualifying, 0.5, 2), smoothed_mean(finish, 0.5, 2), smoothed_mean(conversion, 0, 2),
            smoothed_mean(distance, 0.9, 2), trend, pstdev(observed) if len(observed) > 1 else 0,
            smoothed_mean(teammate_race, 0.5, 2), smoothed_mean(teammate_quali, 0.5, 2))


def race_form_rows(path, rounds, non_starters):
    completed = iter(completed_races(path, non_starters))
    observed = next(completed, None)
    history = defaultdict(lambda: deque(maxlen=RECENT_STARTS))
    for race in rounds:
        while observed is not None and observed[0] <= int(race.after.event_id):
            for driver, inputs in race_observations(observed[1]):
                history[driver].appendleft(inputs)
            observed = next(completed, None)

        for entrant in race.entrants:
            driver = entrant["driver_id"]
            values = form_features(history[driver])
            yield {"event_id": race.target.event_id, "driver_id": driver, **dict(zip(RACE_FORM_FIELDS, values))}
