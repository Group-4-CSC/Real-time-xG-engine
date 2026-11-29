"""Opt-in, standard-library inference for versioned logistic xG coefficients."""

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from Analytics.xg_features import prepare_shot_features
from Analytics.xg_geometry import calculate_shot_angle, calculate_shot_distance, is_inside_penalty_box

BODY_PARTS = ('left_foot', 'right_foot', 'head', 'other')
FEATURES = ('distance_m', 'angle_deg', *BODY_PARTS, 'is_penalty')
MODEL_VERSION = 'final-xg-v2'
SHOT_SCOPE = 'penalty_area_only'
ARTIFACT_NAME = 'final_xg_v2.json'
DEFAULT_ARTIFACT = Path(__file__).parent / 'models' / ARTIFACT_NAME


def shot_vector(shot):
    """Use pre-shot inputs only. An omitted penalty flag implies non-penalty."""
    if not isinstance(shot, dict):
        raise ValueError('shot must be a dictionary')
    missing = {'x', 'y', 'body_part'} - shot.keys()
    if missing:
        raise ValueError(f'missing shot fields: {", ".join(sorted(missing))}')
    penalty = shot.get('is_penalty', False)
    if not isinstance(penalty, bool):
        raise ValueError('is_penalty must be a boolean')
    try:
        prepared = prepare_shot_features(shot['x'], shot['y'], shot['body_part'])
    except OverflowError as exc:
        raise ValueError('coordinates must be finite numbers from 0 to 100') from exc
    x, y = prepared['x_coord'], prepared['y_coord']
    if not is_inside_penalty_box(x, y):
        return None
    angle = calculate_shot_angle(x, y)
    if angle is None:
        return None
    body = prepared['body_part']
    return (calculate_shot_distance(x, y), angle, *(int(body == part) for part in BODY_PARTS), int(penalty))


class ModelArtifactError(ValueError):
    """The requested model could not be loaded or is incompatible."""


@dataclass(frozen=True)
class LogisticXG:
    version: str
    intercept: float
    coefficients: tuple[float, ...]

    def predict(self, shot):
        vector = shot_vector(shot)
        if vector is None:
            return None
        logit = self.intercept + math.fsum(weight * value for weight, value in zip(self.coefficients, vector))
        if logit >= 0:
            return 1 / (1 + math.exp(-logit))
        exponential = math.exp(logit)
        return exponential / (1 + exponential)


def _number(value):
    # Bound artifact magnitudes well above fitted weights to guard arithmetic.
    return type(value) in (int, float) and -1e6 <= value <= 1e6


def load_model(path=DEFAULT_ARTIFACT):
    """Validate JSON coefficients. No pickle, training, or silent fallback."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or type(data.get('schema_version')) is not int
                or data['schema_version'] != 1 or data.get('kind') != 'logistic_xg'
                or data.get('features') != list(FEATURES)
                or data.get('shot_scope') != SHOT_SCOPE):
            raise ValueError('incompatible artifact schema, feature order, or shot scope')
        version, intercept, weights = data['model_version'], data['intercept'], data['coefficients']
        if (not isinstance(version, str) or not version.strip() or not _number(intercept)
                or not isinstance(weights, list) or len(weights) != len(FEATURES)
                or not all(_number(weight) for weight in weights)):
            raise ValueError('invalid model version or coefficients')
        return LogisticXG(version, intercept, tuple(weights))
    except (OSError, KeyError, ValueError) as exc:
        raise ModelArtifactError(f'Cannot load trained xG artifact {path}: {exc}') from exc


@lru_cache(maxsize=1)
def _default_model():
    return load_model()


def compute_xg(shot):
    """Return in-box xG, or None for out-of-box or undefined geometry."""
    return _default_model().predict(shot)
