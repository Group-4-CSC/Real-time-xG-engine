# xG Insights Analytics

The deployed application uses a **geometry-based expected goals (xG) heuristic**
for shots inside the attacking penalty area. Each supported shot receives a
probability estimate between 0 and 1. The model's coefficients are fixed by hand,
so the heuristic is **untrained and uncalibrated**.

## How a shot gets an xG value

1. [`xg_features.py`](xg_features.py) preprocesses `x`, `y`, and `body_part`.
   It converts numeric coordinates to floats and rejects booleans and nonnumeric
   inputs. It trims and lowercases the body-part string and replaces spaces with
   underscores, so `"Left Foot"` becomes `left_foot`. Unrecognized body-part
   strings use the `other` category.
2. [`xg_geometry.py`](xg_geometry.py) validates finite coordinates in the range
   0–100 and scales them to a **105 × 68 m** reference pitch. The shot attacks
   toward `x = 100`. Distance is the straight-line distance in meters from the
   shot to the goal center. The shooting angle is the angle in degrees between
   the vectors from the shot to the two posts of a **7.32 m** goal. The angle is
   undefined at either goalpost.
3. [`xg_model.py`](xg_model.py) checks eligibility and scores the shot. The
   attacking penalty area extends **16.5 m** from the goal line and is
   **40.32 m** wide, including its boundary. The model returns `None` for a
   valid shot outside the box or with an undefined angle. Invalid input raises
   `ValueError`. Shot outcome and `statsbomb_xg` do not enter the calculation.

### Coefficients and sigmoid

| Term | Coefficient or modifier |
| --- | ---: |
| Intercept | −1.5 |
| Distance in meters | −0.12 per meter |
| Shooting angle in degrees | +0.025 per degree |
| Left foot | 0.0 |
| Right foot | 0.0 |
| Head | −0.7 |
| Other | −0.25 |

The weighted sum is the logit. More distance lowers the estimate, while a wider
angle raises it. The sigmoid converts the logit to an xG estimate. This is the
scoring step from [`compute_xg()`](xg_model.py).

```python
    logit = (
        LOGIT_INTERCEPT
        + DISTANCE_COEFFICIENT * distance
        + ANGLE_COEFFICIENT * angle
        + BODY_PART_MODIFIERS[body_part]
    )
    return 1.0 / (1.0 + math.exp(-logit))
```

## Team xG, player xG, and xG differential

| Statistic | Calculation |
| --- | --- |
| Team xG | Sum every calculated shot probability for the team in the selected match and period. |
| Player xG | Apply the same sum to that player's shots for the team in the selection. |
| xG differential (xGD) | Subtract the second team's xG from the first team's xG. The historical report uses home minus away. React labels the teams in display order. |
| Actual goals | Count every goal outcome, including goals from unsupported shots. The separate **Goals minus xG** comparison counts only goals among shots with calculated xG. |

Unsupported and pending shots still count toward shot totals. React shows
coverage alongside a partial xG total. A group with zero calculated shots has
unavailable xG, and xGD requires a numeric total for both teams. A calculated
value of `0` is valid.

For the 2017 Juventus–Real Madrid final, the actual score was **1–4**. Juventus
had **0.232 xG** from 4 of 9 shots and Real Madrid had **1.212 xG** from 10 of 18
shots. Juventus's xGD was **−0.980** before display rounding to two decimals.

## Verified historical dataset

The checked-in StatsBomb dataset covers **14 Champions League finals, 429 shots,
and 47 goals**. It includes regulation and extra time (periods 1–4) and excludes
penalty shootouts. The [scored shot export](experiments/historical_shots_scored.csv)
and [match and player report](experiments/historical_match_acceptance.json) record
the following results.

| xG status | Shots | Meaning |
| --- | ---: | --- |
| `calculated` | 247 | Numeric project xG |
| `unsupported` | 182 | No project xG. All 182 shots in this dataset were outside the box. |
| `pending` | 0 | No project xG yet. The API uses this status when inputs are missing or invalid. |

The total xG across calculated shots was **30.2497368299**. The 47 goals
reconciled with the 28 team scores in the match metadata. The scored export
preserves the original StatsBomb xG as a separate reference on all shots.

## Django, MongoDB, and React integration

- **Django scoring.** `POST /api/xg/calculate/` calls the heuristic for a single
  shot and returns `xg_status: "computed"` with xG rounded to four decimals, or
  `xg_status: "unsupported"` with JSON `null`. It returns the result without
  writing to MongoDB. [Scoring endpoint](../football-xg-backend/api/views.py)
- **Historical match reads.** The signed-in `GET /api/matches/` endpoint reads
  MongoDB's `matchCollection` and `shotCollection` and joins them by match ID.
  It uses a valid stored numeric xG when present and preserves a stored
  `unsupported` status when no valid number is present. For other unscored shots
  it calls the same heuristic during the read. The response includes `xg`,
  `xg_status` (`calculated`, `unsupported`, or `pending`), and separate
  `statsbomb_xg`. Calculating during a read leaves the database unchanged.
  [Matches endpoint implementation](../football-xg-backend/api/matches.py)
- **React.** The signed-in workspace in live mode loads those records. The
  Dashboard, Match Summary, and Shot Map use the per-shot values and status to
  show totals, coverage, and filters. Demo CSV import uses supplied xG values
  locally in the browser. [Aggregation helper](../frontend/src/components/vizShared.js)
  · [Deployed frontend](https://group-4-csc.github.io/Real-time-xG-engine/)

The [deployed QA record](../docs/final-qa-review.md#december-5-2026--deployed-application-verification)
documents signed-in API access and a response containing 14 matches and 429 shots,
including 247 calculated and 182 unsupported. Those checks verified the API
response. Confirming the values persisted in Atlas requires a direct database
export because the API can fill in xG on read.

## Reproduce the checks

Use Python 3.12 from the repository root. The heuristic itself uses only the
Python standard library. Install the ML requirements to run the **full Analytics
suite**, which also tests the experimental pipeline.

```bash
python -m pip install -r Analytics/requirements-ml.txt
python -m unittest discover -s Analytics -p 'test_*.py'
python -m Analytics.data_smoke_check
python -m Analytics.score_historical_xg --output-directory Analytics/.venv/historical-scoring
```

Choose a fresh output directory for each historical export. On Windows with the
Python launcher, use `py -3.12` in place of `python`.

For Django checks, install the backend dependencies and run
`python manage.py test api` from `football-xg-backend/`. For the browser check,
run the following from `frontend/`. Playwright starts the local Vite server
and uses the checked-in scored CSV.

```bash
npm ci
npx playwright install chromium
npx playwright test tests/historical-match-acceptance.spec.js
```

For this README update, **54 Analytics tests** and **97 Django API tests**
passed. The smoke check covered 429 source shots with zero errors. The recreated
CSV and JSON exports matched the checked-in files exactly. The historical
Playwright test passed and verified scorelines, both team xG totals, xGD,
coverage, and player totals across all 14 finals. See the
[historical acceptance evidence](../docs/final-acceptance.md) and the
[green final CI run](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/47609429872).

## Historical logistic-regression experiment

The offline [experiment](train_xg.py) tested whether learning coefficients from
actual goals could improve on the hand-set heuristic using the same distance,
angle, and body-part features. It held out whole matches and evaluated both
models on the same **78 supported shots from five finals**. Actual goals were
the training labels, and StatsBomb xG stayed out of the features.

| Model | Brier score (lower is better) | Log loss (lower is better) |
| --- | ---: | ---: |
| Experimental logistic regression | 0.129429 | 0.411071 |
| Deployed heuristic | 0.126162 | 0.405393 |

The experiment scored worse on both metrics in this one split and was never
deployed. The [saved experiment report](experiments/logistic_seed42.json)
contains the exact metrics, match split, and paired predictions.

## Limitations and credits

The heuristic uses a single reference pitch and a small, selective dataset of
finals for validation. It omits defender pressure, goalkeeper position, and
shot-type context, including a separate penalty indicator. Supported-shot
totals should be interpreted alongside coverage. The reported holdout results
are limited to the finals in that split and do not establish calibration.

Historical event data comes from [StatsBomb Open Data](https://github.com/statsbomb/open-data).
See the [data README](Data/README.md) for cleaning and import details.

## AI Assistance and Personal Verification

GitHub Copilot, ChatGPT, and Codex assisted with development, technical
explanations, implementation, regression testing, documentation, and code
review. Copilot helped with feature preprocessing and tests. ChatGPT helped
with planning, explanations, review, and Git. Codex helped implement and test
the experimental pipeline and checked this README against the source and
recorded results.

The analytics owner personally reviewed and verified the feature preprocessing,
shot geometry calculations, xG heuristic, experimental logistic regression
pipeline, feature and label separation, match-grouped training and testing,
evaluation metrics, and model limitations.

The experiment and automated tests were rerun and verified locally, including
the Windows PowerShell execution workflow. Historical scoring results were
validated against the committed Champions League dataset.

Following evaluation, the team decided to retain the geometry-based heuristic
in the deployed application. The experimental logistic regression pipeline
remains separate as documented research and development evidence.

Final implementation decisions, verification, and acceptance were completed by
the project team.
