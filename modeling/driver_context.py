"""Derive driver experience and finishing context from completed Grands Prix."""

import csv
from collections import Counter, defaultdict, deque
from itertools import groupby
from math import log1p

DRIVER_CONTEXT_FILE = "race_rank_driver_context.csv"
DRIVER_CONTEXT_FIELDS = ("x_career_starts_log", "x_constructor_starts_log", "x_circuit_starts_log",
                         "x_circuit_finish_percentile", "x_recent_classification_rate")


def completed_races(path, non_starters):
    with path.open(encoding="utf-8", newline="") as handle:
        for event, rows in groupby(csv.DictReader(handle), key=lambda row: row["event_id"]):
            drivers = {}
            for row in rows:
                if row["race_result"] and row["race_result"] not in non_starters:
                    # Preserve the first result when an early race lists the driver more than once.
                    drivers.setdefault(row["driver_id"], row)
            if drivers:
                yield int(event), drivers


def driver_context_rows(path, rounds, non_starters):
    completed = iter(completed_races(path, non_starters))
    observed = next(completed, None)
    career = Counter()
    constructors = Counter()
    circuits = Counter()
    circuit_form = defaultdict(lambda: [0, 0.0])
    classification = defaultdict(lambda: deque(maxlen=10))
    for race in rounds:
        cutoff = int(race.after.event_id)
        while observed is not None and observed[0] <= cutoff:
            _, starters = observed
            for driver, entry in starters.items():
                circuit = driver, entry["circuit_id"]
                career[driver] += 1
                constructors[driver, entry["team_id"]] += 1
                circuits[circuit] += 1
                ranked = bool(entry["race_rank"])
                classification[driver].append(ranked)
                if ranked:
                    percentile = 1 - (int(entry["race_rank"]) - 1) / max(len(starters) - 1, 1)
                    circuit_form[circuit][0] += 1
                    circuit_form[circuit][1] += max(0, percentile)
            observed = next(completed, None)

        for entrant in race.entrants:
            driver = entrant["driver_id"]
            circuit = driver, race.target.circuit
            attempts, form = circuit_form[circuit]
            recent = classification[driver]
            values = (log1p(career[driver]), log1p(constructors[driver, entrant["team_id"]]),
                      log1p(circuits[circuit]), (form + 1.5) / (attempts + 3),
                      (sum(recent) + 1) / (len(recent) + 2))
            yield {"event_id": race.target.event_id, "driver_id": driver, **dict(zip(DRIVER_CONTEXT_FIELDS, values))}
