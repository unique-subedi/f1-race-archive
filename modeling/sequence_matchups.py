"""Fit shared driver sequence encoders with a direct matchup probability head."""

import numpy as np

from .dataset import HISTORY_LENGTH, matched_ranks
from .rankers import HIDDEN, NEURAL_STEPS, RACES_PER_BATCH, SEED, feature_scaling, normalized_history


def pair_channels(race):
    if race.matchup_context is None:
        return race.matchups
    return np.concatenate((race.matchups, race.matchup_context), axis=2)


def fit_sequence_matchups(training, forecast, architecture):
    import torch
    from torch import nn
    from torch.nn import functional as F

    class MatchupRanker(nn.Module):
        def __init__(self, features, pair_features):
            super().__init__()
            if architecture == "gru":
                self.encoder = nn.GRU(features, HIDDEN, batch_first=True)
            elif architecture == "transformer":
                self.projection = nn.Linear(features, HIDDEN)
                self.position = nn.Parameter(torch.zeros(HISTORY_LENGTH, HIDDEN))
                self.encoder = nn.TransformerEncoderLayer(d_model=HIDDEN, nhead=2, dim_feedforward=32,
                                                          dropout=0, batch_first=True)
            else:
                self.conv_1 = nn.Conv1d(features, HIDDEN, kernel_size=3)
                self.conv_2 = nn.Conv1d(HIDDEN, HIDDEN, kernel_size=3, dilation=2)
            embedding = HIDDEN + features
            self.driver_score = nn.Linear(embedding, 1)
            self.anchor = nn.Linear(embedding, HIDDEN)
            self.challenger = nn.Linear(embedding, HIDDEN, bias=False)
            self.interactions = nn.Linear(pair_features, HIDDEN, bias=False)
            self.pair_score = nn.Linear(HIDDEN, 1, bias=False)

        def encode(self, histories):
            if architecture == "gru":
                sequence, _ = self.encoder(histories)
                latest = sequence[:, -1]
            elif architecture == "transformer":
                sequence = self.encoder(self.projection(histories) + self.position)
                latest = sequence[:, -1]
            else:
                sequence = histories.transpose(1, 2)
                sequence = torch.tanh(self.conv_1(F.pad(sequence, (2, 0))))
                sequence = torch.tanh(self.conv_2(F.pad(sequence, (4, 0))))
                latest = sequence[:, :, -1]
            return torch.cat((latest, histories[:, -1]), dim=-1)

        def forward(self, sequences, first, second, pairs):
            batch, field = sequences.shape[:2]
            features = self.encode(sequences.flatten(0, 1)).reshape(batch, field, -1)
            strength = self.driver_score(features).squeeze(-1)
            anchor, challenger = self.anchor(features), self.challenger(features)
            forward = anchor[:, first] + challenger[:, second] + self.interactions(pairs[:, first, second])
            reverse = anchor[:, second] + challenger[:, first] + self.interactions(pairs[:, second, first])
            edge = self.pair_score(torch.tanh(forward) - torch.tanh(reverse)).squeeze(-1) / 2
            return strength[:, first] - strength[:, second] + edge

    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    center, scale = feature_scaling(training)
    observed = [(race, matched_ranks(race)) for race in training]
    cases = [(race, ranks) for race, ranks in observed if np.count_nonzero(ranks) >= 2]
    field_size = max(len(race.drivers) for race, _ in cases)
    target_pairs = pair_channels(forecast)
    histories = np.zeros((len(cases), field_size, *forecast.history.shape[1:]), dtype=np.float32)
    contexts = np.zeros((len(cases), field_size, field_size, target_pairs.shape[-1]), dtype=np.float32)
    results = np.zeros((len(cases), field_size), dtype=np.int64)
    for i, (race, ranks) in enumerate(cases):
        size = len(race.drivers)
        histories[i, :size] = normalized_history(race, center, scale)
        contexts[i, :size, :size] = pair_channels(race)
        results[i, :size] = ranks

    histories = torch.from_numpy(histories)
    contexts = torch.from_numpy(contexts)
    results = torch.from_numpy(results)
    model = MatchupRanker(histories.shape[-1], contexts.shape[-1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.009, weight_decay=0.01)
    first, second = torch.triu_indices(field_size, field_size, offset=1)
    for _ in range(NEURAL_STEPS):
        batch = torch.randint(len(cases), (RACES_PER_BATCH,))
        actual = results[batch]
        first_rank, second_rank = actual[:, first], actual[:, second]
        known = (first_rank > 0) & (second_rank > 0)
        margins = model(histories[batch], first, second, contexts[batch])
        losses = F.binary_cross_entropy_with_logits(margins, (first_rank < second_rank).float(), reduction="none")
        loss = ((losses * known).sum(dim=1) / known.sum(dim=1)).mean()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

    model.eval()
    size = len(forecast.drivers)
    first, second = torch.triu_indices(size, size, offset=1)
    with torch.no_grad():
        history = torch.from_numpy(normalized_history(forecast, center, scale)).unsqueeze(0)
        contexts = torch.from_numpy(target_pairs.astype(np.float32)).unsqueeze(0)
        output = model(history, first, second, contexts).squeeze(0).numpy()
    margins = np.zeros((size, size))
    margins[first, second] = output
    margins[second, first] = -output
    return margins
