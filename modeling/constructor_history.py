"""Build and load race-by-race constructor form and head-to-head records."""

import csv
from collections import Counter, defaultdict, deque
from fractions import Fraction
from itertools import combinations, groupby
from math import log1p

import numpy as np

CONSTRUCTOR_HISTORY_FILE = "race_rank_constructor_history.csv"
CONSTRUCTOR_MATCHUPS_FILE = "race_rank_constructor_matchups.csv"
DRIVER_POINTS_FILE = "grand_prix_driver_points.csv"
DEFAULT_CONSTRUCTOR_HISTORY = 5
PREPARED_CONSTRUCTOR_HISTORY = 10
HISTORY_IDS = ("event_id", "team_id")
MATCHUP_IDS = ("event_id", "team_1_id", "team_2_id", "team_1_wins", "team_2_wins", "team_1_ahead_probability")


def constructor_history_fields(count):
    positions = tuple(f"constructor_rank_lag_{i}" for i in range(1, count + 1))
    sizes = tuple(f"constructors_in_race_lag_{i}" for i in range(1, count + 1))
    points = tuple(f"constructor_points_lag_{i}" for i in range(1, count + 1))
    events = tuple(f"meeting_event_id_lag_{i}" for i in range(1, count + 1))
    results = tuple(f"team_1_ahead_lag_{i}" for i in range(1, count + 1))
    return positions, sizes, points, events, results


def constructor_ranks(entries, non_starters):
    drivers = defaultdict(lambda: defaultdict(Fraction))
    for row in entries:
        if row["race_result"] and row["race_result"] not in non_starters:
            drivers[row["team_id"]][row["driver_id"]] += Fraction(row["race_points"] or "0")
    points = {team: sum(sorted(values.values(), reverse=True)[:2]) for team, values in drivers.items()}
    ranks = {}
    position = 1
    for _, tied in groupby(sorted(points, key=points.get, reverse=True), key=points.get):
        teams = list(tied)
        ranks.update(dict.fromkeys(teams, position + (len(teams) - 1) / 2))
        position += len(teams)
    return ranks, points


def completed_constructor_races(path, non_starters):
    with path.open(encoding="utf-8", newline="") as handle:
        for event, rows in groupby(csv.DictReader(handle), key=lambda row: row["event_id"]):
            ranks, points = constructor_ranks(rows, non_starters)
            if ranks:
                yield int(event), ranks, points


def constructor_tables(path, rounds, non_starters, count=PREPARED_CONSTRUCTOR_HISTORY):
    position_fields, size_fields, point_fields, event_fields, result_fields = constructor_history_fields(count)
    races = iter(completed_constructor_races(path, non_starters))
    observed = next(races, None)
    history = deque(maxlen=count)
    wins = Counter()
    meetings = defaultdict(lambda: deque(maxlen=count))
    histories, matchups = [], []
    for race in rounds:
        cutoff = int(race.after.event_id)
        while observed is not None and observed[0] <= cutoff:
            event, ranks, points = observed
            history.appendleft((ranks, points))
            for first, second in combinations(sorted(ranks), 2):
                if ranks[first] == ranks[second]:
                    continue
                ahead = ranks[first] < ranks[second]
                wins[first, second] += int(ahead)
                wins[second, first] += int(not ahead)
                meetings[first, second].appendleft((event, int(ahead)))
            observed = next(races, None)

        event = race.target.event_id
        teams = sorted({row["team_id"] for row in race.entrants})
        for team in teams:
            ranks = [field.get(team, "") for field, _ in history]
            sizes = [len(field) if team in field else "" for field, _ in history]
            points = [float(scores[team]) if team in scores else "" for _, scores in history]
            histories.append({"event_id": event, "team_id": team, **dict(zip(position_fields, ranks)),
                              **dict(zip(size_fields, sizes)), **dict(zip(point_fields, points))})
        for first, second in combinations(teams, 2):
            ahead, behind = wins[first, second], wins[second, first]
            past = meetings.get((first, second), ())
            matchups.append({"event_id": event, "team_1_id": first, "team_2_id": second,
                             "team_1_wins": ahead, "team_2_wins": behind,
                             "team_1_ahead_probability": (ahead + 1) / (ahead + behind + 2),
                             **dict(zip(event_fields, (meeting for meeting, _ in past))),
                             **dict(zip(result_fields, (result for _, result in past)))})
    return histories, matchups


def checked_rows(handle, fields, count):
    rows = csv.DictReader(handle)
    if not set(fields).issubset(rows.fieldnames or ()):
        raise ValueError(f"Constructor history does not cover {count} races. Regenerate it with "
                         f"scripts/prepare_ranking_data.py --max-constructor-history {count}.")
    return rows


def load_constructor_history(root, count):
    if count < 1:
        raise ValueError("Constructor history must contain at least one race")
    positions, sizes, _, _, _ = constructor_history_fields(count)
    history = {}
    with (root / CONSTRUCTOR_HISTORY_FILE).open(encoding="utf-8", newline="") as handle:
        for row in checked_rows(handle, (*positions, *sizes), count):
            values = []
            for position, size in zip(positions, sizes):
                rank = row[position]
                percentile = 1 - (float(rank) - 1) / max(1, int(row[size]) - 1) if rank else 0
                values.extend((percentile, float(bool(rank))))
            history[row["event_id"], row["team_id"]] = values
    return history


def add_constructor_matchups(root, races, count):
    _, _, _, _, outcomes = constructor_history_fields(count)
    with (root / CONSTRUCTOR_MATCHUPS_FILE).open(encoding="utf-8", newline="") as handle:
        rows = checked_rows(handle, outcomes, count)
        history = {
            (row["event_id"], row["team_1_id"], row["team_2_id"]): (
                [2 * int(row[key]) - 1 if row[key] else 0 for key in outcomes]
                + [2 * float(row["team_1_ahead_probability"]) - 1],
                log1p(int(row["team_1_wins"]) + int(row["team_2_wins"])) / 5,
            )
            for row in rows
        }
    for race in races:
        size = len(race.teams)
        channels = np.zeros((size, size, count + 2), dtype=np.float32)
        for i, j in combinations(range(size), 2):
            a, b = race.teams[i], race.teams[j]
            if a == b:
                continue
            first, second = sorted((a, b))
            directional, meetings = history[race.event_id, first, second]
            sign = 1 if a == first else -1
            channels[i, j, :-1] = np.asarray(directional) * sign
            channels[j, i, :-1] = -channels[i, j, :-1]
            channels[i, j, -1] = channels[j, i, -1] = meetings
        if race.matchup_context is not None:
            channels = np.concatenate((race.matchup_context, channels), axis=2)
        race.matchup_context = channels
