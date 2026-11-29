# xG Insights: Python Analytics / Machine Learning

This package contains reusable shot preprocessing and geometry, the existing
untrained xG heuristic, and a separate experimental logistic-regression pipeline.
The experiment does **not** change `compute_xg()`, the Django API, frontend, or database.
It runs offline on the committed cleaned StatsBomb CSV and requires no credentials.

## Run the Friday milestone experiment

From the repository root, using Python 3.12 or newer.

Linux/macOS (Bash):

```bash
python -m venv Analytics/.venv
source Analytics/.venv/bin/activate
python -m pip install -r Analytics/requirements-ml.txt
python -m Analytics.train_xg --output Analytics/.venv/xg-experiment.json
python -m unittest discover -s Analytics -p 'test_*.py'
```

Windows PowerShell:

```powershell
py -3.12 -m venv Analytics/.venv
.\Analytics\.venv\Scripts\python.exe -m pip install -r Analytics/requirements-ml.txt
.\Analytics\.venv\Scripts\python.exe -m Analytics.train_xg --output Analytics/.venv/xg-experiment.json
.\Analytics\.venv\Scripts\python.exe -m unittest discover -s Analytics -p 'test_*.py'
.\Analytics\.venv\Scripts\python.exe -m Analytics.data_smoke_check
```

The PowerShell commands call the virtual environment's Python directly, so no
activation or execution-policy change is needed. `Analytics/.venv` is ignored by
Git and keeps the environment and generated report out of the review diff.
The Bash equivalent of the smoke check is `python -m Analytics.data_smoke_check`.
Windows commands are provided for portability; validation here ran on Linux.

The ML requirements are separate so existing heuristic/API users do not need
scikit-learn. The experiment uses the standard library to read CSVs; pandas is
only needed for the separate data-cleaning script. During this run, Python
3.12.14, NumPy 2.5.4, SciPy 1.18.1, and scikit-learn 1.9.1 were used.

The default input is `Analytics/Data/Clean_Statsbomb_Data/shotCollection.csv`.
Optional CLI arguments: `--csv PATH`, `--seed INTEGER` (default 42),
`--test-size FRACTION` (default 0.3), and `--output PATH`. The output directory
is created if needed; an existing output file at the specified path is replaced.
The output must not refer to the input CSV: identical paths, equivalent relative
and absolute paths, symbolic links, and hard links to the input are rejected
before training or writing anything.
The command prints the counts, held-out match IDs, and metrics. The optional JSON
also records every held-out shot ID, actual label, and both predictions, plus the
dataset SHA-256 and scikit-learn version. It stores a report, not a deployed or
serialized prediction model. Re-running the command retrains the model.

The actual milestone run is saved in
[`experiments/logistic_seed42.json`](experiments/logistic_seed42.json).
The default seed was used once, without searching for a favorable split or tuning
hyperparameters against the test set. Changing the seed is a new experiment;
do not choose a seed because it produces a better test score.

## How the model works

Logistic regression learns weights that turn a shot's features into a probability
between zero and one. Here its inputs are only:

- Distance to the goal center in meters, from `calculate_shot_distance()`.
- Visible goal angle in degrees, from `calculate_shot_angle()`.
- Normalized body part from `prepare_shot_features()`, encoded as category indicators.

These reuse the existing 105 × 68 meter reference pitch, 7.32 meter goal, and
normalized 0–100 coordinates attacking toward x = 100. The pipeline scales the
two numeric inputs and one-hot encodes body part. Both transformations are fitted
on training shots only. Unseen body-part categories are handled without failing.
The classifier uses L2 regularization with C = 1, lbfgs, and max_iter = 1000;
there is no class reweighting or hyperparameter search.

The training answer (label) is 1 for `outcome == "goal"`, otherwise 0 for the
known non-goal outcomes saved, blocked, off_target, and post. Unknown outcomes
fail validation rather than being silently counted as misses. **Outcome is never
an input feature.** Neither `statsbomb_xg` nor the existing `xg`, shot end
location, player, team, match ID, or any other CSV field enters the model.
Match ID is used only to keep training and test games separate. The feature
function can predict from x, y, and body part without knowing the outcome.

`GroupShuffleSplit` assigns whole matches to training or testing with seed 42
before filtering for model support. `test_size=0.3` holds out 30% of the
unique matches (rounded up: five of fourteen here), not 30% of individual shots.
The resulting supported-shot counts are 169 training and 78 testing.
No match appears in both sets. The model
never fits on test shots or test labels. It is then compared with the untouched
heuristic using exactly the same test-shot IDs and actual labels.

## Actual results

The CSV contains 429 shots from 14 Champions League finals and 47 goals.
The cleaning script excludes period-5 penalty shootouts; periods 1–4 remain,
including six in-match penalties in the full dataset.

Both models are evaluated only on the heuristic's supported scope: shots inside
the attacking penalty box with a defined goal angle. There are 247 supported
shots and 182 excluded shots, all outside the box in this dataset. Excluded shots
are never assigned zero xG and are absent from both models' metrics.

| Split | Matches | Supported shots | Actual goals |
| --- | ---: | ---: | ---: |
| Training | 9 | 169 | 28 |
| Testing | 5 | 78 | 13 |

Test match IDs: `18235`, `18242`, `22912`, `3750200`, `3750201`.
All train IDs and paired predictions are recorded in the JSON report.

| Model | Brier score ↓ | Log loss ↓ |
| --- | ---: | ---: |
| Experimental logistic regression | 0.129429 | 0.411071 |
| Existing heuristic | 0.126162 | 0.405393 |

Lower is better for both metrics. Brier score averages the squared difference
between each predicted probability and the actual 0/1 result. Log loss penalizes
confident wrong predictions particularly strongly. Logistic regression was
slightly worse on this held-out sample: +0.003267 Brier and +0.005678 log loss.
Training a model does not automatically make it better than a hand-written rule.
These results support keeping the experiment separate from the application.

## Tests and validation

`python -m unittest discover -s Analytics -p 'test_*.py'` ran **46 tests, all passing**:
32 existing tests plus 14 experiment tests (7 pipeline tests and 7 input-safety
tests). New checks cover reuse of
geometry, outcome/provider-xG exclusion, parity with heuristic support, disjoint
match splits, complete paired test coverage, actual-goal labels, metric
recomputation, training-only preprocessing, unseen categories, deterministic
reruns, and clear failure on malformed data. Existing tests still check that
unsupported heuristic shots return `None`, not zero.

The CSV loader rejects missing required columns, empty or duplicate shot IDs,
missing, empty, whitespace-only, or whitespace-padded match IDs, unknown
outcomes, and invalid/nonfinite coordinates with row
context. An experiment also rejects an empty CSV, fewer than two matches,
empty supported splits, or training labels containing only one class. Input-safety
tests prove invalid match IDs are rejected before the splitter is constructed,
valid IDs are preserved, output aliases cannot overwrite the input, and a separate
report path still works. Link tests may be skipped on platforms without link
support; none were skipped in the Linux validation run.

## Limitations and next steps

This is a small learning experiment, not a validated production model. Only 14
finals are available and only five are in this test set. Match grouping prevents
same-match leakage but does not make players, teams, or seasons independent.
Finals are a selective sample; performance may not transfer to league matches.
This random split is not a future-season forecast, and one split provides no
uncertainty estimate. No statistical superiority or calibration claim is made.

The model covers penalty-area shots only and omits useful context such as
pressure, goalkeeper position, assist type, and shot type. In-match penalties
are mixed with other shots without a penalty indicator. Body-part categories
are sparse (only two `other` shots in the full dataset). Geometry assumes one
reference pitch size. These choices limit what its probabilities can represent.

A later milestone can add more representative matches, use grouped validation
inside the training set for model selection, inspect calibration, and evaluate
once on a fresh untouched test set. Changing features after reviewing these
results would make this test set development evidence, not an untouched final
benchmark. Model persistence, inference integration, database writes, and model
replacement are outside this milestone.

## Existing modules and data credit

- `xg_features.py`: input/body-part normalization.
- `xg_geometry.py`: coordinate validation, penalty-box support, distance, and angle.
- `xg_model.py`: transparent, untrained heuristic; unchanged by this experiment.
- `data_smoke_check.py`: existing dataset/heuristic checks, runnable with
  `python -m Analytics.data_smoke_check` from the repository root.
- `Data/Data_Cleaning.py`: separate offline conversion of StatsBomb JSON to CSV;
  see `Data/README.md`. The experiment reads the committed CSV without rewriting it.

Data credit: [StatsBomb Open Data](https://github.com/hudl/open-data).

## Team responsibilities and planned integration

The existing division of work remains: Alejandro owns analytics and xG logic,
Joseph owns the Django/DRF backend, and Jason owns MongoDB structure and database
work. Analytics supports shot validation, feature engineering, model evaluation,
and eventual match-level team xG and xGD calculations.

The existing user stories remain project goals:

- Given valid supported penalty-area shots, calculate numeric xG between zero
  and one and eventually save predictions to the database. Unsupported shots
  must remain missing (`None`), never fabricated zeros. This offline experiment
  implements training/evaluation only; it does not implement database persistence.
- Given stored match shots, show total team xG and xG differential in the match
  summary. Any totals that exclude unsupported shots must state that they cover
  supported shots only.

The current API already calls the heuristic through
`POST /api/xg/calculate/`. Replacing it with a trained model, agreeing database
schemas and persistence, and wiring trained predictions into match summaries
require separate team decisions and implementation. The intended integration
remains Django/DRF → analytics model → API response and database storage.

## AI assistance and personal verification

Earlier project documentation records GitHub Copilot assistance with feature
preprocessing and tests, and ChatGPT assistance with planning, explanations,
review, and Git workflow. Codex assisted with this experimental training pipeline,
regression tests, evaluation, documentation, and review fixes. Codex ran the
reported checks; this does not claim the student has personally verified them.

Before submission, the analytics owner should read and explain the feature/label
separation, match split, metrics, and limitations; rerun the experiment and tests
locally; check the PowerShell commands on Windows if applicable; and confirm
that the work and AI disclosure meet the course requirements. Team decisions
and final acceptance remain with the students. Use a feature branch and teammate
review before merging; do not treat this experiment as approval to replace the
application's heuristic.

## Final xG candidate: penalty-area coverage and opt-in inference

This candidate is separate from the original 14-final experiment described above.
On main at `1c02d7a`, Django `/api/xg/calculate/` still calls the penalty-area
heuristic in `Analytics.xg_model`. The shot endpoint requires an outcome and
returns `computed` or `unsupported`. The frontend already handles numeric xG,
`null`, and coverage, and normalizes the API status names for CSV imports. Its
current inputs do not enforce an explicit boolean penalty indicator. The merged
LLM summary API has separate coverage counts and independent mock evals.

### Training data and split

Data source: [StatsBomb Open Data](https://github.com/statsbomb/open-data), revision
`4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`. See the [source terms and media pack](https://github.com/statsbomb/open-data/blob/4b73468fc5b0f1950f9f66fada70ad3a4f9327cb/README.md)
for attribution, logo and public distribution requirements. Raw expanded events
are downloaded into a caller-selected cache and are kept out of this branch.

| Cohort | Matches | In-box shots scored | Out-of-box shots excluded | Penalties scored |
| --- | ---: | ---: | ---: | ---: | ---: |
| La Liga 2015–16 plus available 2017–18 matches, development | 416 | 6,489 | 3,650 | 103 |
| Available La Liga 2020–21 matches, final temporal holdout | 35 | 571 | 268 | 12 |
| Original Champions League finals, secondary historical check | 14 | 247 | 182 | 6 |

The source provides 380 matches for 2015–16, 36 for 2017–18 and 35 for 2020–21.
The latter two are incomplete seasons. The three cohorts had no invalid or
undefined geometry among eligible shots. Period 5 shootouts are excluded
(27 shots in the historical finals). All 429 cleaned historical shots matched
raw events by event ID. `is_penalty` is true only for raw StatsBomb
`shot.type.id == 88` and `shot.type.name == "Penalty"`. Conflicting metadata
fails ingestion. Penalty spot coordinates and shot outcomes are never used to
infer the flag. The existing CSV retains a derived `ShotTypeName` column, but
this training program reads the raw typed events directly.

The holdout season was fixed before any scores were inspected. Five folds using
`GroupKFold` keep each development match together. Logistic regression selects
regularization by mean validation log loss from C = 0.01, 0.1, 1 and 10, fitting
scaling within each fold. C = **0.1** won (mean log loss **0.37131**) and was refit on
all 416 development matches. Neither the holdout nor the older finals are used
for selection or fitting. The latter were already explored in an earlier
experiment, so they are supporting evidence only. Logistic regression was
chosen for a compact, inspectable baseline. Gradient boosting was left out of
this round to avoid introducing an additional model family and tuning protocol.

Features are distance, visible goal angle, normalized body-part indicators and
the penalty flag. Outcomes supply labels only. StatsBomb probabilities are a
benchmark only. Match IDs group data and never reach the feature vector. The
training pipeline and inference share the existing inclusive penalty-area
boundaries. Valid shots outside the area or exactly at a goalpost return `None`.
Invalid coordinates raise `ValueError`. Geometry uses the existing fixed
105 × 68 m reference pitch.

### Held-out results

Lower is better for Brier and log loss. Comparator rows are paired on exactly the
same shots. Both trained and heuristic models covered 571 of 839 non-shootout
holdout shots (68.1%). All 571 had StatsBomb reference xG. The 268 outside-area
shots received no prediction and are excluded from all metrics. For context,
97 of 571 in-box attempts scored (17.0%) versus 14 of 268 outside (5.2%). Those
are observed frequencies for this cohort, not outside-area model estimates.

| In-box cohort and comparator | Shots | Trained Brier | Trained log loss | Comparator Brier | Comparator log loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| All / StatsBomb | 571 | 0.11708 | 0.38450 | 0.10726 | 0.35097 |
| All / heuristic | 571 | 0.11708 | 0.38450 | 0.12791 | 0.41656 |
| In-match penalties / StatsBomb | 12 | 0.19278 | 0.57499 | 0.18862 | 0.56553 |
| Non-penalty headers / StatsBomb | 105 | 0.08167 | 0.28316 | 0.07413 | 0.25538 |
| Other non-penalty shots / StatsBomb | 454 | 0.12327 | 0.40290 | 0.11277 | 0.36740 |

On the 247 matched historical-final shots, trained, heuristic, and StatsBomb
Brier scores were 0.12537, 0.12891, and 0.11107. Log losses were 0.40876, 0.42146,
and 0.36580, respectively.

The [reproducible report](experiments/final_xg_v2.json) includes match IDs, input
hashes, fold scores, coverage/exclusion counts, subgroup pairings, and calibration
bin counts. [Calibration curves](experiments/final_xg_calibration.png) show observed
rates versus mean predictions in occupied equal-width bins. Small high-confidence
bins and 12 held-out penalties make those estimates noisy. The 35-match holdout
represents one partial men's league season, without independent new-league,
women's, youth, or tracking-data validation. Team overlap across seasons is
possible, and game state, defensive pressure, and goalkeeper location are absent.
StatsBomb's reference may use richer inputs and is not ground truth. Consider
additional complete seasons, match-level uncertainty intervals, and more diverse
independent holdouts before switching production scoring. No post-hoc calibration
was fit on test data.

### Reproduce training and inference

From the repository root, with Python 3.12 and a virtual environment active:

```bash
python -m pip install -r Analytics/requirements-final-xg.txt
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/statsbomb/open-data.git ../statsbomb-open-data
# If the upstream HEAD has advanced, fetch the pinned commit into that clone:
git -C ../statsbomb-open-data fetch --depth 1 origin 4b73468fc5b0f1950f9f66fada70ad3a4f9327cb
OPENBLAS_NUM_THREADS=1 python -m Analytics.train_final_xg ../statsbomb-open-data --data-directory ../statsbomb-final-xg-cache --output Analytics
python -m unittest discover -s Analytics -p 'test_*.py'
```

The loader verifies downloaded event and match index bytes against the pinned Git
blob IDs. The versioned JSON model stores the raw-feature coefficients and
intercept after folding training-only standardization into the weights. Training
checks that JSON inference reproduces scikit-learn probabilities. The artifact
ships as Python package data; inference uses only the standard library, validates
the feature order, coefficients, and penalty-area scope, and loads the default model once per process.

```python
from Analytics.trained_xg import compute_xg

probability = compute_xg({"x": 89.52, "y": 50, "body_part": "right_foot", "is_penalty": True})
```

The direct Python function preserves the shot-dict shape. Omission of `is_penalty`
means `False` for legacy callers. For production, require the explicit boolean
from verified source metadata, including explicit `False` for known non-penalties.
Do not rely on that legacy default when shot type is unknown. Custom model
versions can be loaded with `load_model(path).predict(shot)`.

### Verification on the feature branch

- The penalty-area regression tests cover the inclusive box lines, coordinates
  just beyond each line, undefined geometry, and a penalty flag on an
  outside-area shot. Outside-area events count toward coverage diagnostics only.
- The original dev and holdout match IDs remain fixed. The refit replaces the
  earlier full-pitch coefficients with the scope-tagged `final-xg-v2` artifact.

### Django integration and review

1. Deploy the packaged artifact and load it during worker startup when a future
   opt-in setting selects this candidate. Fail startup with an actionable error
   for a missing or invalid artifact. Roll back by explicitly selecting the
   existing heuristic.
2. Add a confirmed boolean `is_penalty` to the trained API serializer and data
   producers, or route only verified shot types to the trained engine. Make
   outcome optional on a future prediction-only endpoint if the contract permits.
   Preserve normalized coordinates and `computed` / `unsupported` response status.
3. Persist the model version with each scored shot. Keep match/team sums and xGD
   internally consistent: sum full-precision numeric xG, exclude `None`, subtract
   away from home only when both totals exist, and avoid mixing model versions
   within comparative aggregates. Round at the display boundary.
4. Shadow score before rollout, check missing coverage and subgroup calibration,
   and obtain independent review. Django still imports `Analytics.xg_model`.

Inspection also found that the current optional *live* LLM evaluator accepts
`is_placeholder: false` without checking `is_fallback`/`source`. The merged
backend uses `is_placeholder: false` for deterministic fallback too. Review that
contract before interpreting live LLM evidence. The offline LLM mock suite is
independent of this xG model. Existing frontend lint warnings also remain.

### AI assistance and corrections

Codex assisted with implementation, tests, training, and reporting. An initial
sparse Git checkout of the selected event blobs stalled. The final reproducible
path fetches only selected files and verifies each against the pinned Git tree.
The first inference path inherited an `OverflowError` for enormous integer
coordinates from float conversion. It now reports `ValueError`, with a regression
case. The revised scope tests now use the same normalized edge coordinates
as the existing geometry tests. Reviewers should independently reproduce the holdout, verify StatsBomb
terms, and approve the integration contract and calibration before enabling use.

### Full StatsBomb Open Data expansion experiment

The separately packaged `open-data-penalty-area-v1` candidate audits every match
with an event file at the same pinned revision. This uses external StatsBomb Open
Data beyond the project's checked-in Champions League finals. The research source,
attribution and distribution terms above apply. The raw downloads live in an
external cache, alongside the earlier training cache if desired.

```bash
python -m pip install -r Analytics/requirements-final-xg.txt
# Reuse the pinned Git checkout from the preceding training instructions.
OPENBLAS_NUM_THREADS=1 python -m Analytics.train_open_data_xg ../statsbomb-open-data --cache ../statsbomb-final-xg-cache --output Analytics
python -m unittest discover -s Analytics -p 'test_*.py'
```

The cache route checks each downloaded file against the pinned Git blob before
saving it, and verifies the bytes again when reading. A full shallow clone can
also be used directly by omitting `--cache`. Both routes only read the pinned
Open Data revision. The final model artifact is a separate JSON file. After
review it can be loaded explicitly with `load_model(path).predict(shot)`.

Each indexed competition contributes roughly its latest 20% of fresh matches to
final testing, where available. Matches used in the old La Liga training or
holdout and the original Champions League finals cannot enter this new test set.
The 274 event files absent from the match indexes remain part of the audit and
use a fixed hash split as a separate unindexed group. No competition or date is
inferred for them. Five match-grouped development folds tune logistic regression
using the same feature set as the previous model. This split measures generalization
to fresh matches within the available source. It is temporal within indexed
competitions where possible. The pooled split is not globally chronological and
does not evaluate on completely unseen competitions.

Only in-box shots with valid, defined geometry enter model fitting and scoring.
Shootouts and invalid records are audited separately. IDs with no usable shots
remain in coverage statistics. The report compares the previous and expanded
models on exactly the same holdout shots and includes the heuristic and StatsBomb
comparisons, calibration, and competition breakdowns. The existing default model
still serves Django.

The run audited all 4,235 matches, trained on 53,748 in-box shots from 3,378
matches, and evaluated 14,659 in-box shots from 857 held-out matches. The test
set included 264 penalties and 3,526 non-penalty headers. The audit excludes
39,504 outside-area, 363 shootout, and seven invalid-geometry shots across both
partitions. Every match supplied at least one usable shot. The model selected
C = 0.1 by grouped development log loss.

| Model on the same 14,659 held-out shots | Brier ↓ | Log loss ↓ |
| --- | ---: | ---: |
| Expanded candidate | 0.11373 | 0.37646 |
| Previous La Liga candidate | 0.11402 | 0.37688 |
| Existing heuristic | 0.12304 | 0.40404 |
| StatsBomb reference | 0.10471 | 0.34861 |

Relative to the prior candidate, the expanded model's score differences were
−0.000296 Brier and −0.000424 log loss. Approximate 95% intervals from 2,000
paired whole-match bootstrap replicates were [−0.000591, −0.000002] and
[−0.001183, +0.000306], respectively. These intervals reflect the sampled
holdout matches and do not establish generalization to other competitions.
The expanded candidate scored slightly worse on both metrics for the 949
unindexed shots. The point estimates favor expansion overall, but the gain is
small and the log-loss interval includes zero.

Review the [evaluation report](experiments/open_data_xg_v1.json),
[calibration chart](experiments/open_data_xg_calibration.png), and
[coefficients](models/open_data_xg_v1.json) together. Next, confirm whether the
course allows the external dataset, get an independent review of the split and
coverage, and compare team-level totals in shadow mode before selecting an
artifact for Django integration. The current production heuristic is unchanged.

During development, an initial metadata check assumed all event files would
appear in the competition indexes. It correctly halted when 274 did not. The
revised audit retains the 274 with an explicit unindexed category, fixed split,
and separate performance measures instead of inferring their competition or
silently discarding them.
