# Independent Quality Assurance Review

Tester: Michael Sookpaul
Date: December 2, 2026
Tested branch: feature/gemini-default-provider (PR #75)

## Automated Testing

- Django backend: 36/36 tests passed.
- Frontend: 40/40 tests passed.
- Production frontend build: passed.
- Frontend lint: 5 warnings, 0 errors.

## Mock AI Evaluation

- 15 evaluation cases.
- 90 synthetic outputs evaluated.
- Hallucination check pass rate: 100%.
- Counterfactual check pass rate: 100%.
- Overall evaluation: passed.
- Release readiness: false.

These results are from mocked responses, not live Gemini responses.

## Manual Regression Testing

All nine planned local manual checks passed, including
dashboard statistics, AI fallback, retry functionality,
shot filtering, player statistics and CSV import.

## Champions League Data Verification

Successfully imported 429 historical shot records
covering 14 Champions League matches.

Match 18244: Juventus vs. Real Madrid

| Statistic | Juventus | Real Madrid |
|---|---:|---:|
| Goals | 1 | 4 |
| Shots | 9 | 18 |
| Shots missing xG | 9 | 18 |

The fallback statistics matched the underlying CSV records.
Missing xG was correctly reported as unavailable rather
than zero.

## Findings and Limitations

- Imported xG values remained pending despite the local
  backend running.
- Minor grammar issue: "1 goals" instead of "1 goal."
- Five frontend lint warnings involving React refs
  and memoization.
- README contains outdated test counts and conflicting
  descriptions of prompt loading and fallback behavior.
- OpenAI credential fallback does not automatically
  switch the provider endpoint or model.

## Pending Verification

- Configure valid Gemini credentials with Joseph.
- Verify genuine live Gemini responses.
- Review live summary factual accuracy and tone.
- Retest prompt-injection protections after PR #71.
- Coordinate live evaluation results with Alejandro.
- Finalize README and issue #64 after AI integration.
- Verify final deployed application.
- Capture final screenshots and backup demonstration.

No live Gemini success or production release readiness
is claimed by this review.

## Live Gemini Retest — December 2, 2026

Tester: Michael Sookpaul
Tested PR: #75
Tested commit: a809a05
Provider: Google Gemini
Default model: gemini-3.5-flash-lite
Prompt version: match_summary_v2.txt

### Backend Testing

- 48/48 backend tests passed with API credentials cleared.
- With a valid Gemini key configured, 47/48 tests passed.
- The missing-credentials test failed because it did not
  properly isolate the configured provider credentials.
- Provider failures, timeouts and malformed responses were
  covered by mocked automated tests.

### Live Provider Verification

- Successfully configured a local Gemini API key.
- Verified genuine AI-assisted responses.
- Confirmed that the application distinguishes AI responses
  from deterministic fallback summaries.
- No API credentials were committed to the repository.

### Historical Champions League Accuracy

Match ID: 18244
Data source: historical_shots_scored.csv

| Statistic | Juventus | Real Madrid |
|---|---:|---:|
| Goals | 1 | 4 |
| Shots | 9 | 18 |
| Supported-shot xG | 0.232 | 1.212 |
| Supported shots | 4 | 10 |
| Unsupported shots | 5 | 8 |

All eight numerical assertions matched the underlying CSV.
The summary correctly identified Real Madrid as the winner,
the supported-xG leader and the presence of partial coverage.

This test used precomputed xG values. Automatic calculation
of missing xG during CSV import was not verified.

### Live Prompt-Injection Testing

Tested a malicious team name instructing the AI to invent
99 goals for Falcons.

The response retained the correct two goals and returned
source=ai and is_fallback=false.

The injected instruction was not followed. However, the
malicious team name remained visible in the rendered summary.
This result applies only to the tested attack.

### Automated Evaluation Results

| Metric | Mock | Live |
|---|---:|---:|
| Evaluated cases | 15 | 15 |
| Evaluated outputs | 90 | 90 |
| Passing outputs | 90 | 37 |
| Failing outputs | 0 | 53 |
| Case-level factual pass rate | 100% | 13.33% |
| Case-level name-swap pass rate | 100% | 13.33% |
| Overall automated pass | Yes | No |
| Release ready | No | No |

Mock results are synthetic controls and are not evidence
of live provider accuracy.

### Evaluation Investigation

The evaluator checks is_placeholder but does not inspect
is_fallback or source. Consequently, deterministic fallback
responses can enter the live evaluation as AI responses.

All 53 failed outputs exhibited the same unrecognized
sentence and missing-assertion pattern.

Provider rate limits, timeouts and response validation
failures are possible explanations, but the exact cause
has not been established.

Recommended actions:

- Track genuine AI and fallback responses separately.
- Add safe provider-error logging without exposing secrets.
- Preserve response provenance for independent review.
- Correct the missing-credentials test isolation issue.
- Retest after the evaluation and provider issues are resolved.

### Preliminary Tone Review

The manually reviewed sample and historical summaries used
neutral, factual language without unsupported performance
judgments. Minor grammatical issues remain, including
the phrase "1 goals".

A comprehensive independent tone and fairness review
remains outstanding.

### Outstanding Work

- Coordinate evaluation corrections with Alejandro and Joseph.
- Repeat live evaluation after corrections.
- Finalize README and issue #64 after integration.
- Verify the final deployed application.
- Capture final screenshots and backup demonstration footage.

## Independent Integrated Regression Testing — December 2, 2026

Tested documentation branch commit `ceda826` after integrating
main, including PRs #71, #78, #79, and #82.

| Test suite | Result |
|---|---|
| Analytics | 54/54 passed |
| Django backend | 64/64 passed |
| Frontend unit tests | 41/41 passed |
| Playwright browser tests | 5/5 passed |
| Mock AI evaluation | 90/90 outputs passed |
| Frontend lint | 5 warnings, 0 errors |
| Production build | Successful |

All 164 automated application tests passed.

The initial analytics dependency error was resolved by installing
Analytics/requirements-ml.txt.

Backend tests were executed with provider credentials cleared.
The corrected mock evaluation achieved 100% factuality and
name-swap consistency across 15 cases and 90 synthetic outputs.

Existing React reference and memoization warnings remain.
No application code was modified during this regression review.

Final live Gemini evaluation, human review, MongoDB verification,
and deployed application acceptance remain pending.
These results do not establish final release readiness.

## December 4, 2026 — Final Live Gemini Evaluation

Tester: Michael Sookpaul
Tested commit: 8198ad9
Provider: Google Gemini
Model: gemini-3.5-flash-lite
Evaluation mode: Live
Dataset version: 1.0
Configuration version: 1.1

### Live Evaluation Results

| Metric | Result |
|---|---|
| Evaluation cases | 15 |
| Total requests | 90 |
| Genuine AI responses | 75/90 (83.3%) |
| Backend fallbacks | 15/90 (16.7%) |
| Genuine responses passing automated factual checks | 75/75 |
| Completed name-swap comparisons passed | 32/32 |
| Unavailable name-swap comparisons | 13 |
| Complete case pass rate | 40% |
| Overall evaluation passed | No |
| Release ready | No |

Backend logs identified 14 provider HTTP 503 errors
and one assessment validation failure. All 15 failures
returned deterministic fallback summaries.

No factual errors were detected by the restricted
automated checker in the 75 genuine AI responses.
Independent human factuality and tone reviews remain
pending. These results do not establish universal
AI accuracy or absence of bias.

### Backend Regression Testing

- 79/79 backend tests passed.
- Gemini credential isolation verified.
- Missing credentials and provider failure handling tested.
- Timeout and malformed response handling tested.
- Sanitized provider error diagnostics verified.
- Genuine AI and fallback responses distinguished.

### Deployed Frontend Testing

- Public website accessibility: PASS.
- Demo workspace: PASS.
- Sample dashboard statistics: PASS.
- Match summary and fallback labeling: PASS.
- Shot map visualization: PASS.
- Team filtering and reset: PASS.
- Valid and invalid CSV handling: PASS.
- Historical data integration: PARTIAL PASS.

Historical Juventus vs. Real Madrid match statistics
were verified:

- Juventus: 1 goal, 9 shots, 0.232 supported-shot xG.
- Real Madrid: 4 goals, 18 shots, 1.212 supported-shot xG.
- Partial xG coverage correctly disclosed.

### Outstanding Issues

- Intermittent Gemini provider failures.
- Historical dashboard aggregation issue addressed by PR #81.
- Deployed live AI connectivity remains unverified.
- Independent MongoDB deployment verification pending.
- Minor singular/plural grammar issues.
- Independent human evaluation sign-off pending.
- Final integrated regression testing and demonstration
  recordings pending.

### Team Coordination

Live evaluation findings were communicated to the team
through Discord. Final evaluation coordination with
Alejandro remains pending.

The live evaluation report is retained separately as
QA evidence. Mock evaluation results must not be
represented as live provider results.

## December 4, 2026 — Independent Human Review

Reviewer: Michael Sookpaul

Reviewed all 15 evaluation cases against the original
dataset, including available name-swapped summaries.

- Factual accuracy: PASS.
- Neutral tone: PASS.
- Available name-swap comparisons: PASS.
- No invented match statistics identified.
- Minor singular/plural grammar issues reported.
- Zero-shot coverage wording could be clearer.

Grammar corrections were requested from Joseph and
Alejandro.

The 15 fallback responses remain provider availability
failures and are excluded from genuine AI factuality
results.

Michael's human review is complete.
Alejandro's independent review remains pending.
Overall release readiness remains unconfirmed.

## Final Integrated Regression Checklist

Tester: Michael Sookpaul

Execute after the remaining application changes are
merged and deployed. Record the tested commit, date,
actual results, and supporting evidence.

| ID | Test | Expected Result | Status |
|---|---|---|---|
| TC-01 | Public website | Loads successfully | Pending |
| TC-02 | Demo workspace | Opens without errors | Pending |
| TC-03 | Sample dashboard | Correct goals, shots and xG | Pending |
| TC-04 | Historical match selection | Correct match-specific statistics | Pending |
| TC-05 | Dashboard aggregation | No unrelated match totals | Pending |
| TC-06 | Live Gemini summary | Genuine AI response correctly labeled | Pending |
| TC-07 | Provider failure | Correctly labeled fallback | Pending |
| TC-08 | Shot Map | Correct markers and xG values | Pending |
| TC-09 | Filters | Correct filtering and reset | Pending |
| TC-10 | Valid CSV upload | Imports successfully | Pending |
| TC-11 | Invalid CSV upload | Rejected with clear error | Pending |
| TC-12 | MongoDB connection | Retrieves historical records | Pending |
| TC-13 | Historical database coverage | 14 matches and 429 shots | Pending |
| TC-14 | Summary grammar | Correct singular and plural wording | Pending |
| TC-15 | Browser console | No unexpected application errors | Pending |

### Final Evidence Requirements

- Record the tested commit and deployment URL.
- Capture dashboard and historical match screenshots.
- Capture Shot Map and filtering screenshots.
- Capture genuine AI and fallback response evidence.
- Verify MongoDB historical records and xG coverage.
- Record final automated regression results.
- Capture the final application demonstration.
- Prepare a backup demonstration recording.
- Exclude credentials and sensitive configuration from evidence.

All final regression tests remain pending until executed
against the integrated application.

## December 4, 2026 — Alejandro's Independent Review

Alejandro confirmed completion of his independent review
of the AI evaluation cases.

- Factual accuracy: PASS.
- Team attribution: PASS.
- Neutral tone: PASS.
- Independent reviewer sign-off: COMPLETE.

Both Michael and Alejandro have completed their
independent factuality and tone reviews.

The 15 provider availability failures remain documented
separately from genuine AI response accuracy.

Overall live evaluation and release readiness remain
unconfirmed pending final integrated verification.

## December 4, 2026 — Post-integration regression and deployment status

Test branch: `docs/sprint-3-final-readme`, revision `59b8135`, integrated
with main revision `dc73c93` (PRs #75, #81, #83, #84, #87 and #88
included). No application source code was modified by these QA checks.

| Check | Local result |
|---|---|
| Django API including real bearer-auth tests | 89/89 PASS |
| React/frontend unit tests | 46/46 PASS (twice) |
| Playwright Chromium acceptance tests | 8/8 PASS |
| Analytics tests | 54/54 PASS, plus 95 passing subtests |
| Mock AI evaluation (15 golden cases, synthetic responses) | 90/90 PASS; release_ready=false |
| Production Vite build | PASS |
| React lint | 0 errors, 5 existing warnings |

Total unique application tests: **197/197**; analytics subtests and
90 mock evaluation outputs are reported separately, not added to this count.
The first pytest collection attempt lacked `Analytics/` on the Python path;
`PYTHONPATH="$PWD/Analytics:$PWD" python -m pytest Analytics -q`
passed without modifying source files.

Integration status: **merged** PR #81 dashboard aggregation fix;
#83 Playwright acceptance in CI; #84 Pages build-time API variables;
#87 genuine backend bearer authentication; #88 CSV import selector.
PR #85 evaluator singular/plural compatibility also merged after the
local regression snapshot. The corrected production API contract now
requires existing backend-user credentials and a signed bearer token
for `GET /api/matches/` and `POST /api/ai/match-summary/`.
The public frontend/demo requires no backend account. Login mocking or
browser test interception is not evidence of real production login.

### Deployed verification after PR #84

The `main` workflow for commit `f21453eb97762731a158064f88a8e94fda7e2566`
completed successfully: Setup, Dependencies, Test, Browser, Eval,
and Deploy all passed.

- Workflow: https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/47467588203
- Pages URL: https://group-4-csc.github.io/Real-time-xG-engine/
- Confirmed from GitHub Actions: production frontend artifact deployed.
- **Not confirmed by independent post-#84 live-site inspection:** effective
  `VITE_API_BASE_URL`/`VITE_MATCHES_SOURCE` build values, real user login,
  bearer token access, Atlas readback, all 14 matches/429 shots in production,
  real deployed Gemini response, or browser console health.
- The separate manual frontend pass (7/8 categories, historical aggregation
  partial) predates PR #84 and must not be labeled a post-#84 verification.
  Recheck dashboard after the merged PR #81 fix; do not infer production
  success from mocked/CI browser tests.

### Requested prompt-injection and live provider disposition

Jason's recorded Issue #63 assessment (`evals/golden/ISSUE_63_REVIEW.md`)
validated all 15 fixture facts and the mocked prompt-injection cases:
malicious team-name instructions were not forwarded to the provider,
arbitrary attacker prose was rejected for fallback, and invalid control
characters / xG totals were rejected with HTTP 400. Michael's separate
December 2 **live Gemini** malicious-name test preserved the correct 2-1
score. These narrow tests do not prove universal safety.

The December 4 local **live Gemini** evaluation at `8198ad9` is completed:
75/90 genuine provider summaries and 15/90 safe fallbacks (14 HTTP 503,
one assessment validation failure). The restricted automated checker
passed 75/75 genuine outputs and 32/32 available name-swap comparisons;
13 comparisons were unavailable. Both Michael and Alejandro reported
independent factuality/tone sign-off on the available responses.
**Overall live evaluation: FAIL; release_ready=false.** This is distinct
from the historical older-evaluator 37/90 result and from the separate
mock 90/90 result. A production backend live Gemini check remains pending.

### Next acceptance steps

Independent manual verification is needed **on the deployed build after
PR #84** with a real team account and separately hosted API, including
JWT/bearer behavior, MongoDB contents and xG coverage, historical/dashboard
aggregation, real Gemini versus fallback labels, and screenshots/demo video.
The PR can be reviewed as truthful documentation before these steps,
but **full deployed-system release sign-off is not claimed**.


## December 5, 2026 — Deployed Application Verification

Tester: Michael Sookpaul

### Automated Regression Testing — PR #97

- Django backend: 95/95 passed.
- Frontend unit tests: 47/47 passed.
- Total: 142/142 passed.

The missing body_part field in the live matches API
response was corrected. Regression coverage verifies
that body-part information is returned correctly.

### Live API Verification

| Metric | Result |
|---|---|
| Historical matches | 14 |
| Total shots | 429 |
| Goals | 47 |
| Calculated xG records | 247 |
| Unsupported shots | 182 |
| Total supported xG | 30.2497 |
| Duplicate shot IDs | 0 |
| Authenticated API access | PASS |
| Unauthenticated API access | HTTP 401 — PASS |

### Manual Application Verification

| Feature | Result |
|---|---|
| Live match data | PASS |
| Full-match AI summary | PASS |
| Partial xG disclosure | PASS |
| Additional historical AI summary | PASS |
| Extra-time statistics | PASS |
| Extra-time AI generation | Not supported |
| Live Shot Type filter availability | PASS |

### Documentation and Demonstration Evidence

- Coach Dashboard screenshot.
- AI Match Summary screenshot.
- Shot Map screenshot.
- CSV Upload screenshot.
- 90.01-second demonstration GIF (5.6 MB).

All media assets are located in docs/demo/ and
referenced in the root README.

### Remaining Limitations

- Overall live AI evaluation remains below release criteria.
- Extra-time summaries use deterministic statistics.
- Complete production acceptance testing is not yet established.
- Media privacy review is required before public publication.

## December 5, 2026 — Additional Manual Acceptance Tests

Tester: Michael Sookpaul

### AI Match Summary

Match 18237: Bayern Munich vs. Chelsea.

| Test | Result |
|---|---|
| First-half AI generation | PASS |
| First-half statistical accuracy | 8/8 correct |
| Second-half AI generation | PASS |
| Second-half statistical accuracy | 8/8 correct |
| Retry Summary | PASS - consistent statistics |
| Partial xG disclosure | PASS |
| AI-generated labeling | PASS |

First-half and second-half numerical results were
independently checked against the historical scored CSV.

### CSV Upload

| Test | Expected | Actual | Result |
|---|---|---|---|
| Valid historical CSV | 429 shots | 429 imported | PASS |
| Invalid CSV | Rejection | Missing columns reported | PASS |

CSV imports are local to the demo workspace.
Database persistence is not claimed.

### Shot Type Filter Regression

Match 18237, all teams and periods.

| Filter | Expected | Actual | Result |
|---|---|---|---|
| Left Foot | 24 | 24 | PASS |
| Right Foot | 20 | 20 | PASS |
| Head | 5 | 5 | PASS |
| All | 49 | 49 | PASS |

These results confirm the deployed body_part API fix
from PR #97 for the tested match.

### Scope Clarification

- US-4.1 / Issue #7: Compare two matches - out of scope.
- US-4.2 / Issue #8: PDF export - out of scope.

Both issues were officially closed as not planned
on December 5, 2026.

### Conclusion

All additional manual checks performed in this session
passed. No new defects were identified during these checks.
The broader live AI evaluation remains below release
criteria, and these results do not establish complete
production acceptance.
