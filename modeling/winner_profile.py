"""Record cutoff-safe winner, podium and pole histories."""

from collections import defaultdict, deque

from .driver_context import completed_races
from .performance_dynamics import estimate

WINNER_PROFILE_FILE = "race_rank_winner_profile.csv"
WIN_MOMENTUM_FILE = "race_rank_win_momentum.csv"
WIN_MOMENTUM_FIELDS = (
    "x_driver_win_rate_fast", "x_constructor_win_rate_fast",
    "x_driver_share_of_recent_team_wins", "x_team_win_rate_times_driver_share",
)
WINNER_PROFILE_FIELDS = (
    "x_driver_win_short", "x_driver_win_long", "x_driver_pole",
    "x_driver_podium", "x_constructor_win_short", "x_constructor_win_long",
    "x_constructor_pole", "x_driver_share_of_team_wins", "x_constructor_season_win",
    "x_constructor_circuit_win", "x_driver_circuit_win",
)


def winner_profile_rows(path, rounds, non_starters, include_momentum=False):
    events = iter(completed_races(path, non_starters))
    observed = next(events, None)
    driver_form = defaultdict(lambda: deque(maxlen=40))
    team_form = defaultdict(lambda: deque(maxlen=40))
    teammate_form = defaultdict(lambda: deque(maxlen=40))
    season_form = defaultdict(lambda: deque(maxlen=30))
    results_at_track = defaultdict(lambda: deque(maxlen=8))
    team_at_track = defaultdict(lambda: deque(maxlen=8))
    for race in rounds:
        target = race.target
        cutoff = int(race.after.event_id)
        while observed is not None and observed[0] <= cutoff:
            event, starters = observed
            metadata = next(iter(starters.values()))
            circuit, year = metadata["circuit_id"], int(metadata["season"])
            teams = defaultdict(list)
            for name, row in starters.items():
                result, qualifying = row["race_rank"], row["qualifying_rank"]
                values = (float(result == "1"), float(qualifying == "1") if qualifying else None,
                          float(result in {"1", "2", "3"}))
                driver_form[name].append((event, values))
                results_at_track[name, circuit].append((event, values))
                teams[row["team_id"]].append((name, values))
            for team, members in teams.items():
                won = max(values[0] for _, values in members)
                poles = [values[1] for _, values in members if values[1] is not None]
                team_values = (won, max(poles) if poles else None)
                team_form[team].append((event, team_values))
                season_form[team, year].append((event, team_values))
                team_at_track[team, circuit].append((event, team_values))
                for name, values in members:
                    teammate_form[name, team].append((event, (values[0] if won else None,)))
            observed = next(events, None)

        for row in race.entrants:
            driver, team = row["driver_id"], row["team_id"]
            individual, constructor = driver_form[driver], team_form[team]
            long_driver = estimate(individual, 0, cutoff, 16, 0.05, 2)
            long_team = estimate(constructor, 0, cutoff, 16, 0.1, 2)
            values = (
                estimate(individual, 0, cutoff, 4, 0.05, 1), long_driver,
                estimate(individual, 1, cutoff, 8, 0.05, 2), estimate(individual, 2, cutoff, 8, 0.15, 2),
                estimate(constructor, 0, cutoff, 4, 0.1, 1), long_team,
                estimate(constructor, 1, cutoff, 8, 0.1, 2),
                estimate(teammate_form[driver, team], 0, cutoff, 16, 0.5, 2),
                estimate(season_form[team, target.year], 0, cutoff, 25, long_team, 2),
                estimate(team_at_track[team, target.circuit], 0, cutoff, 70, long_team, 3),
                estimate(results_at_track[driver, target.circuit], 0, cutoff, 70, long_driver, 3),
            )
            output = {"event_id": target.event_id, "driver_id": driver, **dict(zip(WINNER_PROFILE_FIELDS, values))}
            if include_momentum:
                fast_driver = estimate(individual, 0, cutoff, 2, 0.05, 1)
                fast_team = estimate(constructor, 0, cutoff, 2, 0.1, 1)
                share = estimate(teammate_form[driver, team], 0, cutoff, 2, 0.5, 2)
                output.update(zip(WIN_MOMENTUM_FIELDS, (fast_driver, fast_team, share, fast_team * (share - 0.5))))
            yield output
