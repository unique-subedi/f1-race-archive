"""Prepare recent driver ranks at each forecast cutoff."""

import csv
from collections import defaultdict, deque
from itertools import groupby

RANK_HISTORY_FILE = "race_rank_recent_ranks.csv"
DEFAULT_RANK_HISTORY = 0
DEFAULT_CIRCUIT_FINISH_HISTORY = 0
PREPARED_RANK_HISTORY = 10
PREPARED_CIRCUIT_FINISH_HISTORY = 10


def rank_history_fields(recent, circuit):
    return (
        tuple(f"finish_rank_lag_{i}" for i in range(1, recent + 1)),
        tuple(f"qualifying_rank_lag_{i}" for i in range(1, recent + 1)),
        tuple(f"circuit_finish_rank_lag_{i}" for i in range(1, circuit + 1)),
    )


def completed_weekends(path, non_starters):
    with path.open(encoding="utf-8", newline="") as handle:
        for event, group in groupby(csv.DictReader(handle), key=lambda row: row["event_id"]):
            rows = list(group)
            starts = [row for row in rows if row["race_result"] and row["race_result"] not in non_starters]
            if not starts:
                continue
            finishes, qualifying = {}, {}
            for row in starts:
                if row["race_rank"]:
                    finishes.setdefault(row["driver_id"], row["race_rank"])
            for row in rows:
                if row["qualifying_rank"]:
                    qualifying.setdefault(row["driver_id"], row["qualifying_rank"])
            yield int(event), starts[0]["circuit_id"], finishes, qualifying


def driver_rank_history_rows(path, rounds, non_starters, recent, circuit):
    finish_fields, qualifying_fields, circuit_fields = rank_history_fields(recent, circuit)
    completed = iter(completed_weekends(path, non_starters))
    observed = next(completed, None)
    history = deque(maxlen=recent)
    circuit_history = defaultdict(lambda: deque(maxlen=circuit))
    for race in rounds:
        cutoff = int(race.after.event_id)
        while observed is not None and observed[0] <= cutoff:
            _, venue, finishes, qualifying = observed
            history.appendleft((finishes, qualifying))
            for driver, rank in finishes.items():
                circuit_history[driver, venue].appendleft(rank)
            observed = next(completed, None)
        for entrant in race.entrants:
            driver = entrant["driver_id"]
            yield {
                "event_id": race.target.event_id,
                "driver_id": driver,
                **dict(zip(finish_fields, (finishes.get(driver, "") for finishes, _ in history))),
                **dict(zip(qualifying_fields, (qualifying.get(driver, "") for _, qualifying in history))),
                **dict(zip(circuit_fields, circuit_history.get((driver, race.target.circuit), ()))),
            }


def load_driver_rank_history(root, recent, circuit):
    fields = tuple(field for group in rank_history_fields(recent, circuit) for field in group)
    with (root / RANK_HISTORY_FILE).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(fields).issubset(reader.fieldnames or ()):
            raise ValueError(
                "The driver rank table does not cover the requested history. Regenerate it with "
                f"scripts/prepare_ranking_data.py --max-rank-history {max(1, recent)} "
                f"--max-circuit-finish-history {max(1, circuit)}."
            )
        history = {}
        for row in reader:
            values = []
            for field in fields:
                rank = row[field]
                values.extend((float(rank) if rank else 0.0, float(bool(rank))))
            history[row["event_id"], row["driver_id"]] = values
    return history
