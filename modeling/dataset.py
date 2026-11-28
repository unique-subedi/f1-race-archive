"""Read the cutoff snapshots and attach prior driver feature histories."""

import csv
from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

import numpy as np

HISTORY_LENGTH = 6
FEATURE_PREFIX = "x_"
FEATURES_FILE = "race_rank_features.csv"
RESULTS_FILE = "race_rank_results.csv"
TRAIN_RACES = 120


@dataclass
class Race:
    event_id: str
    after_event_id: str
    season: int
    round: int
    name: str
    circuit: str
    drivers: list
    teams: list
    outcome: list
    history: np.ndarray

    @property
    def inputs(self):
        return self.history[:, -1, :]

    @property
    def full_field(self):
        return set(self.drivers) == set(self.outcome)


def load_dataset(root: Path):
    classified = defaultdict(list)
    with (root / RESULTS_FILE).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            classified[row["event_id"]].append((int(row["rank"]), row["driver_id"]))
    outcomes = {}
    for event, results in classified.items():
        ordered = sorted(results)
        drivers = [driver for _, driver in ordered]
        if len(set(drivers)) != len(drivers) or any(rank != i for i, (rank, _) in enumerate(ordered, 1)):
            raise ValueError(f"Result ranks must form a unique finishing order for event {event}")
        outcomes[event] = drivers

    past = deque(maxlen=HISTORY_LENGTH - 1)
    races = []
    with (root / FEATURES_FILE).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        features = [name for name in reader.fieldnames if name.startswith(FEATURE_PREFIX)]
        for event, group in groupby(reader, key=lambda row: row["event_id"]):
            rows = list(group)
            source = rows[0]
            drivers = [row["driver_id"] for row in rows]
            current = {row["driver_id"]: [float(row[key]) for key in features] for row in rows}
            if len(current) != len(drivers):
                raise ValueError(f"Repeated forecast driver for event {event}")
            steps = [*past, current]
            history = np.zeros((len(drivers), HISTORY_LENGTH, len(features) + 1), dtype=np.float32)
            offset = HISTORY_LENGTH - len(steps)
            for step, snapshot in enumerate(steps, start=offset):
                for i, driver in enumerate(drivers):
                    if driver in snapshot:
                        history[i, step, :-1] = snapshot[driver]
                        history[i, step, -1] = 1
            races.append(Race(event, source["issued_after_event_id"], int(source["season"]),
                              int(source["round"]), source["grand_prix"], source["circuit_id"],
                              drivers, [row["team_id"] for row in rows], outcomes.get(event, []), history))
            past.append(current)

    ids = [int(race.event_id) for race in races]
    if ids != sorted(set(ids)):
        raise ValueError("Forecast snapshots must appear once, in chronological event order")
    for previous, current in zip(races, races[1:]):
        if current.after_event_id != previous.event_id:
            raise ValueError(f"Missing preceding weekend for event {current.event_id}")
    if any(not race.outcome for race in races[:-1]):
        raise ValueError("Only the last snapshot may be waiting on race results")
    return races


def training_window(races, index, size=TRAIN_RACES):
    if index < size:
        raise ValueError(f"The selected forecast needs at least {size} earlier races")
    training = races[index - size:index]
    if any(not race.outcome for race in training):
        raise ValueError("A training race has no observed results")
    return training


def matched_ranks(race):
    places = {driver: i for i, driver in enumerate(race.outcome, start=1)}
    return np.array([places.get(driver, 0) for driver in race.drivers])
