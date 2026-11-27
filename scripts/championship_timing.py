from __future__ import annotations
import argparse
import csv
from collections import defaultdict, Counter
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from build_data import ROOT, load_rows

ARCHIVE = ROOT / '.cache/source-audit/f1db.csv.zip'
YEARS = range(1991, 2026)
MID = [10, 8, 6, 5, 4, 3, 2, 1]
CURRENT = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
SPECIAL = {(1991, 'australia'): (1, 2), (2009, 'malaysia'): (1, 2),
           (2021, 'belgium'): (1, 2), (2014, 'abu-dhabi'): (2, 1)}
# Official points are all multiples of half a point after 1990.
def units(value):
    twopoints = Decimal(value or 0) * 2
    assert twopoints == int(twopoints)
    return int(twopoints)

@dataclass
class Result:
    driver: str
    rank: int
    points: int
    laps: int
    gap_ms: int | None

@dataclass
class Race:
    slug: str
    date: str
    large: int
    points: list[int]
    fastest: str | None
    results: dict[str, Result]
    order: list[Result]
    gaps: list[Result]

    def score(self, driver, rank):
        return (self.points[rank - 1] if rank <= len(self.points) else 0) + (
            2 if driver == self.fastest and rank <= 10 else 0)

@dataclass(frozen=True)
class Move:
    race: Race
    cost: int
    driver_rank: int
    new_driver_rank: int
    rival_rank: int
    new_rival_rank: int
    swing: int
    countback: int


def load(archive=ARCHIVE):
    with ZipFile(archive) as source:
        def rows(name):
            return load_rows(source, name)

        races = {int(row['id']): row for row in rows('races') if int(row['year']) in YEARS}
        race_rows = defaultdict(list)
        fastest_laps = {}
        standings, official_results, sprints = defaultdict(list), defaultdict(Counter), defaultdict(Counter)
        for row in rows('races-fastest-laps'):
            if int(row['year']) in range(2019, 2025) and row['positionNumber'] == '1':
                rid = int(row['raceId'])
                assert rid not in fastest_laps
                fastest_laps[rid] = row['driverId']
        for row in rows('races-sprint-race-results'):
            if int(row['year']) in YEARS:
                sprints[int(row['year'])][row['driverId']] += units(row['points'])
        for row in rows('races-race-results'):
            if int(row['year']) in YEARS:
                race_rows[int(row['raceId'])].append(row)
                official_results[int(row['year'])][row['driverId']] += units(row['points'])
        for row in rows('seasons-driver-standings'):
            year = int(row['year'])
            if year in YEARS:
                driver = row['driverId']
                # F1DB keeps Schumacher's 1997 points yet excludes him from ranked standings.
                assert units(row['points']) == official_results[year][driver] + sprints[year][driver], row
                if row['positionNumber']:
                    standings[year].append((int(row['positionNumber']), driver, units(row['points'])))
    years = defaultdict(list)
    for rid, metadata in races.items():
        year, slug = int(metadata['year']), metadata['grandPrixId']
        scale = [10, 6, 4, 3, 2, 1] if year <= 2002 else MID if year <= 2009 else CURRENT
        mul, div = SPECIAL.get((year, slug), (1, 1))
        ranked = [r for r in race_rows[rid] if r['positionNumber']]
        ranked.sort(key=lambda r: int(r['positionNumber']))
        winner = ranked[0]
        results = [
            Result(r['driverId'], int(r['positionNumber']), units(r['points']), int(r['laps']),
              0 if r == winner else int(r['gapMillis']) if r['gapMillis'] else None)
            for r in ranked
        ]
        lead_lap = [r for r in results if r.laps == results[0].laps]
        assert all(r.gap_ms is not None for r in lead_lap), metadata
        assert sorted(lead_lap,key=lambda r:r.gap_ms) == lead_lap, metadata
        assert list(range(1, len(lead_lap)+1)) == [r.rank for r in lead_lap], metadata
        record = Race(slug, metadata['date'], max(r.rank for r in results), [2*p*mul//div for p in scale],
                      fastest_laps.get(rid), {r.driver:r for r in results}, results, lead_lap)
        for result in results:
            assert record.score(result.driver, result.rank) == result.points, (rid, result, record.fastest)
        years[year].append(record)
    assert all(sorted(x, key=lambda r:r[0])==x for x in standings.values())
    return standings, years, sprints


def choices(race, driver, rival, rank_score):
    finish = race.results.get(driver)
    opposition = race.results.get(rival)
    if not finish or finish.gap_ms is None:
        return []
    rival_rank = opposition.rank if opposition else 0
    options = []
    last_cost = -1
    for target in race.gaps[finish.rank:]:
        cost = target.gap_ms - finish.gap_ms + 1
        assert cost >= 1
        new_rival_rank = rival_rank
        # The rival is promoted by one if the slowed driver falls past them.
        if finish.rank < rival_rank <= target.rank:
            new_rival_rank -= 1
        swing = finish.points - race.score(driver, target.rank)
        if new_rival_rank != rival_rank:
            swing += race.score(rival,new_rival_rank)-opposition.points
        countback = rank_score[finish.rank] - rank_score[target.rank]
        if new_rival_rank != rival_rank:
            countback += rank_score[new_rival_rank] - rank_score[rival_rank]
        assert swing >= 0 and countback > 0
        option = Move(race, cost, finish.rank, target.rank, rival_rank, new_rival_rank, swing, countback)
        if cost == last_cost:
            options[-1] = option
        else:
            options.append(option)
        last_cost = cost
    return options


def strict_and_minimum_tie(options, need):
    # For each total swing, keep the cheapest replay; break equal-cost ties in
    # favor of the rival on countback. Swings above the target collapse to one.
    states = {0: (0, 0, ())}
    for race_options in options:
        next_states = states.copy()
        for swing, (cost, countback, path) in states.items():
            if swing > need:
                continue
            for move in race_options:
                if move.swing == 0 and swing + move.swing != need:
                    continue
                after = min(need+1, swing+move.swing)
                new = (cost+move.cost, countback-move.countback)
                if after not in next_states or new < next_states[after][:2]:
                    next_states[after] = (*new, path+(move,))
        states = next_states
    return states.get(need+1), states.get(need)


def pareto_tie(options, need, cb_need, cost_ceiling):
    # If the cheapest points tie fails countback, evaluate all nondominated
    # replays that could tie the points and beat the best decisive points swing.
    states = {0: {0:(0,())}}
    for race_options in options:
        update = {swing: values.copy() for swing, values in states.items()}
        for swing, values in states.items():
            for move in race_options:
                if swing+move.swing > need:
                    continue
                bucket = update.setdefault(swing+move.swing,{})
                for countback, (cost, path) in values.items():
                    new_cost = cost+move.cost
                    cb = min(cb_need,countback+move.countback)
                    if new_cost < cost_ceiling and (cb not in bucket or new_cost < bucket[cb][0]):
                        bucket[cb] = (new_cost,path+(move,))
        states = {}
        for swing, values in update.items():
            bucket = {}
            # A higher countback improvement at lower cost dominates.
            cost = cost_ceiling
            for cb in sorted(values,reverse=True):
                if values[cb][0] < cost:
                    bucket[cb] = values[cb]
                    cost = values[cb][0]
            if bucket:
                states[swing] = bucket
    best = states.get(need,{}).get(cb_need)
    return None if best is None else (best[0], -cb_need, best[1])


def replay(standings, races, sprints, year, driver, opt_moves):
    adjusted_rank = {}
    for move in opt_moves:
        adjusted_rank[id(move.race)] = (move.driver_rank, move.new_driver_rank)
    points, positions = sprints[year].copy(), defaultdict(Counter)
    for race in races:
        for result in race.order:
            rank = result.rank
            if id(race) in adjusted_rank:
                from_rank, to_rank = adjusted_rank[id(race)]
                if result.driver == driver:
                    assert rank == from_rank
                    rank = to_rank
                elif from_rank < rank <= to_rank:
                    rank -= 1
            points[result.driver] += race.score(result.driver, rank)
            positions[result.driver][rank] += 1
    valid = [name for _, name, _ in standings[year]]
    def score(name):
        return points[name], tuple(positions[name][rank] for rank in range(1,50))
    return [(name, points[name]) for name in sorted(valid, key=score, reverse=True)]


def optimize(official, races, max_edits=None):
    race_count = len(races)
    place_base = 2*race_count + 1
    max_rank = max(r.large for r in races)
    rank_score = {i:place_base**(max_rank-i) for i in range(1,max_rank+1)}
    countback_scores = Counter()
    for race in races:
        for result in race.order:
            countback_scores[result.driver] += rank_score[result.rank]
    _, champion, title_points = official[0]
    best = None
    for _, rival, rival_points in official[1:]:
        need = title_points - rival_points
        cb_need = countback_scores[champion]-countback_scores[rival]+1
        max_cost = best[0] if best else float('inf')
        race_choices = [
            costs for race in races
            if (costs := [m for m in choices(race, champion, rival, rank_score) if m.cost < max_cost])
        ]
        if sum(max(m.swing for m in opts) for opts in race_choices) < need:
            continue
        if max_edits == 1:
            valid = [m for opts in race_choices for m in opts
                     if m.swing>need or (m.swing==need and m.countback>=cb_need)]
            if not valid:
                continue
            min_move = min(valid, key=lambda m:m.cost)
            best_rival = (min_move.cost, -min_move.countback, (min_move,))
        else:
            strict, tie = strict_and_minimum_tie(race_choices,need)
            best_rival = strict
            if tie and (not strict or tie[0] < strict[0]):
                if -tie[1] >= cb_need:
                    best_rival = tie
                else:
                    alt = pareto_tie(race_choices, need, cb_need, strict[0] if strict else float('inf'))
                    if alt:
                        best_rival = alt
        if best_rival and (not best or best_rival[0]<best[0]):
            best = (*best_rival, rival)
    return best


def run(archive, output_dir):
    standings, races, sprints = load(archive)
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_columns = [
        'season','actual_champion','actual_champion_points','actual_runner_up',
        'actual_runner_up_points','actual_margin_points','replacement_champion',
        'replacement_champion_points','adjusted_actual_champion_points','countback_decides',
        'minimum_added_ms','season_grands_prix','changed_grands_prix','share_grands_prix_changed',
        'added_ms_per_calendar_grand_prix',
        'single_race_minimum_added_ms','single_race_change_grand_prix',
    ]
    detail_columns = [
        'season','grand_prix','date','slowed_actual_champion','added_ms',
        'actual_champion_original_finish','actual_champion_replay_finish',
        'actual_champion_original_gap_ms','last_passed_car_original_gap_ms',
        'replacement_champion','replacement_champion_original_finish',
        'replacement_champion_replay_finish','actual_champion_original_gp_points',
        'actual_champion_replay_gp_points','replacement_champion_original_gp_points',
        'replacement_champion_replay_gp_points',
    ]
    out_summary = output_dir / 'championship_timing_seasons.csv'
    out_details = output_dir / 'championship_timing_edits.csv'
    with out_summary.open('w', encoding='utf-8', newline='') as summary, out_details.open('w', encoding='utf-8', newline='') as details:
        summary_csv = csv.writer(summary, lineterminator='\n')
        details_csv = csv.writer(details, lineterminator='\n')
        summary_csv.writerow(summary_columns)
        details_csv.writerow(detail_columns)
        for year in YEARS:
            official = standings[year]
            _, champ, points = official[0]
            _, runner_up, runner_up_points = official[1]
            baseline = replay(standings,races[year],sprints,year,champ,())
            assert baseline[0] == (champ,points), (year, baseline[:3], official[:3])
            assert baseline[1] == (runner_up,runner_up_points), (year, baseline[:3], official[:3])
            best = optimize(official, races[year])
            single = optimize(official, races[year],max_edits=1)
            assert best, year
            ms, _, path, rival = best
            ranks = replay(standings,races[year],sprints,year,champ,path)
            replacement, new_points = ranks[0]
            assert champ != replacement and sum(m.cost for m in path) == ms, (year, best, ranks[:3])
            champ_final = next(value for name,value in ranks if name==champ)
            assert not single or single[0]>=ms
            count = len(races[year])
            summary_csv.writerow([
                year,champ,points/2,runner_up,runner_up_points/2,(points-runner_up_points)/2,
                replacement,new_points/2,champ_final/2,int(new_points==champ_final),
                ms,count,len(path),f'{len(path)/count:.8f}',f'{ms/count:.6f}',
                single[0] if single else '',single[2][0].race.slug if single else '',
            ])
            for move in path:
                champ_original = move.race.results[champ]
                opposition = move.race.results.get(replacement)
                rival_rank = opposition.rank if opposition else None
                new_rival_rank = rival_rank
                if rival_rank and move.driver_rank < rival_rank <= move.new_driver_rank:
                    new_rival_rank -= 1
                new_champ_points = move.race.score(champ,move.new_driver_rank)
                new_rival_points = move.race.score(replacement,new_rival_rank) if new_rival_rank else 0
                last_passed_car = move.race.gaps[move.new_driver_rank - 1]
                assert move.cost == last_passed_car.gap_ms - champ_original.gap_ms + 1
                details_csv.writerow([
                    year,move.race.slug,move.race.date,champ,move.cost,
                    move.driver_rank,move.new_driver_rank,champ_original.gap_ms,last_passed_car.gap_ms,
                    replacement,rival_rank,new_rival_rank,champ_original.points/2,new_champ_points/2,
                    (opposition.points if opposition else 0)/2,new_rival_points/2,
                ])
            print(f'{year}: {champ} -> {replacement}, +{ms/1000:.3f}s across {len(path)} of {count} Grands Prix')
    return out_summary, out_details


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=(
        'Replay 1991–2025 F1 driver titles after adding the smallest possible combined '
        'time to the original champion’s lead-lap Grand Prix finishes.'
    ))
    parser.add_argument('--archive', type=Path, default=ARCHIVE, help='path to the F1DB CSV zip')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'analysis/champions/timing', help='directory for both CSVs')
    args = parser.parse_args()
    run(args.archive, args.output_dir)
