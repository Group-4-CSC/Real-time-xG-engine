"""Retrospective xG validation on the project's existing Champions League finals."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import sklearn
from sklearn.model_selection import LeaveOneGroupOut

from Analytics.train_xg import DEFAULT_CSV, OUTCOMES, build_model, evaluate, shot_features
from Analytics.xg_model import compute_xg

MATCH_CSV = DEFAULT_CSV.with_name('matchCollection.csv')
FEATURES = ('distance_m', 'angle_degrees', 'body_part')


def load_rows(shot_path, match_path):
    with MATCH_CSV.open(encoding='utf-8-sig', newline='') as source:
        known_finals = {row['MatchID'] for row in csv.DictReader(source)}
    with match_path.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        if 'MatchID' not in (reader.fieldnames or []):
            raise ValueError('Match CSV requires MatchID')
        ids = [row['MatchID'] for row in reader]
    if len(set(ids)) != len(ids) or set(ids) != known_finals:
        raise ValueError('Match CSV must contain exactly the 14 unique project finals')

    rows, seen, counts = [], set(), Counter(non_shootout_shots=0, shootout_excluded=0, unsupported=0)
    with shot_path.open(encoding='utf-8-sig', newline='') as source:
        reader = csv.DictReader(source)
        required = {'id', 'match_id', 'period', 'x', 'y', 'body_part', 'outcome'}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f'Missing shot columns: {sorted(missing)}')
        for line, row in enumerate(reader, 2):
            try:
                identifier, match_id = row['id'], row['match_id']
                if not identifier or identifier in seen or match_id not in known_finals:
                    raise ValueError('missing or duplicate shot ID, or match outside the project finals')
                seen.add(identifier)
                period = int(row['period'])
                if period == 5:
                    counts['shootout_excluded'] += 1
                    continue
                if period not in (1, 2, 3, 4) or row['outcome'] not in OUTCOMES:
                    raise ValueError('invalid match period or outcome')
                counts['non_shootout_shots'] += 1
                shot = {'x': float(row['x']), 'y': float(row['y']), 'body_part': row['body_part']}
                geometry = shot_features(shot)
                if geometry is None:
                    counts['unsupported'] += 1
                    continue
                shot_type = (row.get('ShotTypeName') or '').strip().casefold()
                rows.append({'id': identifier, 'match_id': match_id, 'features': geometry,
                             'goal': int(row['outcome'] == 'goal'), 'heuristic': compute_xg(shot),
                             'penalty': {'penalty': True, 'open play': False, 'free kick': False}.get(shot_type)})
            except (ValueError, TypeError) as error:
                raise ValueError(f'Shot CSV row {line}: {error}') from error
    if {row['match_id'] for row in rows} != known_finals:
        raise ValueError('Each of the 14 finals needs at least one supported shot')
    return sorted(rows, key=lambda row: (row['match_id'], row['id'])), counts


def compare(rows, predictions, indices):
    labels = [rows[i]['goal'] for i in indices]
    result = {'shots': len(indices), 'goals': sum(labels)}
    if indices:
        result.update(trained=evaluate(labels, [predictions[i] for i in indices]),
                      heuristic=evaluate(labels, [rows[i]['heuristic'] for i in indices]))
    return result


def export_coefficients(model):
    transformer = model.named_steps['features']
    scaler = transformer.named_transformers_['geometry']
    categories = transformer.named_transformers_['body_part'].categories_[0]
    classifier = model.named_steps['classifier']
    weights = classifier.coef_[0]
    geometry = weights[:2] / scaler.scale_
    return {'model_version': 'finals-only-experimental-v1', 'scope': 'penalty_area_only',
            'intercept': float(classifier.intercept_[0] - geometry @ scaler.mean_),
            'distance_weight': float(geometry[0]), 'angle_weight': float(geometry[1]),
            'body_part_offsets': dict(zip(categories, map(float, weights[2:])))}


def run(shot_path, match_path, source):
    rows, counts = load_rows(shot_path, match_path)
    groups = np.array([row['match_id'] for row in rows])
    X = np.array([row['features'] for row in rows], dtype=object)
    y = np.array([row['goal'] for row in rows])
    predictions = np.full(len(rows), np.nan)
    folds = []
    for train, test in LeaveOneGroupOut().split(X, y, groups):
        model = build_model()
        model.fit(X[train], y[train])
        predictions[test] = model.predict_proba(X[test])[:, 1]
        folds.append({'test_match_id': groups[test[0]], 'training_match_ids': sorted(set(groups[train])),
                      **compare(rows, predictions, test.tolist())})
    if not np.isfinite(predictions).all():
        raise ValueError('Missing or invalid held-out prediction')
    report = {'source': source, 'validation': 'retrospective leave-one-final-out',
              'matches': len(folds), 'shots': dict(counts), 'features': FEATURES,
              'regularization_C': 1.0, 'sklearn_version': sklearn.__version__,
              'input_sha256': {'shots': hashlib.sha256(shot_path.read_bytes()).hexdigest(),
                               'matches': hashlib.sha256(match_path.read_bytes()).hexdigest()},
              'pooled': compare(rows, predictions, list(range(len(rows)))), 'folds': folds,
              'shot_type_subgroups': {label: compare(rows, predictions, [
                  i for i, row in enumerate(rows) if row['penalty'] is status])
                  for label, status in [('penalties', True), ('other', False), ('unknown', None)]},
              'predictions': [{'shot_id': row['id'], 'match_id': row['match_id'], 'goal': row['goal'],
                               'penalty': row['penalty'], 'trained': float(predictions[i]),
                               'heuristic': row['heuristic']} for i, row in enumerate(rows)]}
    # This fit is an artifact for review. All reported scores come from the held-out folds above.
    fitted = build_model().fit(X, y)
    artifact = {**export_coefficients(fitted), 'source': source, 'input_sha256': report['input_sha256']}
    logits = [artifact['intercept'] + distance * artifact['distance_weight']
              + angle * artifact['angle_weight'] + artifact['body_part_offsets'].get(body, 0)
              for distance, angle, body in X]
    np.testing.assert_allclose(1 / (1 + np.exp(-np.array(logits))), fitted.predict_proba(X)[:, 1], rtol=1e-12)
    return report, artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shot-csv', type=Path, default=DEFAULT_CSV)
    parser.add_argument('--match-csv', type=Path, default=MATCH_CSV)
    parser.add_argument('--output-directory', type=Path, required=True)
    args = parser.parse_args()
    is_repo = (args.shot_csv.resolve() == DEFAULT_CSV.resolve()
               and args.match_csv.resolve() == MATCH_CSV.resolve())
    source = 'checked_in_finals_csv' if is_repo else 'caller_supplied_finals_csv'
    report, artifact = run(args.shot_csv, args.match_csv, source)
    args.output_directory.mkdir(parents=True, exist_ok=True)
    for name, result in [('finals_only_report.json', report), ('finals_only_coefficients.json', artifact)]:
        with (args.output_directory / name).open('x', encoding='utf-8') as output:
            json.dump(result, output, indent=2, allow_nan=False)
            output.write('\n')
    print(json.dumps({'source': source, 'matches': report['matches'], 'counts': report['shots'],
                      'pooled': report['pooled'], 'subgroups': report['shot_type_subgroups']}, indent=2))


if __name__ == '__main__':
    main()
