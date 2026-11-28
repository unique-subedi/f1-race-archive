"""Write the selected XGBoost model's input columns in their fitted order."""

import argparse
import csv
from pathlib import Path
import sys

from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.dataset import FEATURE_PREFIX, FEATURES_FILE, FINISH_HISTORY_FEATURES
from modeling.driver_context import DRIVER_CONTEXT_FIELDS, DRIVER_CONTEXT_FILE
from modeling.matchups import (CONTEXT_FIELDS, FORECAST_RECENT_MEETINGS, HISTORICAL_PROBABILITY,
                               MATCHUPS_FILE, meeting_fields)
from modeling.performance_dynamics import DYNAMICS_FIELDS, DYNAMICS_FILE, DYNAMICS_PAIR_MEAN_FIELDS
from modeling.race_form import RACE_FORM_FIELDS, RACE_FORM_FILE

FIELDS = ("column", "input", "block", "source", "encoding")
DIFFERENCE = "Driver 1 minus driver 2, divided by the training standard deviation"
PAIR_CONTEXT = (
    "1 if the cutoff constructors match, otherwise 0",
    "log(1 + comparable career meetings) / 5",
    "2 raised to minus the number of events since the last meeting / 10, or 0 if they never met",
    "Signed recent results averaged with a 10-event half-life, or 0 with no meetings",
    "Signed consecutive-result streak, capped at five and divided by five",
)


def feature_rows(data):
    with (data / FEATURES_FILE).open(encoding="utf-8", newline="") as handle:
        header = csv.DictReader(handle).fieldnames
    for name in header:
        if name.startswith(FEATURE_PREFIX) and name not in FINISH_HISTORY_FEATURES:
            yield name, "driver difference", FEATURES_FILE, DIFFERENCE
    for name in FINISH_HISTORY_FEATURES:
        yield name, "driver difference", FEATURES_FILE, f"{DIFFERENCE}. Missing ranks use 0."
        yield f"{name}_available", "driver difference", FEATURES_FILE, f"{DIFFERENCE}. Availability is 0 or 1."
    for source, fields in ((DRIVER_CONTEXT_FILE, DRIVER_CONTEXT_FIELDS), (RACE_FORM_FILE, RACE_FORM_FIELDS),
                           (DYNAMICS_FILE, DYNAMICS_FIELDS)):
        for name in fields:
            yield name, "driver difference", source, DIFFERENCE

    _, results = meeting_fields(FORECAST_RECENT_MEETINGS)
    for name in results:
        yield name, "driver matchup", MATCHUPS_FILE, "+1 for driver 1 ahead, −1 for driver 2 ahead, 0 for missing"
    yield "career_matchup_edge", "driver matchup", MATCHUPS_FILE, f"2 × {HISTORICAL_PROBABILITY} − 1"
    for name, encoding in zip(CONTEXT_FIELDS, PAIR_CONTEXT, strict=True):
        source = FEATURES_FILE if name == "same_constructor" else MATCHUPS_FILE
        yield name, "pair context", source, encoding
    for name in DYNAMICS_PAIR_MEAN_FIELDS:
        yield f"pair_mean_{name}", "shared context", DYNAMICS_FILE, "Mean of the two drivers' undifferenced values"
    yield "scheduled_round_fraction", "shared context", FEATURES_FILE, "Scheduled target round divided by 24"
    yield "scheduled_season_opener", "shared context", FEATURES_FILE, "1 for target round 1, otherwise 0"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-data", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--output", type=Path, default=ROOT / "analysis" / "selected-xgboost" / "features.csv")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rows = (dict(zip(FIELDS, (f"f{i}", *row))) for i, row in enumerate(feature_rows(args.training_data)))
    write_table(args.output, FIELDS, rows)


if __name__ == "__main__":
    main()
