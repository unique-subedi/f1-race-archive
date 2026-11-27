"""Compare official F1 race and qualifying time deltas using the pinned F1DB release."""

import argparse
import statistics as stats
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from build_data import ROOT, load_rows, write_table


def integer(value):
    return int(value) if value.isdigit() else None



def compare(results, qualifying, events, entrants):
    by_event = defaultdict(list)
    q_by_event = defaultdict(list)
    for row in results:
        by_event[row['raceId']].append(row)
    for row in qualifying:
        q_by_event[row['raceId']].append(row)
    start_counts = Counter()
    calendar = Counter(int(event['year']) for event in events.values())
    win_counts = Counter()
    untimed_wins = Counter()
    comparable = Counter()
    field = defaultdict(list)
    margins = defaultdict(list)
    team = defaultdict(list)
    q = defaultdict(list)
    details = []
    for event_id, event in events.items():
        year = int(event['year'])
        teams_q = defaultdict(list)
        if year >= 2006:
            for row in q_by_event[event_id]:
                entries = entrants[year, event['round'], row['constructorId'], row['driverId']]
                if len(entries) == 1:
                    teams_q[row['constructorId'], next(iter(entries))].append(row)
            for rows in teams_q.values():
                if len(rows) != 2:
                    continue
                first, second = sorted(rows, key=lambda r: r['driverId'])
                a_time, b_time = integer(first['q1Millis']), integer(second['q1Millis'])
                if not a_time or not b_time or first['driverId'] == second['driverId']:
                    continue
                normalized = 7200 * (b_time - a_time) / (a_time + b_time)
                q[year, first['driverId']].append(normalized)
                q[year, second['driverId']].append(-normalized)
                details.append(dict(year=year, event_id=event_id, kind='teammate_q1',
                                    driver=first['driverId'], opponent=second['driverId'],
                                    seconds_per_hour=normalized))
        rows = by_event[event_id]
        starters = {
            row['driverId'] for row in rows if integer(row['positionNumber']) is not None
            or row['positionText'] in ('DNF', 'NC')
            or (row['positionText'] == 'DSQ' and (row['laps'] or row['gridPositionNumber']))
        }
        start_counts.update((year, driver) for driver in starters)
        wins = [row for row in rows if row['positionNumber'] == '1']
        winners = {row['driverId'] for row in wins}
        win_counts.update((year, driver) for driver in winners)
        seconds = [row for row in rows if row['positionNumber'] == '2']
        if len(wins) != 1 or len(seconds) != 1:
            untimed_wins.update((year, driver) for driver in winners)
            continue
        winner, runner_up = wins[0], seconds[0]
        race_time, winner_laps = integer(winner['timeMillis']), integer(winner['laps'])
        second_gap = integer(runner_up['gapMillis'])
        scheduled = integer(event['scheduledLaps']) or integer(event['laps']) or winner_laps
        if not race_time or not winner_laps or not scheduled or 4 * winner_laps < 3 * scheduled:
            untimed_wins.update((year, driver) for driver in winners)
            continue
        comparable[year] += 1
        finishers = {}
        for row in rows:
            rank = integer(row['positionNumber'])
            if not rank or integer(row['laps']) != winner_laps or row['sharedCar'] == 'true':
                continue
            gap = 0 if rank == 1 else integer(row['gapMillis'])
            if gap is not None:
                finishers[row['driverId']] = (row, gap)
        if runner_up['driverId'] in finishers and winner['driverId'] in finishers and second_gap is not None:
            normalized = 3600 * second_gap / race_time
            margins[year, winner['driverId']].append(normalized)
            details.append(dict(year=year, event_id=event_id, kind='win', driver=winner['driverId'],
                                opponent=runner_up['driverId'], seconds_per_hour=normalized))
            for driver, (row, gap) in finishers.items():
                value = normalized if row['positionNumber'] == '1' else -3600 * gap / race_time
                field[year, driver].append(value)
        else:
            untimed_wins.update((year, driver) for driver in winners)
        team_pair = defaultdict(list)
        for row in rows:
            driver = row['driverId']
            if driver not in starters or row['sharedCar'] == 'true':
                continue
            entries = entrants[year, event['round'], row['constructorId'], driver]
            if len(entries) == 1:
                team_pair[row['constructorId'], next(iter(entries))].append(driver)
        for drivers in team_pair.values():
            if len(drivers) != 2 or not all(driver in finishers for driver in drivers):
                continue
            a, b = sorted(drivers)
            if a == b:
                continue
            a_gap, b_gap = finishers[a][1], finishers[b][1]
            normalized = 3600 * (b_gap - a_gap) / race_time
            team[year, a].append(normalized)
            team[year, b].append(-normalized)
            details.append(dict(year=year, event_id=event_id, kind='teammate_race', driver=a,
                                opponent=b, seconds_per_hour=normalized))
    return start_counts, calendar, win_counts, untimed_wins, comparable, field, margins, team, q, details


def average(values):
    return stats.mean(values) if values else None


def median(values):
    return stats.median(values) if values else None



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, default=ROOT / '.cache/source-audit/f1db.csv.zip')
    parser.add_argument('--output', type=Path, default=ROOT / 'analysis/champions/pace')
    parser.add_argument('--first-year', type=int, default=1950)
    parser.add_argument('--last-year', type=int, default=2025)
    args = parser.parse_args()
    if not 1950 <= args.first_year <= args.last_year <= 2025:
        parser.error('select complete seasons within 1950–2025')
    with ZipFile(args.archive) as archive:
        events = {
            row['id']: row for row in load_rows(archive, 'races')
            if args.first_year <= int(row['year']) <= args.last_year and row['grandPrixId'] != 'indianapolis'
        }
        names = {row['id']: row['name'] for row in load_rows(archive, 'drivers')}
        entrants = defaultdict(set)
        for row in load_rows(archive, 'seasons-entrants-drivers'):
            if row['testDriver'] == 'false':
                for round_no in row['rounds'].split(';'):
                    entrants[int(row['year']), round_no, row['constructorId'], row['driverId']].add(row['entrantId'])
        (starts, calendar, wins, untimed_wins, comparable, field, margins, team, q, details) = compare(
            load_rows(archive, 'races-race-results'), load_rows(archive, 'races-qualifying-results'),
            events, entrants)
    seasons = []
    drivers = defaultdict(list)
    for (year, driver), n in sorted(starts.items()):
        identity = year, driver
        row = {
            'year': year, 'driver_id': driver, 'driver': names[driver],
            'starts': n, 'calendar': calendar[year], 'wins': wins[identity],
            'timed_wins': len(margins[identity]), 'untimed_wins': untimed_wins[identity],
            'wins_per_gp': wins[identity] / calendar[year], 'timed_field_races': len(field[identity]),
            'median_gap_to_winner_or_p2_if_win': median(field[identity]),
            'mean_gap_to_winner_or_p2_if_win': average(field[identity]),
            'median_win_margin_seconds_per_hour': median(margins[identity]),
            'mean_win_margin_seconds_per_hour': average(margins[identity]),
            'mean_lead_per_gp_seconds_per_hour': sum(margins[identity]) / calendar[year],
            'teammate_races': len(team[identity]),
            'teammate_race_win_share': average([v > 0 for v in team[identity]]),
            'median_teammate_race_advantage_seconds_per_hour': median(team[identity]),
            'teammate_q1s': len(q[identity]),
            'teammate_q1_win_share': average([v > 0 for v in q[identity]]),
            'median_teammate_q1_advantage_pct': median([v / 36 for v in q[identity]]),
        }
        seasons.append(row)
        drivers[driver].append(row)
    careers = []
    for driver, rows in drivers.items():
        runs = sum(row['starts'] for row in rows)
        race_wins = sum(row['wins'] for row in rows)
        field_values = [v for row in rows for v in field[row['year'], driver]]
        win_values = [v for row in rows for v in margins[row['year'], driver]]
        race_teammate = [v for row in rows for v in team[row['year'], driver]]
        qual_teammate = [v / 36 for row in rows for v in q[row['year'], driver]]
        full_seasons = [row for row in rows if row['starts'] * 4 >= row['calendar'] * 3]
        careers.append({
            'driver_id': driver, 'driver': names[driver], 'first_year': rows[0]['year'],
            'last_year': rows[-1]['year'], 'starts': runs, 'wins': race_wins,
            'win_share': race_wins / runs, 'timed_wins': len(win_values), 'timed_field_races': len(field_values),
            'median_gap_to_winner_or_p2_if_win': median(field_values),
            'mean_gap_to_winner_or_p2_if_win': average(field_values),
            'median_win_margin_seconds_per_hour': median(win_values),
            'mean_lead_per_start_seconds_per_hour': sum(win_values) / runs,
            'full_seasons': len(full_seasons),
            'equal_season_mean_lead_per_gp_seconds_per_hour': average(
                [r['mean_lead_per_gp_seconds_per_hour'] for r in full_seasons]),
            'teammate_races': len(race_teammate),
            'teammate_race_win_share': average([v > 0 for v in race_teammate]),
            'median_teammate_race_advantage_seconds_per_hour': median(race_teammate),
            'teammate_q1s': len(qual_teammate),
            'teammate_q1_win_share': average([v > 0 for v in qual_teammate]),
            'median_teammate_q1_advantage_pct': median(qual_teammate),
        })
    args.output.mkdir(parents=True, exist_ok=True)
    coverage = [
        {'year': year, 'scheduled_grands_prix_held': count,
         'races_with_usable_winner_time': comparable[year]}
        for year, count in sorted(calendar.items())
    ]
    for filename, rows in (
        ('seasons.csv', seasons), ('careers.csv', careers),
        ('comparisons.csv', details), ('calendar.csv', coverage),
    ):
        if rows:
            write_table(args.output / filename, list(rows[0]), rows)



if __name__ == '__main__':
    main()
