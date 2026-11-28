"""Fit a driver scoring function within a rolling window of completed races."""

import numpy as np

from .matchups import HEAD_TO_HEAD_MODEL

DEFAULT_MODELS = ("last-race", "linear-pairwise", "xgboost", "xgboost-history", "rnn", "lstm", "transformer")
MODELS = (*DEFAULT_MODELS, HEAD_TO_HEAD_MODEL)
SEQUENCE_MODELS = {"rnn", "lstm", "transformer"}
SEED = 2026
LINEAR_PENALTY = 0.035
TREE_ROUNDS = 48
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


def fit_linear(training, forecast, with_matchups=False):
    from scipy.optimize import minimize

    center, scale = feature_scaling(training)
    rows, weights = [], []
    for race in training:
        candidates = {driver: i for i, driver in enumerate(race.drivers)}
        observed = np.array([candidates[driver] for driver in race.outcome if driver in candidates])
        if len(observed) < 2:
            continue
        ordered = race.inputs[observed, :-1]
        left, right = np.triu_indices(len(ordered), k=1)
        pair_differences = (ordered[left] - ordered[right]) / scale
        if with_matchups:
            pair_differences = np.column_stack((pair_differences, race.matchups[observed[left], observed[right]]))
        rows.append(pair_differences)
        weights.append(np.full(len(left), 1 / len(left)))
    differences = np.concatenate(rows)
    sample_weight = np.concatenate(weights) / len(rows)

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
        pair_differences = features[:, None, :] - features[None, :, :]
        inputs = np.concatenate((pair_differences, forecast.matchups), axis=2)
        return np.einsum("ijk,k->ij", inputs, result.x)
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
                                max_bin=64, nthread=1)
    model = xgb.train({
        "objective": "rank:pairwise", "tree_method": "hist", "max_bin": 64, "max_depth": 3,
        "eta": 0.08, "min_child_weight": 6, "lambda": 4, "seed": SEED, "nthread": 1,
        "lambdarank_pair_method": "mean", "lambdarank_num_pair_per_sample": 8,
    }, matrix, num_boost_round=TREE_ROUNDS)
    return model.inplace_predict(inputs(forecast))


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
    if model == HEAD_TO_HEAD_MODEL:
        differences = fit_linear(training, forecast, with_matchups=True)
    else:
        scores = np.asarray(fit_scores(model, training, forecast), dtype=np.float64)
        if scores.shape != (size,):
            raise ValueError(f"{model} produced invalid scores for event {forecast.event_id}")
        centered = scores - scores.mean()
        differences = centered[:, None] - centered[None, :]
    if not np.isfinite(differences).all():
        raise ValueError(f"{model} produced invalid scores for event {forecast.event_id}")
    ahead = sigmoid(-differences)
    np.fill_diagonal(ahead, 0)
    expected = 1 + ahead.sum(axis=1)
    beat_fraction = (size - expected) / (size - 1)
    if model == HEAD_TO_HEAD_MODEL:
        centered = beat_fraction - beat_fraction.mean()
    order = np.argsort(-centered, kind="stable")
    rows = [
        {
            "driver_id": forecast.drivers[i], "team_id": forecast.teams[i], "forecast_rank": rank,
            "ranking_score": float(centered[i]), "implied_beat_fraction": float(beat_fraction[i]),
        }
        for rank, i in enumerate(order, start=1)
    ]
    return rows, ahead.T


def score_field(model, training, forecast):
    rows, _ = forecast_field(model, training, forecast)
    return rows
