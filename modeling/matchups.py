"""Prepare career head-to-head data using only races completed by each cutoff."""

from collections import Counter, defaultdict, deque
from itertools import combinations
from math import exp2, log1p

from .driver_context import completed_races

MATCHUPS_FILE = "race_rank_matchups.csv"
HEAD_TO_HEAD_MODEL = "linear-head-to-head"
XGBOOST_HEAD_TO_HEAD_MODEL = "xgboost-head-to-head"
XGBOOST_CONTEXT_MODEL = "xgboost-head-to-head-context"
XGBOOST_FORM_MODEL = "xgboost-head-to-head-form"
XGBOOST_FULL_MODEL = "xgboost-head-to-head-full"
XGBOOST_TEAMS_MODEL = "xgboost-head-to-head-teams"
XGBOOST_ALL_MODEL = "xgboost-head-to-head-all"
XGBOOST_RECENCY_MODEL = "xgboost-head-to-head-recency"
XGBOOST_DYNAMICS_MODEL = "xgboost-head-to-head-dynamics"
XGBOOST_DYNAMICS_RECENCY_MODEL = "xgboost-head-to-head-dynamics-recency"
XGBOOST_DYNAMICS_DEEP_MODEL = "xgboost-head-to-head-dynamics-deep"
XGBOOST_DYNAMICS_AUC_MODEL = "xgboost-head-to-head-dynamics-auc"
DEFAULT_FORECAST_MODEL = XGBOOST_DYNAMICS_AUC_MODEL
FORECAST_RECENT_MEETINGS = 20
XGBOOST_RELIABILITY_MODEL = "xgboost-head-to-head-reliability"
XGBOOST_FRONT_WEIGHTED_MODEL = "xgboost-head-to-head-front-weighted"
WINNER_PROFILE_MODELS = ("linear-winner-profile", "xgboost-winner-profile", "xgboost-team-winner")
WINNER_MODELS = ("linear-winner", "xgboost-winner", "xgboost-winner-recent", *WINNER_PROFILE_MODELS)
FORECAST_TARGET_MODELS = (*WINNER_MODELS, XGBOOST_FRONT_WEIGHTED_MODEL)
XGBOOST_DYNAMICS_MODELS = (XGBOOST_DYNAMICS_MODEL, XGBOOST_DYNAMICS_RECENCY_MODEL,
                           XGBOOST_DYNAMICS_DEEP_MODEL, XGBOOST_DYNAMICS_AUC_MODEL, XGBOOST_RELIABILITY_MODEL,
                           XGBOOST_FRONT_WEIGHTED_MODEL)
XGBOOST_AUC_MODELS = (XGBOOST_RECENCY_MODEL, *XGBOOST_DYNAMICS_MODELS)
XGBOOST_RECENCY_MODELS = {XGBOOST_RECENCY_MODEL, XGBOOST_DYNAMICS_RECENCY_MODEL}
XGBOOST_FEATURE_MODELS = (XGBOOST_CONTEXT_MODEL, XGBOOST_FORM_MODEL, XGBOOST_FULL_MODEL)
XGBOOST_CONSTRUCTOR_MODELS = (XGBOOST_TEAMS_MODEL, XGBOOST_ALL_MODEL)
XGBOOST_HEAD_TO_HEAD_MODELS = (XGBOOST_HEAD_TO_HEAD_MODEL, *XGBOOST_FEATURE_MODELS,
                              *XGBOOST_CONSTRUCTOR_MODELS, *XGBOOST_AUC_MODELS)
SEQUENCE_HEAD_TO_HEAD_MODELS = ("gru-head-to-head", "tcn-head-to-head", "gru-head-to-head-context",
                               "tcn-head-to-head-context", "transformer-head-to-head",
                               "transformer-head-to-head-context")
HEAD_TO_HEAD_MODELS = (HEAD_TO_HEAD_MODEL, *XGBOOST_HEAD_TO_HEAD_MODELS, *SEQUENCE_HEAD_TO_HEAD_MODELS)
CONTEXT_HEAD_TO_HEAD_MODELS = ({model for model in HEAD_TO_HEAD_MODELS if model.endswith("-context")}
                               | {XGBOOST_FULL_MODEL, XGBOOST_ALL_MODEL, *XGBOOST_AUC_MODELS, *WINNER_MODELS})
FORM_HEAD_TO_HEAD_MODELS = {XGBOOST_FORM_MODEL, XGBOOST_FULL_MODEL, XGBOOST_ALL_MODEL, *XGBOOST_AUC_MODELS, *WINNER_MODELS}
DEFAULT_RECENT_MEETINGS = 5
PREPARED_RECENT_MEETINGS = 30
HISTORICAL_PROBABILITY = "historical_driver_1_ahead_probability"
PAIR_FIELDS = ("event_id", "driver_1_id", "driver_2_id", "driver_1_wins", "driver_2_wins", HISTORICAL_PROBABILITY)
CONTEXT_FIELDS = ("same_constructor", "career_meetings_log", "meeting_freshness", "recent_weighted_edge", "signed_streak")


def default_recent_meetings(model):
    return FORECAST_RECENT_MEETINGS if model == DEFAULT_FORECAST_MODEL else DEFAULT_RECENT_MEETINGS


def meeting_fields(meetings):
    events = tuple(f"meeting_event_id_lag_{lag}" for lag in range(1, meetings + 1))
    results = tuple(f"driver_1_ahead_lag_{lag}" for lag in range(1, meetings + 1))
    return events, results


def matchup_context(row, event_fields, outcomes, cutoff, same_constructor):
    meetings = int(row["driver_1_wins"]) + int(row["driver_2_wins"])
    ages = [cutoff - int(row[key]) for key in event_fields if row[key]]
    if not ages:
        return same_constructor, log1p(meetings) / 5, 0, 0, 0
    if ages[0] < 0:
        raise ValueError("A matchup meeting follows its forecast cutoff")
    weights = [exp2(-(age - ages[0]) / 10) for age in ages]
    weighted_edge = sum(w * outcome for w, outcome in zip(weights, outcomes)) / sum(weights)
    streak = 0
    for outcome in outcomes[:5]:
        if outcome != outcomes[0]:
            break
        streak += outcome
    return same_constructor, log1p(meetings) / 5, exp2(-ages[0] / 10), weighted_edge, streak / 5


def completed_orders(path, non_starters):
    for event, drivers in completed_races(path, non_starters):
        yield event, {driver: row["race_rank"] for driver, row in drivers.items()}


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
