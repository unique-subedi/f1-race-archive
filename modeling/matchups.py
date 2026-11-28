"""Prepare career head-to-head data using only races completed by each cutoff."""

import csv
from collections import Counter, defaultdict, deque
from itertools import combinations, groupby

MATCHUPS_FILE = "race_rank_matchups.csv"
HEAD_TO_HEAD_MODEL = "linear-head-to-head"
DEFAULT_RECENT_MEETINGS = 5
PREPARED_RECENT_MEETINGS = 30
HISTORICAL_PROBABILITY = "historical_driver_1_ahead_probability"
PAIR_FIELDS = ("event_id", "driver_1_id", "driver_2_id", "driver_1_wins", "driver_2_wins", HISTORICAL_PROBABILITY)


def meeting_fields(meetings):
    events = tuple(f"meeting_event_id_lag_{lag}" for lag in range(1, meetings + 1))
    results = tuple(f"driver_1_ahead_lag_{lag}" for lag in range(1, meetings + 1))
    return events, results


def completed_orders(path, non_starters):
    with path.open(encoding="utf-8", newline="") as handle:
        for event, rows in groupby(csv.DictReader(handle), key=lambda row: row["event_id"]):
            starters = {}
            for row in rows:
                if row["race_result"] and row["race_result"] not in non_starters:
                    # Some early events contain multiple entries for one driver. Preserve the first result.
                    starters.setdefault(row["driver_id"], row["race_rank"])
            yield int(event), starters


def matchup_rows(completed, rounds, meetings=PREPARED_RECENT_MEETINGS):
    event_fields, result_fields = meeting_fields(meetings)
    races = iter(completed)
    observed = next(races, None)
    wins = Counter()
    recent = defaultdict(lambda: deque(maxlen=meetings))
    for race in rounds:
        cutoff = int(race.after.event_id)
        while observed is not None and observed[0] <= cutoff:
            event, starters = observed
            for first, second in combinations(starters, 2):
                if starters[first] and starters[first] == starters[second]:
                    continue
                pair = tuple(sorted((first, second)))
                wins[first, second] += 1
                recent[pair].appendleft((event, int(first == pair[0])))
            observed = next(races, None)

        for first, second in combinations(sorted(race.ids), 2):
            first_wins, second_wins = wins[first, second], wins[second, first]
            probability = (first_wins + 1) / (first_wins + second_wins + 2)
            meeting_history = recent.get((first, second), ())
            yield {
                "event_id": race.target.event_id, "driver_1_id": first, "driver_2_id": second,
                "driver_1_wins": first_wins, "driver_2_wins": second_wins,
                HISTORICAL_PROBABILITY: probability,
                **dict(zip(event_fields, (event for event, _ in meeting_history))),
                **dict(zip(result_fields, (result for _, result in meeting_history))),
            }
