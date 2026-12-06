"""Score checked-in finals with the existing engine and export acceptance evidence."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from Analytics.xg_model import compute_xg

DATA = Path(__file__).parent / 'Data' / 'Clean_Statsbomb_Data'
STATUSES = ('calculated', 'unsupported', 'pending')


def score_shot(shot):
    """Run the heuristic on one validated shot. Unscored inputs remain pending."""
    result = compute_xg({key: shot[key] for key in ('x', 'y', 'body_part')})
    if result is not None and not (math.isfinite(result) and 0 <= result <= 1):
        raise ValueError('the heuristic returned an invalid probability')
    return {'xg': result, 'xg_status': 'unsupported' if result is None else 'calculated'}


def summarize(shots):
    coverage = dict.fromkeys(STATUSES, 0)
    scores = []
    for shot in shots:
        value, status = shot['xg'], shot['xg_status']
        if status not in coverage or (status == 'calculated') != (value is not None):
            raise ValueError('inconsistent xG status and value')
        coverage[status] += 1
        if status == 'calculated':
            scores.append(value)
    return {'shots': len(shots), 'goals': sum(s['outcome'] == 'goal' for s in shots),
            **coverage, 'xg': math.fsum(scores) if scores else None}


def score_history(shot_path=DATA / 'shotCollection.csv', match_path=DATA / 'matchCollection.csv'):
    with shot_path.open(encoding='utf-8-sig', newline='') as source:
        raw = list(csv.DictReader(source))
    with match_path.open(encoding='utf-8-sig', newline='') as source:
        matches = list(csv.DictReader(source))
    match_ids = {match['MatchID'] for match in matches}
    if len(matches) != len(match_ids) or len(raw) != 429 or len(matches) != 14:
        raise ValueError('expected 429 shot rows and 14 unique finals matches')
    scored, seen = [], set()
    for shot in raw:
        match_id, shot_id = shot['match_id'], shot['id']
        if match_id not in match_ids or not shot_id or shot_id in seen:
            raise ValueError('invalid match ID or missing/duplicate shot ID')
        seen.add(shot_id)
        if shot['period'] not in ('1', '2', '3', '4'):
            raise ValueError(f'unexpected period on shot {shot_id}')
        score = score_shot({**shot, 'x': float(shot['x']), 'y': float(shot['y'])})
        scored.append({**shot, **score})

    results = []
    for match in matches:
        shots = [s for s in scored if s['match_id'] == match['MatchID']]
        home, away = match['HomeTeamName'], match['AwayTeamName']
        if {s['team'] for s in shots} != {home, away}:
            raise ValueError(f"shot teams do not match metadata for match {match['MatchID']}")
        teams = []
        for side, team in [('Home', home), ('Away', away)]:
            team_shots = [s for s in shots if s['team'] == team]
            stats = summarize(team_shots)
            official_goals = int(match[f'{side}Score'])
            if stats['goals'] != official_goals:
                raise ValueError(f"goal count differs from match score for {match['MatchID']} {team}")
            players = {name: summarize([s for s in team_shots if s['player'] == name])
                       for name in sorted({s['player'] for s in team_shots})}
            if not all(sum(p[key] for p in players.values()) == stats[key]
                       for key in ('shots', 'goals', *STATUSES)):
                raise ValueError('player and team totals disagree')
            if stats['xg'] is not None and not math.isclose(stats['xg'], math.fsum(
                    p['xg'] for p in players.values() if p['xg'] is not None), abs_tol=1e-12):
                raise ValueError('player and team xG disagree')
            teams.append({'team': team, **stats, 'official_goals': official_goals, 'players': players})
        left, right = teams
        xgd = left['xg'] - right['xg'] if left['xg'] is not None and right['xg'] is not None else None
        results.append({'match_id': match['MatchID'], 'date': match['MatchDate'],
                        'home': left, 'away': right, 'home_xgd': xgd,
                        'away_xgd': -xgd if xgd is not None else None})
    return scored, {'source': 'checked-in Champions League finals CSV', 'engine': 'Analytics.xg_model.compute_xg',
                    'input_sha256': {name: hashlib.sha256(path.read_bytes()).hexdigest()
                                     for name, path in [('shots', shot_path), ('matches', match_path)]},
                    'total': summarize(scored), 'matches': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-directory', required=True, type=Path)
    args = parser.parse_args()
    shots, report = score_history()
    args.output_directory.mkdir(parents=True, exist_ok=True)
    with (args.output_directory / 'historical_shots_scored.csv').open('x', encoding='utf-8', newline='') as output:
        columns = ('id', 'match_id', 'player', 'team', 'minute', 'period', 'x', 'y', 'outcome',
                   'body_part', 'assist_type', 'xg', 'xg_status', 'statsbomb_xg')
        writer = csv.DictWriter(output, fieldnames=columns, extrasaction='ignore', lineterminator='\n')
        writer.writeheader()
        writer.writerows(shots)
    with (args.output_directory / 'historical_match_acceptance.json').open('x', encoding='utf-8') as output:
        json.dump(report, output, indent=2, ensure_ascii=False, allow_nan=False)
        output.write('\n')
    print(json.dumps(report['total'], indent=2))


if __name__ == '__main__':
    main()
