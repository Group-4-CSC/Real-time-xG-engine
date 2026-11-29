"""Train on older La Liga matches and evaluate once on a fixed later holdout."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from Analytics.fetch_final_xg_data import DEVELOPMENT, HOLDOUT, PIN, fetch
from Analytics.trained_xg import ARTIFACT_NAME, FEATURES, MODEL_VERSION, SHOT_SCOPE, load_model, shot_vector
from Analytics.xg_geometry import is_inside_penalty_box
from Analytics.xg_model import compute_xg as heuristic_xg

ROOT = Path(__file__).parent
REGULARIZATION = (0.01, 0.1, 1.0, 10.0)


def parse_shot(event):
    """Convert a StatsBomb shot based on event metadata, excluding shootouts."""
    if event['type']['name'] != 'Shot' or event['period'] == 5:
        return None
    shot = event['shot']
    shot_type = shot['type']
    penalty = shot_type['id'] == 88
    if penalty != (shot_type['name'] == 'Penalty'):
        raise ValueError(f"Conflicting penalty metadata on event {event['id']}")
    x, y = event['location']
    result = dict(x=x / 120 * 100, y=y / 80 * 100,
                  body_part=shot['body_part']['name'], is_penalty=penalty)
    reference = shot.get('statsbomb_xg')
    if reference is not None and (type(reference) not in (int, float) or not 0 <= reference <= 1):
        raise ValueError(f"Invalid reference probability on event {event['id']}")
    return result, int(shot['outcome']['name'] == 'Goal'), reference


def read_events(files):
    digest = hashlib.sha256()
    rows = []
    audit = Counter(dict(shootout_excluded=0, eligible_before_geometry=0,
                         invalid_geometry=0, undefined_geometry=0,
                         outside_penalty_area=0, outside_penalty_area_goals=0))
    seen = set()
    for match, path in files:
        raw = path.read_bytes()
        digest.update(match.encode() + b'\0' + hashlib.sha256(raw).digest())
        for event in json.loads(raw):
            parsed = parse_shot(event)
            if parsed is None:
                if event['type']['name'] == 'Shot':
                    audit['shootout_excluded'] += 1
                continue
            if event['id'] in seen:
                raise ValueError(f"Duplicate event {event['id']}")
            seen.add(event['id'])
            shot, goal, reference = parsed
            audit['eligible_before_geometry'] += 1
            try:
                if not is_inside_penalty_box(shot['x'], shot['y']):
                    audit['outside_penalty_area'] += 1
                    audit['outside_penalty_area_goals'] += goal
                    continue
                vector = shot_vector(shot)
            except ValueError:
                audit['invalid_geometry'] += 1
                continue
            if vector is None:
                audit['undefined_geometry'] += 1
                continue
            rows.append((match, shot, vector, goal, reference))
    audit['scored'] = len(rows)
    audit['penalties_scored'] = sum(row[1]['is_penalty'] for row in rows)
    return rows, {'counts': dict(audit), 'events_sha256': digest.hexdigest(),
                  'match_ids': [match for match, _ in files]}


def season_files(data, seasons):
    matches = []
    for season in seasons:
        index = data / 'matches' / '11' / f'{season}.json'
        matches.extend((str(match['match_id']), match['match_date']) for match in json.loads(index.read_bytes()))
    if len(matches) != len({match for match, _ in matches}):
        raise ValueError('Duplicate match in source metadata')
    return [(match, data / 'events' / f'{match}.json') for match, _ in sorted(matches)], sorted(date for _, date in matches)


def metrics(labels, probabilities):
    return dict(shots=len(labels), goals=int(sum(labels)),
                brier=float(brier_score_loss(labels, probabilities)) if len(labels) else None,
                log_loss=float(log_loss(labels, probabilities, labels=[0, 1])) if len(labels) else None)


def calibration(labels, probabilities):
    groups = [[] for _ in range(10)]
    for label, probability in zip(labels, probabilities):
        groups[min(int(probability * 10), 9)].append((label, probability))
    return [dict(lower=i / 10, upper=(i + 1) / 10, shots=len(group),
                 observed=sum(y for y, _ in group) / len(group),
                 predicted=sum(p for _, p in group) / len(group))
            for i, group in enumerate(groups) if group]


def evaluate(rows, model):
    estimates = [(row, model.predict(row[1]), heuristic_xg(row[1])) for row in rows]

    def scores(subset, comparators=()):
        labels = [row[0][3] for row in subset]
        probabilities = {'trained': [row[1] for row in subset]}
        for name in comparators:
            probabilities[name] = [row[2] if name == 'heuristic' else row[0][4] for row in subset]
        return {name: metrics(labels, values) for name, values in probabilities.items()}

    supported = [row for row in estimates if row[2] is not None]
    reference = [row for row in estimates if row[0][4] is not None]
    segments = {
        'penalties': lambda shot, vec: shot['is_penalty'],
        'headers': lambda shot, vec: not shot['is_penalty'] and bool(vec[FEATURES.index('head')]),
        'regular': lambda shot, vec: not shot['is_penalty'] and not vec[FEATURES.index('head')],
    }
    breakdown = {}
    for name, predicate in segments.items():
        subset = [row for row in estimates if predicate(row[0][1], row[0][2])]
        breakdown[name] = {
            'all': scores(subset),
            'heuristic_overlap': scores([row for row in subset if row[2] is not None], ('heuristic',)),
            'reference_overlap': scores([row for row in subset if row[0][4] is not None], ('statsbomb',)),
        }
    return {'all': scores(estimates), 'heuristic_overlap': scores(supported, ('heuristic',)),
            'reference_overlap': scores(reference, ('statsbomb',)), 'segments': breakdown,
            'calibration_reference_overlap': {
                'trained': calibration([row[0][3] for row in reference], [row[1] for row in reference]),
                'statsbomb': calibration([row[0][3] for row in reference], [row[0][4] for row in reference]),
            }, 'calibration_heuristic_overlap': {
                'trained': calibration([row[0][3] for row in supported], [row[1] for row in supported]),
                'heuristic': calibration([row[0][3] for row in supported], [row[2] for row in supported]),
            }}


def plot_curves(evaluation, output, *,
                title='La Liga 2020–21 holdout · penalty-area shots · ten equal-width bins'):
    import matplotlib

    matplotlib.use('Agg')
    from matplotlib import pyplot as plt

    figure, axes = plt.subplots(1, 2, figsize=(10, 4), layout='constrained')
    for axis, field, title in zip(axes, ('calibration_reference_overlap', 'calibration_heuristic_overlap'),
                                  ('StatsBomb overlap', 'Heuristic overlap')):
        axis.plot([0, 1], [0, 1], '--', color='gray', label='Perfect calibration')
        for name, bins in evaluation[field].items():
            axis.plot([b['predicted'] for b in bins], [b['observed'] for b in bins], 'o-', label=name)
        axis.set(xlim=(0, 1), ylim=(0, 1), xlabel='Mean predicted probability', ylabel='Observed goal rate', title=title)
        axis.legend()
    figure.suptitle(title)
    figure.savefig(output, dpi=150)
    plt.close(figure)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def train(data, output):
    train_files, train_dates = season_files(data, DEVELOPMENT)
    test_files, test_dates = season_files(data, HOLDOUT)
    if set(dict(train_files)) & set(dict(test_files)) or train_dates[-1] >= test_dates[0]:
        raise ValueError('Development and test matches must be disjoint and chronological')
    training, train_audit = read_events(train_files)
    x = np.array([row[2] for row in training])
    y = np.array([row[3] for row in training])
    groups = [row[0] for row in training]
    folds = list(GroupKFold(5).split(x, y, groups))
    search = GridSearchCV(make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
                          {'logisticregression__C': REGULARIZATION}, scoring='neg_log_loss',
                          cv=folds, error_score='raise')
    search.fit(x, y)
    scaler = search.best_estimator_.named_steps['standardscaler']
    lr = search.best_estimator_.named_steps['logisticregression']
    weights = lr.coef_[0] / scaler.scale_
    artifact = {'schema_version': 1, 'kind': 'logistic_xg', 'model_version': MODEL_VERSION,
                'shot_scope': SHOT_SCOPE,
                'features': list(FEATURES), 'intercept': float(lr.intercept_[0] - weights @ scaler.mean_),
                'coefficients': weights.tolist(), 'training_events_sha256': train_audit['events_sha256'],
                'statsbomb_commit': PIN}
    artifact_path = output / 'models' / ARTIFACT_NAME
    write_json(artifact_path, artifact)
    model = load_model(artifact_path)
    np.testing.assert_allclose([model.predict(row[1]) for row in training], search.predict_proba(x)[:, 1],
                               rtol=1e-12, atol=1e-14)

    # Neither final cohort is read before model selection and coefficient export.
    test, test_audit = read_events(test_files)
    finals_dir = ROOT / 'Data/Raw_Statsbomb_Data/CL_Final_Shot_Data'
    finals, finals_audit = read_events([(path.stem, path) for path in sorted(finals_dir.glob('*.json'))])
    report = {'model_version': model.version, 'shot_scope': SHOT_SCOPE, 'statsbomb_commit': PIN, 'sklearn_version': sklearn.__version__,
              'development_seasons': DEVELOPMENT, 'holdout_seasons': HOLDOUT,
              'development_date_range': [train_dates[0], train_dates[-1]],
              'holdout_date_range': [test_dates[0], test_dates[-1]], 'selected_C': search.best_params_['logisticregression__C'],
              'grouped_validation': [{'C': c, 'fold_log_loss': [-float(search.cv_results_[f'split{i}_test_score'][j]) for i in range(5)],
                                      'mean_log_loss': -float(search.cv_results_['mean_test_score'][j])}
                                     for j, c in enumerate(REGULARIZATION)],
              'validation_match_ids': [sorted({groups[i] for i in validation}) for _, validation in folds],
              'data': {'development': train_audit, 'holdout': test_audit, 'finals': finals_audit},
              'holdout': evaluate(test, model), 'historical_finals': evaluate(finals, model)}
    write_json(output / 'experiments' / ARTIFACT_NAME, report)
    plot_curves(report['holdout'], output / 'experiments' / 'final_xg_calibration.png')
    print(json.dumps({key: report['holdout'][key] for key in ('all', 'heuristic_overlap', 'reference_overlap')}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('statsbomb_checkout', type=Path)
    parser.add_argument('--data-directory', type=Path, required=True, help='Cache for verified Open Data files')
    parser.add_argument('--output', type=Path, required=True, help='Directory for model and evaluation artifacts')
    args = parser.parse_args()
    fetch(args.statsbomb_checkout, args.data_directory)
    train(args.data_directory / 'data', args.output)


if __name__ == '__main__':
    main()
