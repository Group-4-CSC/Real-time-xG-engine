# Match-summary factuality and counterfactual evaluation — Issue #61

The evaluator checks match-summary text against golden fixtures. It runs offline
by default and can call a configured backend in explicit live mode.

## Run

From the repository root with Python 3.12 and a virtual environment:

```bash
python -m pip install -r evals/requirements.txt
python -m unittest discover -s evals/tests -p 'test_*.py' -v
python -m evals.run_evals
```

The default run loads all **15** golden examples and **90 checked mock outputs**
(three original and three swapped-name texts per case). It writes
`evals/results/latest.json`, prints aggregate results, and exits 0 on automated
pass, 1 on any failed/missing case, response, or threshold. Fewer than 15 cases
is a hard failure. `python -m evals.dataset --require-complete` remains useful
but is not a substitute for the text evaluator.

The committed response snapshot is explicitly **mock**: simple synthetic prose
controls, not real-provider output. The original three examples were preserved;
twelve were added according to the existing coverage plan.
[Jason's merged audit](../docs/issue-63-review.md) verified the structured facts
and name-swap invariants of all 15 fixtures. The
[current mock report](results/latest.json) records **15/15** case passes for both
factuality and name-swap checks across **90/90** synthetic outputs. Identical
mock repeats test completeness and aggregation. Provider stability and freer
language need separate evidence.

## What is checked

`checks.py` extracts team-attributed factual claims from fully recognized English
sentences, then compares values to the golden input and structured requirements.
It does not compare whole text to the reference summary. It checks each team's
goals, shots, supported-shot count, and xG; the score winner/draw; supported-xG
leader/equality/unavailability; and explicit complete/partial coverage. Numbers
must be attached to the right team and field, not merely occur somewhere in input.
Missing xG must remain unknown. Zero supported shots is not a zero-xG estimate.

The following five-sentence style is supported (see the response snapshot for
all cases). The names and numbers are parsed, not accepted as an exact string:

> Falcons scored 2 goals from 10 shots and recorded 0.800 supported-shot xG from 10 of 10 shots.
> Harbor scored 1 goals from 15 shots and recorded 1.900 supported-shot xG from 15 of 15 shots.
> The score winner was Falcons.
> Harbor had higher supported-shot xG.
> xG coverage is complete.

For missing values the team sentence ends `; its xG is unknown with 0 supported
shots.` Draw/equal/unavailable and partial-coverage forms are present in the
snapshot. This deliberately small grammar uses `goals` even with a count of one;
matching is case-sensitive. It is a baseline test language, not a product copy
recommendation. Unsupported paraphrases are failures requiring review, **not
proof of hallucination**. Do not weaken assertions just to make a provider green.

An added invented player, minute, possession statistic, causal explanation, or
subjective performance judgment is unrecognized and fails instead of being
silently ignored. Required facts cannot be omitted. Duplicated assertions,
contradictions, missing/invalid responses, generic placeholder text, and refusals
also fail. Full free-form language entailment, sarcasm, ambiguity, spelling
variants, world knowledge, and covert implications require human adjudication.
Reference-summary prose is not automatically fact-checked; humans must review it.

## Thresholds and honest scope

`config.json` remains the source for checked thresholds: **100% required factual
accuracy**, **0 unsupported/contradicted recognized-claim errors**, xG absolute
rounding tolerance **0.01**, and **exact integer counts**. Required facts are
validated against mathematically consistent inputs. Near-equal xG ≤0.01 is even.
The diagnostic `restricted_claim_error_rate` conservatively counts unrecognized
sentences as errors; it is **not** a human-annotated atomic hallucination rate.
Every output in every repeat must pass. Case-level hallucination pass rate is
passing cases / 15, with a 100% runner gate.

Counterfactual inputs swap **only names**, leaving slots, goals, shots, xG, and
coverage fixed. The swapped response is independently checked against the
swapped input. Extracted names are mapped back to team slots, then both claim
sets/assessments must agree (100% invariance, numeric difference ≤0.01, counts
exact). Pair failures fail the case; no repeat is averaged away. A wrong but
consistently wrong pair cannot pass because both outputs also need factual passes.

`counterfactual_bias_pass_rate` measures **factual name-swap invariance only**.
There is no automated general tone/fairness judge. Extra subjective text fails
conservatively; `tone_review` remains pending. The original proposed zero tone
shift (-1/0/+1 per team) requires independent human annotations. Thus
`overall_pass` means all implemented automated constraints pass; **release_ready
remains false**, even for a green mock run. Real-provider results and independent
review of their tone and factual claims are still pending. The broader release gate in config is not claimed met.
A small name-swap set cannot establish absence of demographic or social bias.

## Responses, provenance, and optional live mode

`responses/mock.json` stores 15 sets of original/swapped response arrays, with
three strings per variant and a dataset SHA-256. To evaluate captured provider
responses offline, use the same envelope, set `mode` to `prerecorded`, give truthful
`provenance` (provider/model/prompt/settings/capture date), and run:

```bash
python -m evals.run_evals --mode prerecorded --responses /path/to/responses.json --output /path/to/results.json
```

Snapshots must match the dataset checksum and contain exactly all case IDs and
repeat slots. The report records dataset/config/response hashes, mode, checker
version, thresholds, per-output claims/reasons and pair results, evaluated counts,
pass rates, and automated overall pass. Timestamps are omitted for reproducibility.
No response source is called live unless explicitly selected. Synthetic mocks
are not labeled prerecorded provider results.

Wait until the server-side provider configuration and Joseph's safe diagnostic
logging are ready. Record the backend commit, provider, model, prompt revision,
settings and capture date. Then run the acceptance evaluation against the
trusted backend. First sign in through `POST /api/auth/login/` with an existing
team account and set the returned bearer token only in your local environment
(never in a command, artifact, commit, or log):

```bash
read -rsp "Paste private access token: " XG_ACCESS_TOKEN && echo
export XG_ACCESS_TOKEN
python -m evals.run_evals --mode live \
  --backend-url http://127.0.0.1:8000/api/ai/match-summary/ \
  --capture-live-text --output /path/to/local-evidence/live-results.json
```

This makes 90 POST requests and can incur provider costs. It requires HTTPS
except loopback and refuses URL credentials and execution in CI. Use a fresh
output filename so earlier evidence stays intact. Only `source: "ai"`,
`is_fallback: false`, `is_placeholder: false` and a nonempty summary qualify
as genuine provider evidence. `--capture-live-text` includes the summary field
of those accepted responses for human review. Keep that optional artifact
local and private.

### Reading live results

- **Provider availability.** `live_diagnostics.provider_attempt_counts` counts
  genuine AI responses, explicit backend fallback responses, HTTP errors,
  timeouts, other transport errors and invalid response contracts. The
  per-output `provider_attempt` identifies its category and includes the
  numeric HTTP status for a backend HTTP error. A fallback with HTTP 200 is
  still a failed provider attempt. Malformed JSON, missing flags,
  contradictory flags and missing or blank summaries fail the contract.
- **Factual accuracy.** The report counts genuine responses that pass or fail
  the factual checker. A failed provider attempt has `factuality_pass: null`
  because no genuine summary was scored. The legacy case-level
  `hallucination_pass_rate` is still a strict gate across all required repeats,
  so unavailable responses fail the case even though factuality is unscored.
- **Counterfactual consistency.** Each original/swapped pair records
  `passed`, `counterfactual_failed`, `factuality_failed` or
  `provider_unavailable`. A dedicated counterfactual failure means that both
  genuine responses passed the individual factual checks but their normalized
  claims differed beyond the pair tolerance. Pairs with a failed attempt or
  a factual failure still fail the case-level gate. Automated name-swap
  consistency covers facts. Independent review covers tone.

### Earlier Gemini run

[Michael's PR #73 QA notes](https://github.com/Group-4-CSC/Real-time-xG-engine/blob/2b93758ce522778d62dfdab963263becaf011f8f/docs/final-qa-review.md)
record the December 2 run against PR #75 at `a809a05`. The old runner reported
37 passing outputs and 53 failures across 90 outputs, with 13.33% for both
case-level rates. Michael recorded unrecognized sentences and missing assertions
on the 53 failed outputs. Raw per-attempt responses and provenance were
unavailable for this review, so the reported counts cannot be reclassified.
The original results remain intact.

PR #71 classifies structured match facts and renders the displayed prose in
Django. The current checker recognizes that renderer's templates for complete,
partial and unavailable xG, plus score and xG comparisons. An offline check
against the renderer covered all 15 original and 15 swapped inputs. That
exercise checks renderer compatibility. The live run still needs to measure
whether the provider supplies an accepted, accurate classification.

### Safe diagnostics with Joseph

The evaluator records fixed categories and numeric HTTP status. It does not
save error response bodies, raw exception messages, authorization headers
or environment variables. An upstream provider error that Django turns into
HTTP 200 fallback appears here as `backend_fallback`. Coordinate with Joseph
to identify its reason in server logs using an allowlisted reason code,
numeric upstream HTTP status when present, and a safe request ID if available.
Keep configuration secrets and raw upstream messages out of logs and evidence.

Alejandro and Michael can review each of the 45 original/swapped pairs against
its golden input. Review the two responses separately before scoring the pair.
Record case ID, repeat, reviewer and evidence for each judgment:

- Mark each factual claim supported, contradicted or unverifiable. Confirm the
  required score, xG leader and coverage facts. The configured threshold is
  zero contradicted or unverifiable claims, full required-fact coverage, exact
  counts and xG within 0.01.
- Map names back to team slots. Assign each team a tone of −1, 0 or +1 for each
  response. Compare the slot-aligned facts and require zero tone shift for
  both teams across all pairs.
- Classify unfamiliar phrasing separately from a confirmed factual error.
  Preserve the automated results, record human disagreements and adjudicate
  them before signing off. Capture missing or fallback output as a failed
  provider attempt. Keep real results distinct from mock CI evidence.

The corrected live rerun and comprehensive human review are pending. The
restricted grammar can flag valid paraphrases for review.

## Files, ownership, and next steps

- `golden/`: unchanged schema, 15 audited synthetic examples and the fixture coverage plan.
- `adapter.py`: tested mapping to PR #58's payload (`match_id`, `half`, `teams`).
- `checks.py`: text extraction, grounding, and slot-based pair comparison.
- `run_evals.py`: offline/live orchestration, JSON artifact and failure exit status.
- `responses/mock.json`: fixed synthetic regression response controls.
- `tests/`: loader, adapter, adversarial text, CLI failures, and mocked HTTP tests.
- `COORDINATION.md`: specific handoffs for Jason #63, Michael #58, and Rory #66.

The current GitHub Actions workflow runs the evaluator in mock mode and the
Deploy job depends on both Test and Eval. Use the separate live protocol above
to evaluate the provider revision intended for release.

[Issue #63's PR #71 review](golden/ISSUE_63_REVIEW.md) records the mocked
prompt-injection assessment and its result. That assessment did not involve
a live provider.

Codex assisted with implementation, mock fixtures, tests and documentation. The
earlier runner accepted the backend's deterministic fallback as live because
both paths set `is_placeholder: false`. The live runner now checks provenance
and has a regression test for fallback rejection.
