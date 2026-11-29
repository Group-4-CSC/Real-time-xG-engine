"""Build an opt-in penalty-area xG candidate from the full pinned Open Data tree."""

import argparse
import hashlib
import json
import math
import subprocess
from collections import Counter, defaultdict
from contextlib import contextmanager, nullcontext
from pathlib import Path

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from Analytics.fetch_final_xg_data import PIN
from Analytics.open_data_cache import VerifiedCache
from Analytics.train_final_xg import REGULARIZATION, calibration, evaluate, metrics, parse_shot, plot_curves, write_json
from Analytics.trained_xg import FEATURES, SHOT_SCOPE, load_model, shot_vector
from Analytics.xg_geometry import is_inside_penalty_box

ROOT = Path(__file__).parent
VERSION = 'open-data-penalty-area-v1'
EXPECTED_MATCHES = 4235
UNINDEXED = 'unindexed'


def match_split(metadata, previously_used):
    """Reserve about one fifth of each competition from its newest fresh matches."""
    by_competition = defaultdict(list)
    for match, (competition, date) in metadata.items():
        by_competition[competition].append((date, match))
    test = set()
    for competition, matches in by_competition.items():
        eligible = [(date, match) for date, match in matches if match not in previously_used]
        if competition == UNINDEXED:
            # No date/competition assertions are possible for these files.
            eligible.sort(key=lambda row: hashlib.sha256(f'{PIN}:{row[1]}'.encode()).digest())
        else:
            eligible.sort()
        if len(matches) > 1 and eligible:
            count = min(len(eligible), len(matches) - 1, math.ceil(len(matches) / 5))
            test.update(match for _, match in eligible[-count:])
    return set(metadata) - test, test


def source_tree(checkout):
    entries = subprocess.check_output(['git', '-C', str(checkout), 'ls-tree', '-r', PIN,
                                       'data/matches', 'data/events'], text=True)
    match_indexes, events = {}, {}
    for line in entries.splitlines():
        info, path = line.split('\t', 1)
        oid = info.split()[2]
        parts = path.split('/')
        if path.endswith('.json') and parts[1] == 'matches':
            match_indexes[path] = oid
        elif path.endswith('.json') and parts[1] == 'events' and Path(path).stem.isdigit():
            events[Path(path).stem] = oid
    if len(events) != EXPECTED_MATCHES:
        raise ValueError(f'Expected {EXPECTED_MATCHES} unique event files, found {len(events)}')
    return match_indexes, events


@contextmanager
def blob_reader(checkout):
    with subprocess.Popen(['git', '-C', str(checkout), 'cat-file', '--batch'],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        def read(oid):
            process.stdin.write(oid.encode('ascii') + b'\n')
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[0].decode() != oid or header[1] != b'blob':
                raise ValueError(f'Missing Git blob {oid}. Use a complete shallow checkout of the pinned source.')
            size = int(header[2])
            raw = process.stdout.read(size)
            if len(raw) != size or process.stdout.read(1) != b'\n':
                raise ValueError(f'Truncated Git blob {oid}')
            if hashlib.sha1(f'blob {size}\0'.encode() + raw).hexdigest() != oid:
                raise ValueError(f'Git blob checksum mismatch: {oid}')
            return json.loads(raw)

        yield read
        process.stdin.close()
        if process.wait() != 0:
            raise ValueError('StatsBomb Git blob reader failed')


def collect_metadata(indexes, events, read):
    metadata = {}
    for index, oid in sorted(indexes.items()):
        competition = index.split('/')[2]
        for row in read(oid):
            match = str(row['match_id'])
            value = (competition, row['match_date'])
            if match in metadata and metadata[match] != value:
                raise ValueError(f'Conflicting metadata for match {match}')
            metadata[match] = value
    missing = metadata.keys() - events.keys()
    if missing:
        raise ValueError(f'Coverage mismatch: {len(missing)} indexed matches lack events')
    metadata.update((match, (UNINDEXED, '')) for match in events.keys() - metadata.keys())
    return metadata


def previous_matches():
    old = json.loads((ROOT / 'experiments' / 'final_xg_v2.json').read_text(encoding='utf-8'))
    reserved = set(old['data']['development']['match_ids']) | set(old['data']['holdout']['match_ids'])
    finals = ROOT / 'Data' / 'Raw_Statsbomb_Data' / 'CL_Final_Match_Data'
    for path in finals.glob('*.json'):
        reserved.update(str(row['match_id']) for row in json.loads(path.read_bytes()))
    return reserved


def collect_rows(match_ids, events, read, seen_shots=None):
    rows, audit, malformed = [], Counter(), Counter()
    used_matches, no_supported = set(), []
    if seen_shots is None:
        seen_shots = set()
    for match in sorted(match_ids, key=int):
        for event in read(events[match]):
            if event['type']['name'] != 'Shot':
                continue
            if event['id'] in seen_shots:
                raise ValueError(f"Duplicate shot event ID in source: {event['id']}")
            seen_shots.add(event['id'])
            audit['shot_events'] += 1
            if event['period'] == 5:
                audit['shootout_excluded'] += 1
                continue
            try:
                shot, goal, reference = parse_shot(event)
            except (KeyError, TypeError, ValueError) as exc:
                audit['malformed_source_excluded'] += 1
                reason = ('missing ' + str(exc) if isinstance(exc, KeyError)
                          else str(exc).partition(' on event ')[0])
                malformed[reason] += 1
                continue
            try:
                if not is_inside_penalty_box(shot['x'], shot['y']):
                    audit['outside_penalty_area'] += 1
                    continue
                vector = shot_vector(shot)
            except ValueError:
                audit['invalid_geometry_excluded'] += 1
                continue
            if vector is None:
                audit['undefined_geometry_excluded'] += 1
                continue
            rows.append((match, shot, vector, goal, reference))
            used_matches.add(match)
        if match not in used_matches:
            no_supported.append(match)
    audit['scored'] = len(rows)
    audit['penalties_scored'] = sum(row[1]['is_penalty'] for row in rows)
    return rows, {'counts': dict(audit), 'malformed_source_reasons': dict(malformed),
                  'matches_with_scored_shots': len(used_matches), 'matches_without_supported_shots': no_supported}


def fit_and_export(rows, path):
    x = np.array([row[2] for row in rows])
    y = np.array([row[3] for row in rows])
    groups = [row[0] for row in rows]
    search = GridSearchCV(make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
                          {'logisticregression__C': REGULARIZATION}, cv=GroupKFold(5),
                          scoring='neg_log_loss', error_score='raise')
    search.fit(x, y, groups=groups)
    scaler = search.best_estimator_.named_steps['standardscaler']
    regression = search.best_estimator_.named_steps['logisticregression']
    weights = regression.coef_[0] / scaler.scale_
    write_json(path, {'schema_version': 1, 'kind': 'logistic_xg', 'model_version': VERSION,
                      'shot_scope': SHOT_SCOPE, 'features': list(FEATURES),
                      'intercept': float(regression.intercept_[0] - weights @ scaler.mean_),
                      'coefficients': weights.tolist(), 'statsbomb_commit': PIN})
    model = load_model(path)
    np.testing.assert_allclose([model.predict(row[1]) for row in rows], search.predict_proba(x)[:, 1],
                               rtol=1e-12, atol=1e-14)
    return model, {'selected_C': search.best_params_['logisticregression__C'], 'validation_log_loss': {
        str(c): -float(score) for c, score in zip(REGULARIZATION, search.cv_results_['mean_test_score'])}}


def paired_intervals(rows, labels, expanded, previous, repeats=2000):
    """Resample whole matches for intervals on the paired score differences."""
    if not rows:
        return {}
    _, match = np.unique([row[0] for row in rows], return_inverse=True)
    counts = np.bincount(match)
    sample = np.random.default_rng(42).integers(len(counts), size=(repeats, len(counts)))
    sample_counts = counts[sample].sum(axis=1)
    y = np.asarray(labels, dtype=float)
    left, right = np.asarray(expanded), np.asarray(previous)
    epsilon = np.finfo(float).eps

    def loss(p):
        p = np.clip(p, epsilon, 1 - epsilon)
        return -(y * np.log(p) + (1 - y) * np.log1p(-p))

    differences = {'brier': (left - y) ** 2 - (right - y) ** 2,
                   'log_loss': loss(left) - loss(right)}
    output = {}
    for name, delta in differences.items():
        sums = np.bincount(match, weights=delta)
        distribution = sums[sample].sum(axis=1) / sample_counts
        output[name] = {'expanded_minus_previous': float(delta.mean()),
                        'match_bootstrap_95_interval': np.quantile(distribution, [0.025, 0.975]).tolist()}
    return output


def paired_previous(rows, candidate, prior, *, intervals=False):
    labels = [row[3] for row in rows]
    trained = [candidate.predict(row[1]) for row in rows]
    original = [prior.predict(row[1]) for row in rows]
    result = {'expanded': metrics(labels, trained), 'previous': metrics(labels, original),
              'calibration': {'expanded': calibration(labels, trained), 'previous': calibration(labels, original)}}
    if intervals:
        result['paired_differences'] = paired_intervals(rows, labels, trained, original)
    return result


def run(checkout, output, cache=None, workers=24):
    indexes, events = source_tree(checkout)
    reader = blob_reader(checkout)
    if cache is not None:
        source = VerifiedCache(cache)
        entries = [*sorted(indexes.items()), *((f'data/events/{match}.json', oid)
                    for match, oid in sorted(events.items()))]
        source.prepare(entries, workers)
        reader = nullcontext(source.read)
    with reader as read:
        metadata = collect_metadata(indexes, events, read)
        previously_used = previous_matches()
        development, holdout = match_split(metadata, previously_used)
        if not holdout or development & holdout or holdout & previously_used or development | holdout != set(events):
            raise ValueError('Invalid or contaminated match split')
        print(f'Auditing {len(development)} development matches and reserving {len(holdout)} fresh test matches', flush=True)
        seen_shots = set()
        train, dev_audit = collect_rows(development, events, read, seen_shots)
        model, selection = fit_and_export(train, output / 'models' / 'open_data_xg_v1.json')
        del train
        print('Candidate fitted. Reading reserved match events.', flush=True)
        test, test_audit = collect_rows(holdout, events, read, seen_shots)
    prior = load_model()
    scores = evaluate(test, model)
    by_competition = defaultdict(list)
    for row in test:
        by_competition[metadata[row[0]][0]].append(row)
    indexed_test = [row for row in test if metadata[row[0]][0] != UNINDEXED]
    report = {'model_version': VERSION, 'statsbomb_commit': PIN, 'sklearn_version': sklearn.__version__,
              'prior_model_version': prior.version, 'matches_audited': len(events), 'shot_scope': SHOT_SCOPE,
              'split_rule': ('Newest fresh approximately 20% per indexed competition, with a fixed match-ID hash for unindexed files. '
                             'Prior development, holdout and project-final matches are excluded from final testing.'),
              'unindexed_matches': sum(comp == UNINDEXED for comp, _ in metadata.values()),
              'development_matches': sorted(development, key=int), 'holdout_matches': sorted(holdout, key=int),
              'competition_counts': {group: dict(Counter(metadata[m][0] for m in matches))
                                     for group, matches in [('development', development), ('holdout', holdout)]},
              'data': {'development': dev_audit, 'holdout': test_audit}, 'model_selection': selection,
              'paired_previous': paired_previous(test, model, prior, intervals=True), 'holdout': scores,
              'paired_by_metadata': {'indexed': paired_previous(indexed_test, model, prior),
                                     'unindexed': paired_previous(by_competition[UNINDEXED], model, prior)},
              'paired_by_competition': {competition: paired_previous(rows, model, prior)
                                       for competition, rows in by_competition.items()}}
    # Sort object keys so randomized set iteration cannot change the output bytes.
    path = output / 'experiments' / 'open_data_xg_v1.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + '\n', encoding='utf-8')
    plot_curves(scores, output / 'experiments' / 'open_data_xg_calibration.png',
                title='StatsBomb Open Data · fresh competition holdouts · penalty-area shots')
    print(json.dumps({'model_selection': selection, 'paired_previous': {
        key: report['paired_previous'][key] for key in ('expanded', 'previous')}}, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('statsbomb_checkout', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT)
    parser.add_argument('--cache', type=Path, help='Verify and download files using the pinned Git tree')
    parser.add_argument('--workers', type=int, default=24, help='HTTPS download concurrency when using a cache')
    args = parser.parse_args()
    if not 1 <= args.workers <= 32:
        parser.error('--workers must be between 1 and 32')
    run(args.statsbomb_checkout, args.output, args.cache, args.workers)


if __name__ == '__main__':
    main()
