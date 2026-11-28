"""Read the cutoff snapshots and attach prior driver feature histories."""

import csv
from collections import defaultdict, deque
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

import numpy as np

from .circuit_pace import CIRCUIT_PACE_FIELDS, CIRCUIT_PACE_FILE
from .constructor_history import add_constructor_matchups, load_constructor_history
from .driver_context import DRIVER_CONTEXT_FIELDS, DRIVER_CONTEXT_FILE
from .matchups import (CONTEXT_FIELDS, DEFAULT_RECENT_MEETINGS, HISTORICAL_PROBABILITY, MATCHUPS_FILE,
                       matchup_context, meeting_fields)
from .performance_dynamics import DYNAMICS_FIELDS, DYNAMICS_FILE, DYNAMICS_PAIR_MEAN_FIELDS
from .race_form import RACE_FORM_FIELDS, RACE_FORM_FILE
from .rank_history import load_driver_rank_history
from .starting_position import EXPECTED_GRID_FIELDS, EXPECTED_GRID_FILE
from .traffic_pace import TRAFFIC_PACE_FIELDS, TRAFFIC_PACE_FILE
from .winner_profile import WIN_MOMENTUM_FIELDS, WIN_MOMENTUM_FILE, WINNER_PROFILE_FIELDS, WINNER_PROFILE_FILE

HISTORY_LENGTH = 6
FEATURE_PREFIX = "x_"
FINISH_HISTORY_FEATURES = tuple(f"x_finish_position_lag_{lag}" for lag in range(1, 6))
FEATURES_FILE = "race_rank_features.csv"
RESULTS_FILE = "race_rank_results.csv"
CLASSIFICATION_FILE = "race_rank_classification.csv"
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
    matchup_context: np.ndarray | None = None
    classified: set | None = None

    @property
    def inputs(self):
        return self.history[:, -1, :]

    @property
    def full_field(self):
        return set(self.drivers) == set(self.outcome)


def load_matchups(path, races, meetings=DEFAULT_RECENT_MEETINGS, use_race_context=False):
    if meetings < 1:
        raise ValueError("The head-to-head window must contain at least one meeting")
    event_fields, result_fields = meeting_fields(meetings)
    required = (*event_fields, *result_fields) if use_race_context else result_fields
    by_event = {race.event_id: race for race in races}
    loaded = set()
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(required).issubset(reader.fieldnames or ()):
            raise ValueError(f"{path} does not cover {meetings} meetings. Regenerate it with "
                             f"scripts/prepare_ranking_data.py --max-head-to-head-meetings {meetings}.")
        for event, rows in groupby(reader, key=lambda row: row["event_id"]):
            race = by_event[event]
            index = {driver: i for i, driver in enumerate(race.drivers)}
            size = len(index)
            values = np.zeros((size, size, meetings + 1))
            context = np.zeros((size, size, len(CONTEXT_FIELDS)), dtype=np.float32) if use_race_context else None
            cutoff = int(race.after_event_id)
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
                if context is not None:
                    shared_team = race.teams[i] == race.teams[j]
                    shared, experience, freshness, edge, streak = matchup_context(
                        row, event_fields, recent, cutoff, shared_team,
                    )
                    context[i, j] = shared, experience, freshness, edge, streak
                    context[j, i] = shared, experience, freshness, -edge, -streak
            if event in loaded or len(seen) != size * (size - 1) // 2:
                raise ValueError(f"Expected one row for each matchup for event {event}")
            loaded.add(event)
            race.matchups = values
            race.matchup_context = context
    if loaded != by_event.keys():
        raise ValueError("The matchup data must cover every forecast event")


def load_driver_features(root, filename, fields):
    with (root / filename).open(encoding="utf-8", newline="") as handle:
        return {(row["event_id"], row["driver_id"]): [float(row[key]) for key in fields]
                for row in csv.DictReader(handle)}


def add_dynamics_matchups(races, values):
    columns = [DYNAMICS_FIELDS.index(name) for name in DYNAMICS_PAIR_MEAN_FIELDS]
    for race in races:
        drivers = np.array([values[race.event_id, driver] for driver in race.drivers], dtype=np.float32)
        traits = drivers[:, columns]
        averages = (traits[:, None, :] + traits[None, :, :]) / 2
        stage = np.empty((*averages.shape[:2], 2), dtype=np.float32)
        stage[..., 0] = race.round / 24
        stage[..., 1] = race.round == 1
        extra = (averages, stage)
        if race.matchup_context is not None:
            extra = (race.matchup_context, *extra)
        race.matchup_context = np.concatenate(extra, axis=2)


def load_dataset(root: Path, use_finish_history=True, use_matchups=False,
                 head_to_head_meetings=DEFAULT_RECENT_MEETINGS, use_race_context=False, use_race_form=False,
                 constructor_history=None, use_dynamics=False, use_classification=False, use_winner_profile=False,
                 use_circuit_pace=False, rank_history=0, circuit_finish_history=0, use_expected_grid=False,
                 use_traffic_pace=False, use_win_momentum=False):
    if min(rank_history, circuit_finish_history) < 0:
        raise ValueError("Rank history windows must be nonnegative")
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
    classification = defaultdict(dict)
    if use_classification:
        with (root / CLASSIFICATION_FILE).open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                classification[row["event_id"]][row["driver_id"]] = row["classified"] == "1"
    driver_features = []
    if use_circuit_pace:
        driver_features.append((CIRCUIT_PACE_FIELDS, load_driver_features(root, CIRCUIT_PACE_FILE, CIRCUIT_PACE_FIELDS)))
    if use_expected_grid:
        driver_features.append((EXPECTED_GRID_FIELDS, load_driver_features(root, EXPECTED_GRID_FILE,
                                                                            EXPECTED_GRID_FIELDS)))
    if use_traffic_pace:
        driver_features.append((TRAFFIC_PACE_FIELDS, load_driver_features(root, TRAFFIC_PACE_FILE, TRAFFIC_PACE_FIELDS)))
    if use_win_momentum:
        driver_features.append((WIN_MOMENTUM_FIELDS, load_driver_features(root, WIN_MOMENTUM_FILE, WIN_MOMENTUM_FIELDS)))
    if use_race_context:
        driver_features.append((DRIVER_CONTEXT_FIELDS,
                                load_driver_features(root, DRIVER_CONTEXT_FILE, DRIVER_CONTEXT_FIELDS)))
    if use_race_form:
        driver_features.append((RACE_FORM_FIELDS, load_driver_features(root, RACE_FORM_FILE, RACE_FORM_FIELDS)))
    dynamics = load_driver_features(root, DYNAMICS_FILE, DYNAMICS_FIELDS) if use_dynamics else None
    if dynamics is not None:
        driver_features.append((DYNAMICS_FIELDS, dynamics))
    if use_winner_profile:
        driver_features.append((WINNER_PROFILE_FIELDS, load_driver_features(root, WINNER_PROFILE_FILE,
                                                                             WINNER_PROFILE_FIELDS)))
    driver_ranks = load_driver_rank_history(root, rank_history, circuit_finish_history) if (
        rank_history or circuit_finish_history) else None
    team_count = rank_history or constructor_history
    team_history = load_constructor_history(root, team_count) if team_count is not None else None
    with (root / FEATURES_FILE).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        features = [name for name in reader.fieldnames
                    if not use_circuit_pace and name.startswith(FEATURE_PREFIX) and name not in FINISH_HISTORY_FEATURES]
        finish_features = [name for name in FINISH_HISTORY_FEATURES
                           if use_finish_history and not use_circuit_pace and name in reader.fieldnames]
        width = len(features) + 2 * len(finish_features) + 1 + sum(len(fields) for fields, _ in driver_features)
        width += 4 * rank_history + 2 * circuit_finish_history
        if team_history is not None:
            width += 2 * team_count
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
                for _, extra in driver_features:
                    values.extend(extra[event, row["driver_id"]])
                if driver_ranks is not None:
                    values.extend(driver_ranks[event, row["driver_id"]])
                if team_history is not None:
                    values.extend(team_history[event, row["team_id"]])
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
            labels = outcomes.get(event, [])
            official = None
            if use_classification:
                classified = classification[event]
                if set(classified) != set(labels):
                    raise ValueError(f"Classification labels do not match the published starters for event {event}")
                official = {driver for driver, is_classified in classified.items() if is_classified}
            races.append(Race(event, source["issued_after_event_id"], int(source["season"]),
                              int(source["round"]), source["grand_prix"], source["circuit_id"],
                              drivers, [row["team_id"] for row in rows], labels, history, classified=official))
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
        load_matchups(root / MATCHUPS_FILE, races, head_to_head_meetings, use_race_context)
        if team_history is not None:
            add_constructor_matchups(root, races, constructor_history)
        if dynamics is not None:
            add_dynamics_matchups(races, dynamics)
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
