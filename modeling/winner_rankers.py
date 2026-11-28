"""Fit one winner choice per historical Grand Prix."""

import numpy as np


def examples(training):
    inputs, targets, races = [], [], []
    for race in training:
        if not race.outcome or race.outcome[0] not in race.drivers:
            continue
        inputs.append(race.inputs[:, :-1])
        labels = np.zeros(len(race.drivers))
        labels[race.drivers.index(race.outcome[0])] = 1
        targets.append(labels)
        races.append(race)
    sizes = np.array([len(row) for row in targets])
    starts = np.r_[0, np.cumsum(sizes)[:-1]]
    return np.concatenate(inputs), np.concatenate(targets), sizes, starts, races


def within_race(scores, sizes, starts):
    shifted = scores - np.repeat(np.maximum.reduceat(scores, starts), sizes)
    values = np.exp(shifted)
    total = np.add.reduceat(values, starts)
    return shifted, total, values / np.repeat(total, sizes)


def fit_linear_winner(training, forecast):
    from scipy.optimize import minimize

    from .rankers import LINEAR_PENALTY, feature_scaling

    center, scale = feature_scaling(training)
    values, actual, sizes, starts, _ = examples(training)
    values = (values - center) / scale
    width = values.shape[1]

    def objective(beta):
        scores = np.einsum("ij,j->i", values, beta)
        shifted, total, probabilities = within_race(scores, sizes, starts)
        loss = (np.log(total).sum() - np.sum(actual * shifted)) / len(sizes)
        gradient = np.einsum("ij,i->j", values, (probabilities - actual) / len(sizes))
        return (loss + 0.5 * LINEAR_PENALTY * np.sum(beta * beta),
                gradient + LINEAR_PENALTY * beta)

    result = minimize(objective, np.zeros(width), jac=True, method="L-BFGS-B",
                      options={"gtol": 1e-6, "maxiter": 100})
    if not result.success:
        raise RuntimeError(f"Linear winner fit did not converge: {result.message}")
    return np.einsum("ij,j->i", (forecast.inputs[:, :-1] - center) / scale, result.x)


def fit_choice_tree(inputs, actual, sizes, starts, weights, forecast):
    import xgboost as xgb

    from .rankers import TREE_BINS, TREE_PARAMS, TREE_ROUNDS

    weight = np.repeat(weights / weights.mean(), sizes)

    def objective(scores, _):
        _, _, probabilities = within_race(scores.astype(np.float64), sizes, starts)
        gradient = weight * (probabilities - actual)
        hessian = weight * np.maximum(2 * probabilities * (1 - probabilities), 1e-6)
        return gradient, hessian

    matrix = xgb.QuantileDMatrix(inputs, label=actual, max_bin=TREE_BINS, nthread=1)
    params = {**TREE_PARAMS, "base_score": 0, "disable_default_eval_metric": 1, "max_depth": 2,
              "min_child_weight": 2}
    fitted = xgb.train(params, matrix, obj=objective, num_boost_round=TREE_ROUNDS)
    return fitted.inplace_predict(forecast, predict_type="margin")


def fit_tree_winner(training, forecast, recent=False):
    inputs, actual, sizes, starts, races = examples(training)
    weight = np.ones(len(races))
    if recent:
        ages = np.array([int(forecast.after_event_id) - int(race.event_id) for race in races])
        weight = np.exp2(-ages / 24)
    return fit_choice_tree(inputs, actual, sizes, starts, weight, forecast.inputs[:, :-1])


def constructor_groups(race):
    teams = {}
    for index, name in enumerate(race.teams):
        teams.setdefault(name, []).append(index)
    driver_values = race.inputs[:, :-1]
    groups = list(teams.values())
    features = [np.concatenate((driver_values[members].mean(axis=0), driver_values[members].max(axis=0)))
                for members in groups]
    return groups, np.stack(features)


def fit_team_winner(training, forecast):
    team_training, driver_training = [], []
    for race in training:
        if not race.outcome or race.outcome[0] not in race.drivers:
            continue
        winner = race.drivers.index(race.outcome[0])
        teams, values = constructor_groups(race)
        winning_team = next(i for i, members in enumerate(teams) if winner in members)
        members = teams[winning_team]
        team_training.append((values, np.arange(len(teams)) == winning_team))
        if len(members) > 1:
            driver_training.append((race.inputs[members, :-1], np.asarray(members) == winner))

    def predict(choices, features):
        values, target = zip(*choices)
        sizes = np.array([len(rows) for rows in values])
        starts = np.r_[0, np.cumsum(sizes)[:-1]]
        return fit_choice_tree(np.concatenate(values), np.concatenate(target).astype(float), sizes, starts,
                               np.ones(len(sizes)), features).astype(np.float64)

    teams, values = constructor_groups(forecast)
    team_scores = predict(team_training, values)
    driver_scores = predict(driver_training, forecast.inputs[:, :-1])
    combined = np.empty_like(driver_scores)
    for members, team_score in zip(teams, team_scores):
        within_team = driver_scores[members]
        combined[members] = team_score + within_team - np.logaddexp.reduce(within_team)
    return combined
