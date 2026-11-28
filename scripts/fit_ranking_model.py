"""Fit one ranker at a chosen cutoff and export the next race's driver scores."""

import argparse
from pathlib import Path
import sys

from build_data import ROOT, write_table

sys.path.insert(0, str(ROOT))
from modeling.dataset import load_dataset, training_window
from modeling.rankers import MODELS, score_field


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS, default="linear-pairwise")
    parser.add_argument("--training-data", type=Path, default=ROOT / "modeling" / "training-data")
    parser.add_argument("--event-id", help="Target event ID. Defaults to the last prepared snapshot.")
    parser.add_argument("--output", type=Path, default=Path("race-forecast.csv"))
    args = parser.parse_args()
    races = load_dataset(args.training_data)
    matches = [i for i, race in enumerate(races) if args.event_id is None or race.event_id == args.event_id]
    if not matches:
        parser.error("No prepared snapshot for the selected event")
    i = matches[-1]
    race = races[i]
    history = training_window(races, i)
    rows = [
        {
            "model": args.model, "event_id": race.event_id, "issued_after_event_id": race.after_event_id,
            "first_training_event_id": history[0].event_id, "last_training_event_id": history[-1].event_id,
            **row,
        }
        for row in score_field(args.model, history, race)
    ]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_table(args.output, tuple(rows[0]), rows)
    print(f"Wrote {len(rows)} driver scores for the {race.season} {race.name} to {args.output}.")


if __name__ == "__main__":
    main()
