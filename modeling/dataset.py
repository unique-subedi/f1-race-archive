"""Read the cutoff snapshots and attach prior driver feature histories."""

import csv
from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

import numpy as np

from .matchups import DEFAULT_RECENT_MEETINGS, HISTORICAL_PROBABILITY, MATCHUPS_FILE, meeting_fields

HISTORY_LENGTH = 6
FEATURE_PREFIX = "x_"
FINISH_HISTORY_FEATURES = tuple(f"x_finish_position_lag_{lag}" for lag in range(1, 6))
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
    matchups: np.ndarray | None = None

    @property
    def inputs(self):
        return self.history[:, -1, :]

    @property
    def full_field(self):
        return set(self.drivers) == set(self.outcome)


def load_matchups(path, races, meetings=DEFAULT_RECENT_MEETINGS):
    if meetings < 1:
        raise ValueError("The head-to-head window must contain at least one meeting")
    _, result_fields = meeting_fields(meetings)
    by_event = {race.event_id: race for race in races}
    loaded = set()
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(result_fields).issubset(reader.fieldnames or ()):
            raise ValueError(f"{path} does not cover {meetings} meetings. Regenerate it with "
                             f"scripts/prepare_ranking_data.py --max-head-to-head-meetings {meetings}.")
        for event, rows in groupby(reader, key=lambda row: row["event_id"]):
            race = by_event[event]
            index = {driver: i for i, driver in enumerate(race.drivers)}
            size = len(index)
            values = np.zeros((size, size, meetings + 1))
            seen = set()
            for row in rows:
                i, j = index[row["driver_1_id"]], index[row["driver_2_id"]]
                pair = frozenset((i, j))
                if len(pair) != 2 or pair in seen:
                    raise ValueError(f"Repeated or invalid matchup for event {event}")
                seen.add(pair)
                recent = [2 * int(row[key]) - 1 if row[key] else 0 for key in result_fields]
                historical_edge = 2 * float(row[HISTORICAL_PROBABILITY]) - 1
                values[i, j] = (*recent, historical_edge)
                values[j, i] = -values[i, j]
            if event in loaded or len(seen) != size * (size - 1) // 2:
                raise ValueError(f"Expected one row for each matchup for event {event}")
            loaded.add(event)
            race.matchups = values
    if loaded != by_event.keys():
        raise ValueError("The matchup data must cover every forecast event")


def load_dataset(root: Path, use_finish_history=True, use_matchups=False,
                 head_to_head_meetings=DEFAULT_RECENT_MEETINGS):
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
        features = [name for name in reader.fieldnames
                    if name.startswith(FEATURE_PREFIX) and name not in FINISH_HISTORY_FEATURES]
        finish_features = [name for name in FINISH_HISTORY_FEATURES if use_finish_history and name in reader.fieldnames]
        width = len(features) + 2 * len(finish_features) + 1
        for event, group in groupby(reader, key=lambda row: row["event_id"]):
            rows = list(group)
            source = rows[0]
            drivers = [row["driver_id"] for row in rows]
            current = {}
            for row in rows:
                values = [float(row[key]) for key in features]
                for key in finish_features:
                    position = row[key]
                    values.extend((float(position) if position else 0.0, float(bool(position))))
                current[row["driver_id"]] = values
            if len(current) != len(drivers):
                raise ValueError(f"Repeated forecast driver for event {event}")
            steps = [*past, current]
            history = np.zeros((len(drivers), HISTORY_LENGTH, width), dtype=np.float32)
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
    if use_matchups:
        load_matchups(root / MATCHUPS_FILE, races, head_to_head_meetings)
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
