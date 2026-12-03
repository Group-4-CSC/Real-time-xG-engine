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
