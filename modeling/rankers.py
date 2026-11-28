"""Fit a driver scoring function within a rolling window of completed races."""

from dataclasses import replace

import numpy as np

from .circuit_pace import (CIRCUIT_PACE_LINEAR_MODELS, CIRCUIT_PACE_MODELS, CIRCUIT_PACE_TEAM_WINNER,
                           CIRCUIT_PACE_TREE_WINNER, CIRCUIT_PACE_WINNER)
from .matchups import (HEAD_TO_HEAD_MODEL, HEAD_TO_HEAD_MODELS, SEQUENCE_HEAD_TO_HEAD_MODELS, WINNER_MODELS,
                       XGBOOST_DYNAMICS_AUC_MODEL, XGBOOST_DYNAMICS_DEEP_MODEL, XGBOOST_FRONT_WEIGHTED_MODEL,
                       XGBOOST_HEAD_TO_HEAD_MODELS,
                       XGBOOST_RECENCY_MODELS, XGBOOST_RELIABILITY_MODEL)

INDIVIDUAL_MODELS = ("last-race", "linear-pairwise", "xgboost", "xgboost-history", "rnn", "lstm", "transformer")
MODELS = (*INDIVIDUAL_MODELS, *HEAD_TO_HEAD_MODELS, *WINNER_MODELS, *CIRCUIT_PACE_MODELS)
SEQUENCE_MODELS = {"rnn", "lstm", "transformer"}
SEED = 2026
LINEAR_PENALTY = 0.035
TREE_ROUNDS = 48
TREE_BINS = 64
TREE_PARAMS = {
    "tree_method": "hist", "max_bin": TREE_BINS, "max_depth": 3, "eta": 0.08,
    "min_child_weight": 6, "lambda": 4, "seed": SEED, "nthread": 1,
}
NEURAL_STEPS = 48
RACES_PER_BATCH = 8
HIDDEN = 16


def feature_scaling(training):
    features = np.concatenate([race.inputs[:, :-1] for race in training]).astype(np.float64)
    center = features.mean(axis=0)
    scale = features.std(axis=0)
    scale[scale < 1e-8] = 1
    return center, scale


def sigmoid(logits):
    return np.exp(-np.logaddexp(0, -logits))


def observed_pairs(race):
    candidates = {driver: i for i, driver in enumerate(race.drivers)}
    observed = np.array([candidates[driver] for driver in race.outcome if driver in candidates], dtype=int)
    left, right = np.triu_indices(len(observed), k=1)
    return observed[left], observed[right]


def training_differences(training, scale, with_matchups, race_weights=None, winner_weight=1):
    rows, weights = [], []
    for i, race in enumerate(training):
        left, right = observed_pairs(race)
        if not len(left):
            continue
        pair_differences = (race.inputs[left, :-1] - race.inputs[right, :-1]) / scale
        if with_matchups:
            pair_differences = np.column_stack((pair_differences, race.matchups[left, right]))
        rows.append(pair_differences)
        weight = race_weights[i] if race_weights is not None else 1
        if winner_weight != 1 and race.outcome[0] in race.drivers:
            winner = race.drivers.index(race.outcome[0])
            importance = np.where(left == winner, winner_weight, 1)
            weights.append(weight * importance / importance.sum())
        else:
            weights.append(np.full(len(left), weight / len(left)))
    return np.concatenate(rows), np.concatenate(weights) / len(rows)


def matchup_inputs(race, features):
    differences = features[:, None, :] - features[None, :, :]
    return np.concatenate((differences, race.matchups), axis=2)


def fit_linear(training, forecast, with_matchups=False):
    from scipy.optimize import minimize

    center, scale = feature_scaling(training)
    differences, sample_weight = training_differences(training, scale, with_matchups)

    def objective(beta):
        margins = np.einsum("ij,j->i", differences, beta)
        value = np.dot(sample_weight, np.logaddexp(0, -margins)) + 0.5 * LINEAR_PENALTY * np.dot(beta, beta)
        gradient = -np.einsum("ij,i->j", differences, sample_weight * sigmoid(-margins))
        return value, gradient + LINEAR_PENALTY * beta

    result = minimize(objective, np.zeros(differences.shape[1]), jac=True, method="L-BFGS-B",
                      options={"gtol": 1e-6, "maxiter": 100})
    if not result.success:
        raise RuntimeError(f"Linear pairwise fit did not converge: {result.message}")
    features = (forecast.inputs[:, :-1] - center) / scale
    if with_matchups:
        return np.einsum("ijk,k->ij", matchup_inputs(forecast, features), result.x)
    return np.einsum("ij,j->i", features, result.x)


def fit_tree(training, forecast, with_history):
    import xgboost as xgb

    def inputs(race):
        return race.history.reshape(len(race.drivers), -1) if with_history else race.inputs[:, :-1]

    x, relevant, groups = [], [], []
    for race in training:
        ranks = {driver: i for i, driver in enumerate(race.outcome)}
        matches = [(i, ranks[d]) for i, d in enumerate(race.drivers) if d in ranks]
        if len(matches) < 2:
            continue
        drivers, places = np.array(matches).T
        x.append(inputs(race)[drivers])
        relevant.append(len(ranks) - places - 1)
        groups.append(len(matches))

    matrix = xgb.QuantileDMatrix(np.concatenate(x), label=np.concatenate(relevant), group=groups,
                                max_bin=TREE_BINS, nthread=1)
    model = xgb.train({
        **TREE_PARAMS, "objective": "rank:pairwise",
        "lambdarank_pair_method": "mean", "lambdarank_num_pair_per_sample": 8,
    }, matrix, num_boost_round=TREE_ROUNDS)
    return model.inplace_predict(inputs(forecast))


def fit_matchup_tree(training, forecast, recency=False, deeper=False, rank_for_auc=False, winner_weight=1):
    import xgboost as xgb

    center, scale = feature_scaling(training)
    race_weights = None
    if recency:
        ages = np.array([int(forecast.after_event_id) - int(race.event_id) for race in training])
        race_weights = np.exp2(-ages / 36)
    differences, weights = training_differences(training, scale, with_matchups=True, race_weights=race_weights,
                                                 winner_weight=winner_weight)
    positive, negative = differences, -differences
    if forecast.matchup_context is not None:
        forward, reverse = [], []
        for race in training:
            left, right = observed_pairs(race)
            forward.append(race.matchup_context[left, right])
            reverse.append(race.matchup_context[right, left])
        positive = np.column_stack((positive, np.concatenate(forward)))
        negative = np.column_stack((negative, np.concatenate(reverse)))
    inputs = np.concatenate((positive, negative), dtype=np.float32)
    labels = np.repeat((1, 0), len(differences))
    params = {**TREE_PARAMS, "objective": "binary:logistic"}
    if rank_for_auc:
        # Each race group contains both orientations of its observed matchups.
        # Ranking the positive examples ahead of the negative ones targets within-race discrimination.
        counts = [len(observed_pairs(race)[0]) for race in training]
        edges = np.concatenate(([0], np.cumsum(counts)))
        grouped = []
        for start, end in zip(edges, edges[1:]):
            if end > start:
                indices = np.arange(start, end)
                grouped.extend((indices, indices + len(differences)))
        order = np.concatenate(grouped)
        groups = [2 * count for count in counts if count]
        matrix = xgb.QuantileDMatrix(inputs[order], label=labels[order], group=groups, max_bin=TREE_BINS, nthread=1)
        params.update({"objective": "rank:pairwise", "lambdarank_pair_method": "mean",
                       "lambdarank_num_pair_per_sample": 4})
    else:
        matrix = xgb.QuantileDMatrix(inputs, label=labels, weight=np.tile(weights / weights.mean(), 2),
                                    max_bin=TREE_BINS, nthread=1)
    rounds = TREE_ROUNDS
    if deeper:
        params.update({"max_depth": 4, "eta": 0.06, "min_child_weight": 8, "lambda": 6})
        rounds = 72
    model = xgb.train(params, matrix, num_boost_round=rounds)

    features = (forecast.inputs[:, :-1] - center) / scale
    pairs = matchup_inputs(forecast, features)
    if forecast.matchup_context is not None:
        pairs = np.concatenate((pairs, forecast.matchup_context), axis=2)
    pairs = pairs.astype(np.float32)
    size, _, width = pairs.shape
    margins = model.inplace_predict(pairs.reshape(-1, width), predict_type="margin")
    directed = margins.astype(np.float64).reshape(size, size)
    # Reversing driver order must reverse the log-odds of finishing ahead.
    return (directed - directed.T) / 2


def fit_reliability_matchup(training, forecast):
    import xgboost as xgb

    inputs, labels, weights = [], [], []
    for race in training:
        actual = set(race.outcome)
        observed = [i for i, driver in enumerate(race.drivers) if driver in actual]
        if observed:
            inputs.append(race.inputs[observed, :-1])
            labels.extend(int(race.drivers[i] in race.classified) for i in observed)
            weights.extend([1 / len(observed)] * len(observed))
    weight = np.asarray(weights)
    matrix = xgb.QuantileDMatrix(np.concatenate(inputs), label=labels, weight=weight / weight.mean(),
                                max_bin=TREE_BINS, nthread=1)
    model = xgb.train({**TREE_PARAMS, "objective": "binary:logistic", "max_depth": 2}, matrix,
                      num_boost_round=TREE_ROUNDS)
    p = model.inplace_predict(forecast.inputs[:, :-1]).astype(np.float64)

    conditional = [replace(race, outcome=[driver for driver in race.outcome if driver in race.classified])
                   for race in training]
    both_finish = sigmoid(fit_matchup_tree(conditional, forecast))
    finish_a, finish_b = p[:, None], p[None, :]
    ahead = (finish_a * (1 - finish_b) + finish_a * finish_b * both_finish
             + 0.5 * (1 - finish_a) * (1 - finish_b))
    ahead = np.clip(ahead, 1e-10, 1 - 1e-10)
    margins = np.log(ahead) - np.log1p(-ahead)
    return (margins - margins.T) / 2


def normalized_history(race, center, scale):
    known = race.history[:, :, -1:]
    values = np.where(known, (race.history[:, :, :-1] - center) / scale, 0)
    return np.concatenate((values, known), axis=2).astype(np.float32)


def fit_neural(training, forecast, architecture):
    import torch
    from torch import nn
    from torch.nn.functional import binary_cross_entropy_with_logits

    from .dataset import HISTORY_LENGTH, matched_ranks

    class SequenceRanker(nn.Module):
        def __init__(self, feature_count):
            super().__init__()
            if architecture == "transformer":
                self.projection = nn.Linear(feature_count, HIDDEN)
                self.position = nn.Parameter(torch.zeros(HISTORY_LENGTH, HIDDEN))
                self.encoder = nn.TransformerEncoderLayer(
                    d_model=HIDDEN, nhead=2, dim_feedforward=32, dropout=0, batch_first=True,
                )
            else:
                layer = nn.RNN if architecture == "rnn" else nn.LSTM
                self.encoder = layer(feature_count, HIDDEN, batch_first=True)
            self.output = nn.Linear(HIDDEN + feature_count, 1)

        def forward(self, sequence):
            if architecture == "transformer":
                encoded = self.encoder(self.projection(sequence) + self.position)
            else:
                encoded, _ = self.encoder(sequence)
            combined = torch.cat((encoded[:, -1], sequence[:, -1]), dim=-1)
            return self.output(combined).squeeze(-1)

    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    center, scale = feature_scaling(training)
    cases = [race for race in training if np.count_nonzero(matched_ranks(race)) >= 2]
    field_size = max(len(race.drivers) for race in cases)
    histories = np.zeros((len(cases), field_size, *forecast.history.shape[1:]), dtype=np.float32)
    ranks = np.zeros((len(cases), field_size), dtype=np.int64)
    for i, race in enumerate(cases):
        size = len(race.drivers)
        histories[i, :size] = normalized_history(race, center, scale)
        ranks[i, :size] = matched_ranks(race)

    sequences = torch.from_numpy(histories)
    rank = torch.from_numpy(ranks)
    model = SequenceRanker(histories.shape[-1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.009, weight_decay=0.01)
    left, right = torch.triu_indices(field_size, field_size, offset=1)
    for _ in range(NEURAL_STEPS):
        batch = torch.randint(len(cases), (RACES_PER_BATCH,))
        sampled = sequences[batch]
        real = rank[batch]
        scores = model(sampled.flatten(0, 1)).reshape(len(batch), field_size)
        left_rank, right_rank = real[:, left], real[:, right]
        valid = (left_rank > 0) & (right_rank > 0)
        losses = binary_cross_entropy_with_logits(
            scores[:, left] - scores[:, right], (left_rank < right_rank).float(), reduction="none",
        )
        loss = ((losses * valid).sum(dim=1) / valid.sum(dim=1)).mean()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

    model.eval()
    with torch.no_grad():
        return model(torch.from_numpy(normalized_history(forecast, center, scale))).numpy()


def fit_scores(model, training, forecast):
    if model == CIRCUIT_PACE_TEAM_WINNER:
        from .winner_rankers import fit_team_winner

        return fit_team_winner(training, forecast)
    if model == CIRCUIT_PACE_TREE_WINNER:
        from .winner_rankers import fit_tree_winner

        return fit_tree_winner(training, forecast)
    if model in CIRCUIT_PACE_LINEAR_MODELS:
        from .winner_rankers import fit_linear_winner

        # Match the training races across objectives. A winner-choice race
        # contributes a label only when the winner was in the forecast roster.
        comparable = [race for race in training if race.outcome[0] in race.drivers]
        if model == CIRCUIT_PACE_WINNER:
            return fit_linear_winner(comparable, forecast)
        return fit_linear(comparable, forecast)
    if model in WINNER_MODELS:
        from .winner_rankers import fit_linear_winner, fit_team_winner, fit_tree_winner

        if model in ("linear-winner", "linear-winner-profile"):
            return fit_linear_winner(training, forecast)
        if model == "xgboost-team-winner":
            return fit_team_winner(training, forecast)
        return fit_tree_winner(training, forecast, recent=model == "xgboost-winner-recent")
    if model == "last-race":
        return forecast.inputs[:, 0]
    if model == "linear-pairwise":
        return fit_linear(training, forecast)
    if model in ("xgboost", "xgboost-history"):
        return fit_tree(training, forecast, model == "xgboost-history")
    if model in SEQUENCE_MODELS:
        return fit_neural(training, forecast, model)
    raise ValueError(f"Unknown ranker {model}")


def forecast_field(model, training, forecast):
    size = len(forecast.drivers)
    winner_probabilities = None
    if model == HEAD_TO_HEAD_MODEL:
        differences = fit_linear(training, forecast, with_matchups=True)
    elif model == XGBOOST_RELIABILITY_MODEL:
        differences = fit_reliability_matchup(training, forecast)
    elif model in XGBOOST_HEAD_TO_HEAD_MODELS:
        differences = fit_matchup_tree(training, forecast, recency=model in XGBOOST_RECENCY_MODELS,
                                       deeper=model == XGBOOST_DYNAMICS_DEEP_MODEL,
                                       rank_for_auc=model == XGBOOST_DYNAMICS_AUC_MODEL,
                                       winner_weight=4 if model == XGBOOST_FRONT_WEIGHTED_MODEL else 1)
    elif model in SEQUENCE_HEAD_TO_HEAD_MODELS:
        from .sequence_matchups import fit_sequence_matchups

        differences = fit_sequence_matchups(training, forecast, model.split("-", 1)[0])
    else:
        scores = np.asarray(fit_scores(model, training, forecast), dtype=np.float64)
        if scores.shape != (size,):
            raise ValueError(f"{model} produced invalid scores for event {forecast.event_id}")
        centered = scores - scores.mean()
        differences = centered[:, None] - centered[None, :]
        if model in (CIRCUIT_PACE_WINNER, CIRCUIT_PACE_TREE_WINNER, CIRCUIT_PACE_TEAM_WINNER):
            winner_probabilities = np.exp(scores - np.logaddexp.reduce(scores))
    if not np.isfinite(differences).all():
        raise ValueError(f"{model} produced invalid scores for event {forecast.event_id}")
    ahead = sigmoid(-differences)
    np.fill_diagonal(ahead, 0)
    expected = 1 + ahead.sum(axis=1)
    beat_fraction = (size - expected) / (size - 1)
    if model in HEAD_TO_HEAD_MODELS:
        centered = beat_fraction - beat_fraction.mean()
    order = np.argsort(-centered, kind="stable")
    rows = [
        {
            "driver_id": forecast.drivers[i], "team_id": forecast.teams[i], "forecast_rank": rank,
            "ranking_score": float(centered[i]), "implied_beat_fraction": float(beat_fraction[i]),
        }
        for rank, i in enumerate(order, start=1)
    ]
    if winner_probabilities is not None:
        for row, index in zip(rows, order):
            row["win_probability"] = float(winner_probabilities[index])
    return rows, ahead.T


def score_field(model, training, forecast):
    rows, _ = forecast_field(model, training, forecast)
    return rows
