"""Compare fixed and rolling score blends on the AUC experiment cutoffs."""

import argparse
import csv
from collections import defaultdict, deque
from itertools import product
from pathlib import Path
import sys

import numpy as np
from scipy.stats import rankdata

from backtest_rankings import evaluate, evaluate_matchups, summaries
from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.dataset import load_dataset
from modeling.rankers import sigmoid

EXPERIMENT = ROOT / "analysis" / "xgboost-auc-search"
FULL_FORECASTS = ROOT / "analysis" / "xgboost-auc-search-full" / "forecasts.csv"
BASELINE = "xgboost-head-to-head-full"
COMPONENTS = (
    BASELINE, "xgboost-head-to-head-dynamics-recency", "xgboost-head-to-head-dynamics-deep",
    "xgboost-head-to-head-reliability",
)
LOOKBACK = 60


def weight_grid():
    choices = [row for row in product(range(5), repeat=len(COMPONENTS)) if sum(row) == 4]
    choices.sort(key=lambda row: sum((value - 1) ** 2 for value in row))
    return np.asarray(choices) / 4


def all_aucs(race, strengths):
    indices = {driver: i for i, driver in enumerate(race.drivers)}
    actual = [indices[driver] for driver in race.outcome if driver in indices]
    a, b = np.triu_indices(len(actual), k=1)
    if not len(a):
        return None
    observed = strengths[:, actual]
    margins = observed[:, a] - observed[:, b]
    ranks = rankdata(np.concatenate((margins, -margins), axis=1), axis=1)
    count = len(a)
    return (ranks[:, :count].sum(axis=1) - count * (count + 1) / 2) / (count * count)


def read_scores(path, scores, first_year, last_year):
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if (row["model"] in COMPONENTS and row["head_to_head_meetings"] == "20"
                    and first_year <= int(row["season"]) <= last_year):
                key = row["model"], row["event_id"]
                scores[key][row["driver_id"]] = float(row["implied_beat_fraction"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-dir", type=Path, default=EXPERIMENT)
    parser.add_argument("--first-year", type=int, default=2000)
    parser.add_argument("--last-year", type=int, default=2025)
    args = parser.parse_args()
    if args.first_year > args.last_year:
        parser.error("--last-year must be at least --first-year")

    scores = defaultdict(dict)
    read_scores(ROOT / "analysis" / "xgboost-feature-expansion" / "forecasts.csv", scores,
                args.first_year, args.last_year)
    forecasts = args.experiment_dir / "forecasts.csv"
    if args.experiment_dir.resolve() == EXPERIMENT and not forecasts.is_file():
        forecasts = FULL_FORECASTS
    read_scores(forecasts, scores, args.first_year, args.last_year)
    results = []
    weights = weight_grid()
    past = deque(maxlen=LOOKBACK)
    for race in load_dataset(ROOT / "modeling" / "training-data"):
        if not args.first_year <= race.season <= args.last_year:
            continue
        field = set(race.drivers)
        variants = [scores[model, race.event_id] for model in COMPONENTS]
        if any(s.keys() != field for s in variants):
            raise ValueError(f"Missing or mismatched blend inputs for event {race.event_id}")
        strength = np.asarray([[s[driver] for driver in race.drivers] for s in variants])
        projected = np.einsum("wc,cd->wd", weights, strength)
        selected = int(np.argmax(np.mean(past, axis=0))) if len(past) == LOOKBACK else 0
        trials = (
            ("baseline-score-projection", strength[0], (1, 0, 0, 0)),
            ("equal-score-blend", projected[0], weights[0]),
            ("rolling-score-blend", projected[selected], weights[selected]),
        )
        for model, values, blend in trials:
            order = np.argsort(-values, kind="stable")
            ranked = [{"driver_id": race.drivers[i]} for i in order]
            pairs = sigmoid(values[:, None] - values[None, :])
            matchups = evaluate_matchups(race, pairs)
            results.append({
                "model": model, "event_id": race.event_id, "season": race.season, "round": race.round,
                **dict(zip(("baseline_weight", "recency_weight", "deeper_weight", "reliability_weight"), blend)),
                **evaluate(race, ranked),
                **{key: matchups[key] for key in ("matchup_accuracy", "matchup_roc_auc")},
            })
        previous = all_aucs(race, projected)
        if previous is not None:
            past.append(previous)

    for filename, rows in (("score-blend-by-race.csv", results), ("score-blend-summary.csv", list(summaries(results)))):
        write_table(args.experiment_dir / filename, tuple(rows[0]), rows)


if __name__ == "__main__":
    main()
