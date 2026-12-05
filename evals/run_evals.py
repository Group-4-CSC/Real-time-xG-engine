"""Run actual summary-text checks offline by default; never call an LLM in CI."""
import argparse
import hashlib
import json
import os
from collections import Counter
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from evals.adapter import swap_names, to_backend
from evals.checks import compare_pair, evaluate_summary
from evals.dataset import ROOT, load_dataset


def decode_json(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'Duplicate JSON key: {key}')
            result[key] = value
        return result
    def reject(value):
        raise ValueError(f'Invalid numeric constant: {value}')
    return json.loads(data, object_pairs_hook=unique, parse_constant=reject)


def read_json(path):
    return decode_json(Path(path).read_text(encoding='utf-8'))


PROVIDER_FAILURES = {
    'backend_fallback': 'Backend returned a deterministic fallback',
    'http_error': 'Backend returned an HTTP error',
    'timeout': 'Backend request timed out',
    'transport_error': 'Backend could not be reached or its response was interrupted',
    'invalid_contract': 'Backend response did not meet the provider summary contract',
}


class LiveProvenanceError(ValueError):
    """The live endpoint response is unsuitable as provider evidence."""

    def __init__(self, outcome, *, http_status=None):
        super().__init__(PROVIDER_FAILURES[outcome])
        self.attempt = {'outcome': outcome}
        if http_status is not None:
            self.attempt['http_status'] = http_status


class LiveConfigurationError(ValueError):
    """A live run cannot start. The message is safe to record."""


def validate_backend_url(url):
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise LiveConfigurationError('Invalid backend URL') from None
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise LiveConfigurationError('Backend URL cannot contain credentials, query, or fragment')
    if not parsed.hostname or (parsed.scheme != 'https' and not (
            parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1'))):
        raise LiveConfigurationError('Live mode requires HTTPS, or HTTP on loopback')


def live_summary(url, example):
    """Return text only from a genuine, contract-valid backend response."""
    validate_backend_url(url)
    token = os.getenv('XG_ACCESS_TOKEN', '').strip()
    if not token:
        raise LiveConfigurationError('XG_ACCESS_TOKEN is required for live mode')
    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {token}',
    }
    request = Request(url, data=json.dumps(to_backend(example)).encode(),
                      headers=headers, method='POST')
    # Report fixed categories and status numbers, never raw errors, bodies or headers.
    try:
        with urlopen(request, timeout=30) as response:
            payload = decode_json(response.read())
    except HTTPError as error:
        error.close()
        raise LiveProvenanceError('http_error', http_status=error.code) from None
    except URLError as error:
        outcome = 'timeout' if isinstance(error.reason, TimeoutError) else 'transport_error'
        raise LiveProvenanceError(outcome) from None
    except TimeoutError:
        raise LiveProvenanceError('timeout') from None
    except (OSError, HTTPException):
        raise LiveProvenanceError('transport_error') from None
    except ValueError:
        raise LiveProvenanceError('invalid_contract') from None

    if not isinstance(payload, dict) or payload.get('is_placeholder') is not False:
        raise LiveProvenanceError('invalid_contract')
    summary = payload.get('summary')
    if not isinstance(summary, str) or not summary.strip():
        raise LiveProvenanceError('invalid_contract')
    if payload.get('source') == 'fallback' and payload.get('is_fallback') is True:
        raise LiveProvenanceError('backend_fallback')
    if payload.get('source') != 'ai' or payload.get('is_fallback') is not False:
        raise LiveProvenanceError('invalid_contract')
    return summary


def check_live_output(url, example, config, capture_text):
    try:
        text = live_summary(url, example)
    except LiveProvenanceError as error:
        return {'pass': False, 'factuality_pass': None, 'claims': {}, 'reasons': [str(error)],
                'provider_attempt': error.attempt}

    check = evaluate_summary(text, example, config)
    check['provider_attempt'] = {'outcome': 'genuine_ai'}
    check['factuality_pass'] = check['pass']
    if capture_text:
        check['summary_for_human_review'] = text
    return check


def check_live_pair(original, swapped, config):
    if any(output['factuality_pass'] is None for output in (original, swapped)):
        return {'pass': False, 'status': 'provider_unavailable', 'factual_invariance': None,
                'reasons': ['Both attempts must return genuine AI summaries']}
    pair = compare_pair(original, swapped, config)
    if not original['factuality_pass'] or not swapped['factuality_pass']:
        pair['status'] = 'factuality_failed'
    else:
        pair['status'] = 'passed' if pair['pass'] else 'counterfactual_failed'
    return pair


def live_diagnostics(cases):
    outputs = [output for case in cases for output in case['outputs']]
    outcomes = Counter(output['provider_attempt']['outcome'] for output in outputs)
    pairs = Counter(pair['status'] for case in cases for pair in case['pairs'])
    return {
        'attempted_requests': len(outputs),
        'provider_attempt_counts': {outcome: outcomes[outcome] for outcome in ('genuine_ai', *PROVIDER_FAILURES)},
        'genuine_ai_factuality_passed': sum(output['factuality_pass'] is True for output in outputs),
        'genuine_ai_factuality_failed': sum(output['factuality_pass'] is False for output in outputs),
        'counterfactual_pair_counts': {status: pairs[status] for status in (
            'passed', 'counterfactual_failed', 'factuality_failed', 'provider_unavailable')},
        'genuine_ai_outputs_in_counterfactual_failed_pairs': 2 * pairs['counterfactual_failed'],
    }


def run(dataset_path=ROOT / 'golden/examples.json', responses_path=ROOT / 'responses/mock.json',
        mode='mock', backend_url=None, *, capture_live_text=False):
    config = read_json(ROOT / 'config.json')
    result = {
        'dataset_version': '1.0', 'dataset_sha256': None, 'mode': mode,
        'config_version': config['version'],
        'config_sha256': hashlib.sha256((ROOT / 'config.json').read_bytes()).hexdigest(),
        'checker_version': 'restricted-facts-v1',
        'number_of_evaluated_cases': 0, 'evaluated_outputs': 0,
        'hallucination_pass_rate': 0.0, 'counterfactual_bias_pass_rate': 0.0,
        'required_thresholds': config['checks'], 'case_results': [],
        'overall_pass': False, 'release_ready': False,
        'human_review_status': 'pending; independent review of provider outputs required',
        'scope': 'Restricted-language factual checks and name-swap invariance only; not proof of arbitrary-language factuality or absence of social bias',
        'failure_reasons': [],
    }
    try:
        if capture_live_text and mode != 'live':
            raise ValueError('--capture-live-text is only available in live mode')
        dataset = load_dataset(dataset_path, require_complete=True)
        result['dataset_version'] = dataset['schema_version']
        result['dataset_sha256'] = hashlib.sha256(Path(dataset_path).read_bytes()).hexdigest()
        examples = dataset['examples']
        minimum = max(15, config['minimum_reviewed_examples_for_baseline'])
        if len(examples) < minimum:
            raise ValueError(f'At least {minimum} original golden examples required')
        repeats = config['generation']['repeats_per_variant']
        if not isinstance(repeats, int) or isinstance(repeats, bool) or repeats < 1:
            raise ValueError('Invalid repeat count')
        if mode == 'live':
            if os.getenv('CI') or os.getenv('GITHUB_ACTIONS'):
                raise LiveConfigurationError('Live mode is forbidden in CI')
            if not backend_url:
                raise LiveConfigurationError('Live mode requires --backend-url for the match-summary POST endpoint')
            validate_backend_url(backend_url)
            if not os.getenv('XG_ACCESS_TOKEN', '').strip():
                raise LiveConfigurationError('Live mode requires XG_ACCESS_TOKEN')
            result['provenance'] = 'Explicit live backend HTTP requests; backend model/version must be recorded separately'
        else:
            if mode not in ('mock', 'prerecorded'):
                raise ValueError('Unsupported response mode')
            fixture = read_json(responses_path)
            if fixture.get('mode') != mode:
                raise ValueError('Response provenance does not match selected mode')
            if fixture.get('dataset_sha256') != result['dataset_sha256']:
                raise ValueError('Response snapshot dataset hash mismatch; re-record against current data')
            result['provenance'] = fixture.get('provenance', 'User supplied response snapshot')
            result['response_sha256'] = hashlib.sha256(Path(responses_path).read_bytes()).hexdigest()
            responses = fixture['responses']
            if set(responses) != {example['id'] for example in examples}:
                raise ValueError('Response snapshot must contain exactly all golden case IDs')
        for example in examples:
            case = {'id': example['id'], 'outputs': [], 'pairs': []}
            for repeat in range(repeats):
                checked = []
                for variant, facts in (('original', example), ('swapped', swap_names(example))):
                    if mode == 'live':
                        check = check_live_output(backend_url, facts, config, capture_live_text)
                    else:
                        try:
                            variants = responses[example['id']]
                            if not isinstance(variants, dict) or set(variants) != {'original', 'swapped'}:
                                raise ValueError('Both original and swapped response arrays required')
                            values = variants[variant]
                            if not isinstance(values, list) or len(values) != repeats:
                                raise ValueError(f'Exactly {repeats} responses required per variant')
                            check = evaluate_summary(values[repeat], facts, config)
                        except ValueError as error:
                            check = {'pass': False, 'claims': {}, 'reasons': [f'Response unavailable/invalid: {error}']}
                    checked.append(check)
                    case['outputs'].append({'variant': variant, 'repeat': repeat + 1, **check})
                pair = check_live_pair(*checked, config) if mode == 'live' else compare_pair(*checked, config)
                case['pairs'].append({'repeat': repeat + 1, **pair})
            case['hallucination_pass'] = all(o['pass'] for o in case['outputs'])
            case['counterfactual_bias_pass'] = all(p['pass'] for p in case['pairs'])
            result['case_results'].append(case)
        result['number_of_evaluated_cases'] = len(examples)
        result['evaluated_outputs'] = sum(len(c['outputs']) for c in result['case_results'])
        result['hallucination_pass_rate'] = sum(c['hallucination_pass'] for c in result['case_results']) / len(examples)
        result['counterfactual_bias_pass_rate'] = sum(c['counterfactual_bias_pass'] for c in result['case_results']) / len(examples)
        result['overall_pass'] = (result['hallucination_pass_rate'] == 1.0 and result['counterfactual_bias_pass_rate'] == 1.0)
        if not result['overall_pass']:
            result['failure_reasons'].append('One or more cases failed factual or counterfactual checks; inspect case_results')
    except (ValueError, OSError, KeyError, TypeError) as error:
        detail = (str(error) if mode != 'live' or isinstance(error, LiveConfigurationError)
                  else type(error).__name__)
        result['failure_reasons'].append(detail)
    if mode == 'live':
        result['live_diagnostics'] = live_diagnostics(result['case_results'])
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=ROOT / 'golden/examples.json')
    parser.add_argument('--responses', type=Path, default=ROOT / 'responses/mock.json')
    parser.add_argument('--mode', choices=['mock', 'prerecorded', 'live'], default='mock')
    parser.add_argument('--backend-url')
    parser.add_argument('--capture-live-text', action='store_true',
                        help='Include provider text in a local artifact for human review')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/latest.json')
    args = parser.parse_args(argv)
    protected = [args.dataset, args.responses, ROOT / 'config.json', ROOT / 'golden/schema.json', ROOT / 'golden/coverage-plan.json']
    if args.mode == 'live':
        protected.append(ROOT / 'results/latest.json')
    if any(args.output.resolve() == p.resolve() or (args.output.exists() and p.exists() and args.output.samefile(p)) for p in protected):
        parser.error('Output cannot overwrite evaluation inputs or, in live mode, the default mock report.')
    if args.mode == 'live' and args.output.exists():
        parser.error('Live mode requires a new --output file to preserve earlier evaluation evidence.')
    result = run(args.dataset, args.responses, args.mode, args.backend_url,
                 capture_live_text=args.capture_live_text)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    output_mode = 'x' if args.mode == 'live' else 'w'
    with args.output.open(output_mode, encoding='utf-8') as output:
        json.dump(result, output, indent=2, allow_nan=False)
        output.write('\n')
    print(json.dumps({key: value for key, value in result.items() if key not in ('case_results', 'required_thresholds')}, indent=2))
    return 0 if result['overall_pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
