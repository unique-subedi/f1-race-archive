"""Backtest F1 forecasts issued after one Grand Prix for the next in the same season."""

import argparse
import csv
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean, median

import numpy as np

from build_data import ROOT, write_table

HISTORY_START = 2008
TEST_START = 2018
TRAIN_YEARS = 8
FORM_WEIGHT = 0.35
REGULARIZATION = 0.035
NON_STARTERS = {"DNS", "DNQ", "DNP", "DNPQ"}
MECHANICAL = re.compile(
    r"engine|gearbox|brakes|hydraulics|suspension|power unit|electrical|oil|overheat|"
    r"exhaust|transmission|clutch|water|fuel|turbo|battery|driveshaft|steering|mechanical|"
    r"alternator|radiator|throttle|power loss", re.IGNORECASE,
)
INCIDENT = re.compile(r"collision|accident|crash|damage|spun", re.IGNORECASE)


@dataclass
class Race:
    year: int
    round: int
    event_id: str
    name: str
    circuit: str
    entries: list

    @property
    def starters(self):
        # The source CSV preserves the series' published display order.
        return [row for row in self.entries if row["race_result"] not in NON_STARTERS]


@dataclass
class PredictionRound:
    after: Race
    target: Race
    entrants: list
    order: list
    features: np.ndarray

    @property
    def ids(self):
        return [row["driver_id"] for row in self.entrants]


FEATURES = (
    "last_finish",
    "elo",
    "team_finish",
    "team_qualifying",
    "team_qualifying_gap",
    "driver_finish_vs_team",
    "driver_qualifying_vs_team",
    "team_mechanical_retirement",
    "team_circuit_finish",
    "team_circuit_qualifying",
    "team_race_lap_pace",
    "driver_race_lap_vs_team",
)
TEAM = ("team_finish", "team_qualifying", "team_qualifying_gap")
FORM = (*TEAM, "elo", "driver_finish_vs_team", "driver_qualifying_vs_team",
        "team_mechanical_retirement", "team_circuit_finish", "team_circuit_qualifying")
LAP_FORM = (*FORM, "team_race_lap_pace", "driver_race_lap_vs_team")
FINISH_SCORE = "finish score"
PAIRWISE_RANK = "pairwise rank"
MODELS = {
    "Last race": (("last_finish",), 1),
    "Sequential Elo": (("elo",), 1),
    "Constructor form": (TEAM, 1),
    "Team + driver + circuit (winner fit)": (FORM, 1),
    "Team + driver + circuit (podium fit)": (FORM, 3),
    "Team + driver + circuit (order fit)": (FORM, None),
    "Team + driver + circuit + lap pace": (LAP_FORM, 1),
    "Continuous finish score": (LAP_FORM, FINISH_SCORE),
    "Pairwise rank": (LAP_FORM, PAIRWISE_RANK),
}


def load_races(data, first_year=HISTORY_START):
    events = defaultdict(list)
    with (data / "grand_prix_results.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            year = int(row["season"])
            if year >= first_year and row["race_result"]:
                events[year, int(row["round"])].append(row)
    races = []
    for (year, round_number), entries in sorted(events.items()):
        first = entries[0]
        race = Race(year, round_number, first["event_id"], first["grand_prix"], first["circuit_id"], entries)
        if (len(race.starters) < 3 or race.starters[0]["race_rank"] != "1"
                or len({row["driver_id"] for row in entries}) != len(entries)
                or any(row["shared_car"] == "true" for row in entries)):
            raise ValueError(f"Unexpected race classification for {year} round {round_number}")
        races.append(race)
    return races


def smoothed(previous, observation):
    return (1 - FORM_WEIGHT) * previous + FORM_WEIGHT * observation


def mechanical_retirement(row):
    reason = row["retirement_reason"]
    return float(bool(reason and MECHANICAL.search(reason) and not INCIDENT.search(reason)))


def load_race_lap_pace(data, races):
    with (data / "lap_position_coverage.csv").open(encoding="utf-8", newline="") as source:
        timing = {row["event_id"]: row["timing_position_file"] for row in csv.DictReader(source)
                  if row["session"] == "race" and row["timing_position_file"]}
    pace = {}
    for race in races:
        if race.event_id not in timing:
            continue
        credited = {row["driver_id"]: int(row["laps_completed"] or 0) for row in race.starters
                    if row["race_result"] != "DSQ"}
        path = data / timing[race.event_id]
        pit_laps = set()
        pit_path = path.with_name("pit_stops.csv")
        if pit_path.exists():
            with pit_path.open(encoding="utf-8", newline="") as source:
                for row in csv.DictReader(source):
                    if row["lap_number"]:
                        pit_laps.update((row["driver_id"], int(row["lap_number"]) + offset)
                                        for offset in (-1, 0, 1))
        by_lap = defaultdict(list)
        with path.open(encoding="utf-8", newline="") as source:
            for row in csv.DictReader(source):
                driver, lap = row["driver_id"], int(row["lap_number"])
                if 1 < lap <= credited.get(driver, 0) and (driver, lap) not in pit_laps:
                    by_lap[lap].append((driver, int(row["lap_time_ms"])))
        field = {lap: median(time for _, time in rows) for lap, rows in by_lap.items() if len(rows) >= 8}
        if not field:
            continue
        slow_cutoff = 1.12 * median(field.values())
        by_driver = defaultdict(list)
        for lap, reference in field.items():
            if reference <= slow_cutoff:
                for driver, time in by_lap[lap]:
                    by_driver[driver].append(100 * (reference - time) / reference)
        pace[race.event_id] = {driver: median(laps) for driver, laps in by_driver.items() if len(laps) >= 8}
    return pace


class FormHistory:
    def __init__(self):
        self.team_form = {}
        self.driver_form = {}
        self.circuit_form = {}
        self.team_rating = defaultdict(float)
        self.driver_rating = defaultdict(float)
        self.team_lap_pace = defaultdict(float)
        self.driver_lap_pace = defaultdict(float)

    def start_season(self):
        for team, form in self.team_form.items():
            self.team_form[team] = tuple(0.5 * value + 0.5 * prior for value, prior in zip(form, (0.5, 0.5, -1.5, 0.08)))
        for ratings, shrink in ((self.team_rating, 0.55), (self.driver_rating, 0.80)):
            for key, rating in ratings.items():
                ratings[key] = rating * shrink
        for team, pace in self.team_lap_pace.items():
            self.team_lap_pace[team] = pace * 0.5

    def vector(self, row, place, field_size, circuit):
        driver, team = row["driver_id"], row["team_id"]
        finish, qualifying, gap, failures = self.team_form.get(team, (0.5, 0.5, -1.5, 0.08))
        driver_finish, driver_qualifying = self.driver_form.get(driver, (0.0, 0.0))
        circuit_finish, circuit_qualifying, visits = self.circuit_form.get((team, circuit), (0.0, 0.0, 0))
        shrink = visits / (visits + 3)
        return (1 - place / max(1, field_size - 1), self.team_rating[team] + self.driver_rating[driver],
                finish, qualifying, gap, driver_finish, driver_qualifying, failures,
                circuit_finish * shrink, circuit_qualifying * shrink,
                self.team_lap_pace[team], self.driver_lap_pace[driver])

    def update(self, race, lap_pace):
        rows = race.starters
        width = len(rows) - 1
        qualifying_width = max(1, max((int(row["qualifying_rank"]) for row in race.entries
                                      if row["qualifying_rank"]), default=1) - 1)
        best = min((int(row["qualifying_best_lap_ms"]) for row in rows
                    if row["qualifying_best_lap_ms"]), default=0)
        teams = defaultdict(list)
        ranked = []
        ratings = []
        for place, row in enumerate(rows):
            driver, team = row["driver_id"], row["team_id"]
            finish = 1 - place / width
            quali = 1 - (int(row["qualifying_rank"]) - 1) / qualifying_width if row["qualifying_rank"] else None
            lap_time = int(row["qualifying_best_lap_ms"]) if row["qualifying_best_lap_ms"] else None
            gap = max(-8.0, -100 * (lap_time / best - 1)) if lap_time is not None else None
            teams[team].append((driver, finish, quali, gap, mechanical_retirement(row)))
            ranked.append((driver, team))
            ratings.append(self.team_rating[team] + self.driver_rating[driver])

        rating = np.asarray(ratings)
        expectation = 1 / (1 + np.exp(-(rating[:, None] - rating[None, :])))
        outcome = (np.arange(len(rows))[:, None] < np.arange(len(rows))[None, :]).astype(float)
        np.fill_diagonal(outcome, 0.5)
        errors = (outcome - expectation).sum(axis=1) / width
        residual = {driver: float(value) for (driver, _), value in zip(ranked, errors)}
        for team, observations in teams.items():
            old_finish, old_qualifying, old_gap, old_failures = self.team_form.get(team, (0.5, 0.5, -1.5, 0.08))
            finish = mean(row[1] for row in observations)
            qualifying = mean_or((row[2] for row in observations), old_qualifying)
            gap = mean_or((row[3] for row in observations), old_gap)
            failures = mean(row[4] for row in observations)
            team_laps = [lap_pace[driver] for driver, *_ in observations if driver in lap_pace]
            if team_laps:
                self.team_lap_pace[team] = smoothed(self.team_lap_pace[team], mean(team_laps))
            self.team_form[team] = tuple(smoothed(old, new) for old, new in
                                        zip((old_finish, old_qualifying, old_gap, old_failures),
                                            (finish, qualifying, gap, failures)))
            circuit = team, race.circuit
            circuit_finish, circuit_qualifying, visits = self.circuit_form.get(circuit, (0.0, 0.0, 0))
            self.circuit_form[circuit] = (smoothed(circuit_finish, finish - old_finish),
                                          smoothed(circuit_qualifying, qualifying - old_qualifying), visits + 1)
            team_error = mean(residual[driver] for driver, *_ in observations)
            self.team_rating[team] += 1.5 * team_error
            for driver, race_finish, quali, _, _ in observations:
                previous_finish, previous_qualifying = self.driver_form.get(driver, (0.0, 0.0))
                self.driver_form[driver] = (
                    smoothed(previous_finish, race_finish - finish) if len(observations) > 1 else previous_finish,
                    smoothed(previous_qualifying, quali - qualifying)
                    if quali is not None and sum(o[2] is not None for o in observations) > 1 else previous_qualifying,
                )
                self.driver_rating[driver] += 1.0 * (residual[driver] - team_error)
                if len(team_laps) > 1 and driver in lap_pace:
                    self.driver_lap_pace[driver] = smoothed(
                        self.driver_lap_pace[driver], lap_pace[driver] - mean(team_laps),
                    )


def mean_or(values, fallback):
    available = [value for value in values if value is not None]
    return mean(available) if available else fallback


def prediction_rounds(races, lap_pace, include_season_openers=False):
    history = FormHistory()
    forecasts = []
    for index, race in enumerate(races[:-1]):
        if not index or races[index - 1].year != race.year:
            history.start_season()
        history.update(race, lap_pace.get(race.event_id, {}))
        if not include_season_openers and races[index + 1].year != race.year:
            continue
        target = races[index + 1]
        # Construct the entire input before looking at the target's results.
        entrants = [row for row in race.entries if row["race_result"] not in {"DNQ", "DNP", "DNPQ"}]
        features = np.array([history.vector(row, place, len(entrants), target.circuit)
                             for place, row in enumerate(entrants)])
        forecasts.append(PredictionRound(race, target, entrants,
                                         [row["driver_id"] for row in target.starters], features))
    return forecasts


def prepare_choices(rounds, columns, depth):
    max_field = max(len(race.entrants) for race in rounds)
    choices, selected = [], []
    for race in rounds:
        lookup = {driver: index for index, driver in enumerate(race.ids)}
        if depth is None and set(race.order) != lookup.keys():
            continue
        required = race.order if depth is None else race.order[:depth]
        if any(driver not in lookup for driver in required):
            continue
        remaining = list(range(len(lookup)))
        for driver in required:
            if len(remaining) < 2:
                break
            choices.append(race.features[remaining][:, columns])
            selected.append(remaining.index(lookup[driver]))
            remaining.remove(lookup[driver])
    if not choices:
        raise ValueError(f"No usable training races for a ranking of depth {depth}")
    mask = np.zeros((len(choices), max_field), dtype=bool)
    values = np.zeros((*mask.shape, len(columns)))
    for i, choice in enumerate(choices):
        values[i, :len(choice)] = choice
        mask[i, :len(choice)] = True
    actual = np.asarray(selected)
    return values, mask, actual


def standardization(rounds, columns):
    all_inputs = np.concatenate([race.features[:, columns] for race in rounds])
    center = all_inputs.mean(axis=0)
    scale = all_inputs.std(axis=0)
    scale[scale < 1e-8] = 1.0
    return center, scale


def newton_fit(size, evaluate, derivatives):
    beta = np.zeros(size)
    for _ in range(25):
        cost, probability = evaluate(beta)
        gradient, hessian = derivatives(beta, probability)
        if np.max(np.abs(gradient)) < 1e-7:
            break
        direction = np.linalg.solve(hessian, gradient)
        step = 1.0
        while step >= 1e-6 and evaluate(beta - step * direction)[0] >= cost:
            step *= 0.5
        if step < 1e-6:
            break
        beta -= step * direction
    return beta


def fit_model(rounds, columns, depth):
    center, scale = standardization(rounds, columns)
    x, valid, selected = prepare_choices(rounds, columns, depth)
    x = (x - center) / scale
    actual = x[np.arange(len(x)), selected].mean(axis=0)
    flattened = x.reshape(-1, len(columns))
    size = len(x)
    penalty = np.eye(len(columns)) * REGULARIZATION

    def evaluate(beta):
        scores = np.where(valid, x @ beta, -np.inf)
        best = scores.max(axis=1)
        weights = np.exp(scores - best[:, None])
        z = weights.sum(axis=1)
        cost = (best + np.log(z)).mean() - actual @ beta + 0.5 * beta @ penalty @ beta
        return cost, weights / z[:, None]

    def derivatives(beta, probability):
        moments = (probability[:, :, None] * x).sum(axis=1)
        gradient = moments.mean(axis=0) - actual + penalty @ beta
        second_moment = np.einsum("ij,i,ik->jk", flattened, probability.ravel(), flattened)
        first_moment = np.einsum("ij,ik->jk", moments, moments)
        hessian = (second_moment - first_moment) / size + penalty
        return gradient, hessian

    return center, scale, newton_fit(len(columns), evaluate, derivatives)


def finish_score(rank, field_size):
    return (field_size - rank) / (field_size - 1)


def sigmoid(values):
    return np.exp(-np.logaddexp(0, -values))


def fit_logistic(x, y, sample_weight=None, intercept=False):
    if sample_weight is None:
        sample_weight = np.ones(len(y))
    weights = sample_weight / sample_weight.sum()
    penalty = np.eye(x.shape[1]) * REGULARIZATION
    if intercept:
        penalty[0, 0] = 0

    def evaluate(beta):
        logits = np.einsum("ij,j->i", x, beta)
        loss = np.sum(weights * (np.logaddexp(0, logits) - y * logits)) + 0.5 * beta @ penalty @ beta
        return loss, sigmoid(logits)

    def derivatives(beta, scores):
        gradient = np.einsum("ij,i->j", x, weights * (scores - y)) + penalty @ beta
        hessian = np.einsum("ij,i,ik->jk", x, weights * scores * (1 - scores), x) + penalty
        return gradient, hessian

    return newton_fit(x.shape[1], evaluate, derivatives)


def fit_finish_score(rounds, columns):
    center, scale = standardization(rounds, columns)
    observations, targets = [], []
    for race in rounds:
        realized = {driver: rank for rank, driver in enumerate(race.order, start=1)}
        for driver, features in zip(race.ids, race.features[:, columns]):
            if driver in realized:
                observations.append(features)
                targets.append(finish_score(realized[driver], len(realized)))
    y = np.array(targets)
    inputs = (np.array(observations) - center) / scale
    x = np.column_stack((np.ones(len(inputs)), inputs))
    beta = fit_logistic(x, y, intercept=True)
    return center, scale, beta[1:], beta[0]


def fit_pairwise_rank(rounds, columns):
    center, scale = standardization(rounds, columns)
    differences, targets, weights = [], [], []
    for race in rounds:
        places = {driver: rank for rank, driver in enumerate(race.order)}
        matched = [(i, places[driver]) for i, driver in enumerate(race.ids) if driver in places]
        if len(matched) < 2:
            continue
        drivers, ranks = np.array(matched).T
        features = race.features[drivers][:, columns]
        left, right = np.triu_indices(len(matched), k=1)
        differences.append((features[left] - features[right]) / scale)
        targets.append((ranks[left] < ranks[right]).astype(float))
        weights.append(np.full(len(left), 1.0 / len(left)))
    if not differences:
        raise ValueError("No observed driver pairs for rank training")
    beta = fit_logistic(np.concatenate(differences), np.concatenate(targets), np.concatenate(weights))
    return center, scale, beta


def fit_win_probability_scale(rounds, columns, center, scale, beta):
    with_scores = [
        replace(race, features=(((race.features[:, columns] - center) / scale) @ beta)[:, None])
        for race in rounds
    ]
    _, spread, weight = fit_model(with_scores, (0,), 1)
    return max(0.0, float(weight[0] / spread[0]))


def evaluate_forecast(race, score, outside, win_probability_scale):
    order = np.argsort(-score, kind="stable")
    picks = [race.ids[index] for index in order]
    weights = np.exp(win_probability_scale * (score - score.max()))
    probs = weights / weights.sum() * (1 - outside)
    winner = race.order[0]
    covering = winner in race.ids
    p_winner = float(probs[race.ids.index(winner)]) if covering else outside
    actual = {driver: rank for rank, driver in enumerate(race.order, start=1)}
    stable = set(picks) == actual.keys()
    distances, pairwise = [], []
    if stable:
        realised = [actual[driver] for driver in picks]
        distances = [abs(rank - outcome) for rank, outcome in enumerate(realised, start=1)]
        pairwise = [a < b for j, a in enumerate(realised) for b in realised[j + 1:]]
    return picks, probs, {
        "winner_correct": int(picks[0] == winner),
        "actual_winner_probability": p_winner,
        "favorite_probability": float(probs[order[0]]),
        "winner_log_loss": -math.log(p_winner),
        "winner_brier": float(np.sum(probs ** 2)) + outside ** 2 + 1 - 2 * p_winner,
        "podium_set_correct": int(set(picks[:3]) == set(race.order[:3])),
        "podium_order_correct": int(picks[:3] == race.order[:3]),
        "podium_drivers_correct": len(set(picks[:3]) & set(race.order[:3])),
        "stable_roster": int(stable),
        "whole_order_correct": int(picks == race.order) if stable else None,
        "position_mae": mean(distances) if stable else None,
        "pairwise_order_accuracy": mean(pairwise) if stable else None,
    }


def expected_finishing_positions(scores):
    """Expected ranks in the Plackett–Luce ordering of the forecast field."""
    opponent_advantage = scores[None, :] - scores[:, None]
    chance_opponent_finishes_ahead = 1 / (1 + np.exp(-opponent_advantage))
    np.fill_diagonal(chance_opponent_finishes_ahead, 0)
    return 1 + chance_opponent_finishes_ahead.sum(axis=1)


METRICS = (
    "winner_correct", "actual_winner_probability", "favorite_probability", "winner_log_loss", "winner_brier",
    "podium_set_correct", "podium_order_correct", "podium_drivers_correct", "stable_roster",
    "whole_order_correct", "position_mae", "pairwise_order_accuracy", "finish_score_mae",
)


def backtest(rounds, first_test):
    outcomes, forecasts, coefficients = [], [], []
    for year in sorted({race.target.year for race in rounds if race.target.year >= first_test}):
        train = [race for race in rounds if year - TRAIN_YEARS <= race.target.year < year]
        test = [race for race in rounds if race.target.year == year]
        if not train:
            raise ValueError(f"No prior data for the {year} test season")
        missing_winners = sum(race.order[0] not in race.ids for race in train)
        outside = (missing_winners + 0.5) / (len(train) + 1)
        for model, (feature_names, depth) in MODELS.items():
            columns = tuple(FEATURES.index(feature) for feature in feature_names)
            if depth == FINISH_SCORE:
                center, scale, beta, intercept = fit_finish_score(train, columns)
            elif depth == PAIRWISE_RANK:
                center, scale, beta = fit_pairwise_rank(train, columns)
                intercept = 0.0
            else:
                center, scale, beta = fit_model(train, columns, depth)
                intercept = 0.0
            win_scale = (fit_win_probability_scale(train, columns, center, scale, beta)
                         if depth in (FINISH_SCORE, PAIRWISE_RANK) else 1.0)
            for feature, origin, spread, weight in zip(feature_names, center, scale, beta):
                coefficients.append({
                    "model": model, "test_season": year, "train_from": train[0].target.year,
                    "train_through": train[-1].target.year, "feature": feature,
                    "training_mean": float(origin), "training_stddev": float(spread), "weight": float(weight),
                    "intercept": float(intercept), "win_probability_scale": win_scale,
                })
            for race in test:
                logits = ((race.features[:, columns] - center) / scale) @ beta + intercept
                score = logits - logits.mean()
                picks, probabilities, metrics = evaluate_forecast(race, score, outside, win_scale)
                field_size = len(race.entrants)
                if depth == FINISH_SCORE:
                    predicted_percentiles = sigmoid(logits)
                    expected_positions = field_size - (field_size - 1) * predicted_percentiles
                else:
                    expected_positions = expected_finishing_positions(score)
                    predicted_percentiles = finish_score(expected_positions, field_size)
                event = {"model": model, "season": year, "issued_after_round": race.after.round,
                         "predicted_round": race.target.round, "event_id": race.target.event_id,
                         "grand_prix": race.target.name}
                actual = {driver: rank for rank, driver in enumerate(race.order, start=1)}
                observed_percentiles = {
                    driver: finish_score(rank, len(actual)) for driver, rank in actual.items()
                }
                metrics["finish_score_mae"] = mean(
                    abs(float(predicted) - observed_percentiles[driver])
                    for driver, predicted in zip(race.ids, predicted_percentiles)
                ) if metrics["stable_roster"] else None
                outcomes.append({**event, **metrics})
                position = {driver: rank for rank, driver in enumerate(picks, start=1)}
                for entry, strength, expected, percentile, probability in zip(
                    race.entrants, score, expected_positions, predicted_percentiles, probabilities,
                ):
                    driver = entry["driver_id"]
                    forecasts.append({**event, "driver_id": driver, "driver": entry["driver"],
                                      "team": entry["team"], "ranking_score": float(strength),
                                      "forecast_rank": position[driver], "expected_finish_rank": float(expected),
                                      "forecast_finish_score": float(percentile),
                                      "actual_finish_score": observed_percentiles.get(driver),
                                      "win_probability": float(probability), "actual_rank": actual.get(driver)})
                forecasts.append({**event, "driver_id": "__other__", "driver": "Other driver", "team": "",
                                  "ranking_score": None, "forecast_rank": None, "expected_finish_rank": None,
                                  "forecast_finish_score": None, "actual_finish_score": None,
                                  "win_probability": outside,
                                  "actual_rank": 1 if race.order[0] not in race.ids else None})
    return outcomes, forecasts, coefficients


def summarize(rows, by_year):
    groups = defaultdict(list)
    for row in rows:
        groups[row["model"], row["season"] if by_year else "all"].append(row)
    for (model, year), group in groups.items():
        summary = {"model": model, "season": year, "races": len(group),
                   "stable_roster_races": sum(r["stable_roster"] for r in group)}
        summary.update({key: mean_or((r[key] for r in group), None) for key in METRICS})
        if not by_year:
            wins = Counter()
            season_size = Counter()
            for row in group:
                wins[row["season"]] += row["winner_correct"]
                season_size[row["season"]] += 1
            years = sorted(season_size)
            samples = np.random.default_rng(2026).integers(len(years), size=(10_000, len(years)))
            scores = (np.array([wins[season] for season in years])[samples].sum(axis=1)
                      / np.array([season_size[season] for season in years])[samples].sum(axis=1))
            low, high = np.quantile(scores, [0.025, 0.975])
            summary["winner_accuracy_ci95_low"] = float(low)
            summary["winner_accuracy_ci95_high"] = float(high)
        yield summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "analysis" / "race-prediction")
    parser.add_argument("--first-test", type=int, default=TEST_START)
    args = parser.parse_args()

    races = load_races(args.data_dir)
    rounds = prediction_rounds(races, load_race_lap_pace(args.data_dir, races))
    outcomes, forecasts, coefficients = backtest(rounds, args.first_test)
    if not outcomes:
        parser.error("no forecast rounds in the requested test period")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    summary = list(summarize(outcomes, False))
    for name, rows in (
        ("summary.csv", summary),
        ("by-season.csv", list(summarize(outcomes, True))),
        ("by-race.csv", outcomes),
        ("forecasts.csv", forecasts),
        ("coefficients.csv", coefficients),
    ):
        write_table(args.output_dir / name, tuple(rows[0]), rows)
    for row in summary:
        print(f"{row['model']} | {row['races']} races | winner {row['winner_correct']:.1%} | "
              f"podium {row['podium_set_correct']:.1%} / {row['podium_order_correct']:.1%} ordered | "
              f"position MAE {row['position_mae']:.2f} | log loss {row['winner_log_loss']:.3f}")


if __name__ == "__main__":
    main()
