# xG Insights final acceptance and release handoff

## Analytics and Issue #4

The release candidate uses the existing production heuristic. The 14 checked-in
Champions League finals contain 429 shots. The scored CSV has 247 calculated
values, 182 unsupported shots and zero pending shots. All 47 goals reconcile
with the 28 official team scorelines. The raw StatsBomb probability is preserved
for each shot in a separate field. See the [scored shot file](../Analytics/experiments/historical_shots_scored.csv)
and [per-match and per-player report](../Analytics/experiments/historical_match_acceptance.json).

Issue #4 is closed. Its [GitHub evidence](https://github.com/Group-4-CSC/Real-time-xG-engine/issues/4)
includes the historical browser acceptance results and the
[successful main run](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/44868880753).
The browser test covers all 14 historical matches. It
imports the scored file into the frontend demo and verifies team xG, signed xGD,
final goals, coverage and every displayed player's goals, shots and xG. The demo
uses its selected team as the first operand for xGD and labels that team. The
analytics report also provides official home and away xGD directions.

From the repository root, install the project's Python requirements and run:

```bash
python -m unittest discover -s Analytics -p 'test_*.py'
python -m Analytics.data_smoke_check
python -m unittest discover -s evals/tests -p 'test_*.py'
python -m evals.run_evals
```

In `frontend/`, run `npm ci`, start `npm run dev` on port 5173, then run
`npx playwright test` in a second terminal. Install Playwright's Chromium with
`npx playwright install chromium` if needed.

Local verification passed 54 Analytics tests, 29 Django API tests, 40 frontend
unit tests and 5 Chromium tests. Frontend build and lint exited successfully.
Lint reported five existing React warnings in `App.jsx` and `MatchSummary.jsx`.
The dataset smoke check processed all 429 shots with zero errors.

## Jason and Joseph: MongoDB and matches endpoint

Use `xg_database.shotCollection` for the backfill and
`xg_database.matchCollection` to verify match metadata. The CSV is a manifest
for the existing records.

1. In an authorized Atlas staging session, dry-run all 429 lookups by
   `match_id` and the shot `id`. Use the storage type on the existing document.
   For a standard BSON UUID, use PyMongo's standard UUID representation
   or a subtype 4 `Binary` value derived from the CSV UUID. Compare the exact
   14-match roster and match/player/outcome/geometry fields before proceeding.
   Stop on duplicate, missing or extra IDs, conflicting inputs, or an unexpected
   existing calculated value.
2. Take a rollback snapshot of the two target fields keyed by MongoDB `_id`,
   including whether each field was originally present. Update the matched
   documents with `$set` of `xg` and `xg_status` only, using no upserts.
   Store a numeric `xg` with `calculated` and a BSON null with `unsupported`.
   Preserve `statsbomb_xg` and all other fields. Use a write-authorized
   staging identity kept in Jason's approved secret store.
3. Read back all 429 matching IDs. Verify 247 calculated, 182 unsupported,
   zero pending, unchanged StatsBomb values and no inserted documents.
   Compare all 14 matches and team/player totals with the JSON report.
   Record counts and anomalies without logging credentials.
4. In [PR #78](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/78),
   project and serialize `xg_status` and `statsbomb_xg` along with `xg`.
   Test a numeric prediction, an explicitly unsupported null, an unscored
   pending null, and a BSON UUID shot ID. The current projection omits
   both fields. An unsupported null then appears as pending in React.
   The existing frontend uses `xg_status` when supplied. It can still
   leave the reference out of the display.
5. Run the MongoDB-backed API and frontend together in staging. Verify the
   expected counts, both teams' xG/xGD, player totals and the unsupported-shot
   labels against the CSV browser run. Verify the staging backup before
   authorizing any production backfill.

GitHub does not attest to Atlas contents. The backfill, Atlas readback and
staging integration still require Jason's database access.

## Michael and Alejandro: AI acceptance

[Jason's merged audit](issue-63-review.md) verified all 15 fixtures. The
[synthetic result](../evals/results/latest.json) passed 15/15 cases and 90/90
outputs, including all original/swapped variants. A Django test-client request
returned a deterministic fallback with the placeholder flag set to false.
The live runner rejected that exact response as provider evidence.
See the [live protocol and human rubric](../evals/README.md) for provider setup,
90-output capture and independent review of the 45 counterfactual pairs.

Agree on the backend commit, provider, model and prompt revision before
collecting live results. Record both reviewers and the run date, retain the
factual labels and tone decisions, and record any missing outputs or disagreements.
Live provider results and human review are pending. Keep the provider key
server-side in the trusted backend session.

## Epic #34 evidence

[GitHub](https://github.com/Group-4-CSC/Real-time-xG-engine/issues/34) lists all
four linked story issues closed. The separate feature PRs below show teammate
approval, a successful PR pipeline and a merge into main. The epic describes
CSV validation and preview. The existing browser import parses and groups the
shots by match ID. Persistent uploads and the historical Atlas backfill are
separate release checks.

| Story | Implementation and approval | Successful PR run |
| --- | --- | --- |
| [#1 CSV validation and preview](https://github.com/Group-4-CSC/Real-time-xG-engine/issues/1) | [#43](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/43) and [#51](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/51), approved by anderc1-debug | [#43 workflow](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/42745649196) |
| [#4 Dashboard and team xG/xGD](https://github.com/Group-4-CSC/Real-time-xG-engine/issues/4) | [#44](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/44), approved by anderc1-debug, and [#38](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/38) for match xGD | [#44 workflow](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/42704451398) |
| [#11 Interactive shot map](https://github.com/Group-4-CSC/Real-time-xG-engine/issues/11) | [#45](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/45), approved by alejops2005, and [#47](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/47), approved by Sbokhs22 | [#47 workflow](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/43551948232) |
| [#37 Goals and xG match summary](https://github.com/Group-4-CSC/Real-time-xG-engine/issues/37) | [#38](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/38), approved by alejops2005 | [#38 workflow](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/42560959323) |

The GitHub API rejected the closure attempt. A maintainer can open #34,
paste this evidence in a comment and choose **Close as completed** for the
documented frontend scope.

## Related PR review

| PR | Review and coordination |
| --- | --- |
| [#71](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/71) | Uses neutral team slots for the provider request, validates structured answers and renders the text locally. Review with Michael and run the live evaluation against the chosen provider with this change. [Green run](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/44867216262). |
| [#73](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/73) | Reconcile the provider details with #75 if it lands. Keep live verification explicitly pending and replace the historical test counts or date them. [Green run](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/46171309922). |
| [#74](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/74) | Small presentation change. Fallback keeps its label and retry control and removes a redundant footer. Independent of the provider decision. [Green run](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/46190340967). |
| [#75](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/75) | Verify the key and endpoint pairing. With only an existing `OPENAI_API_KEY`, the current code sends that credential to the Gemini default URL. Pair each provider with its own key and test missing/mismatched credentials before release. Verify the selected provider supports #71's structured response mode. [Green run](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/46192021884). |
| [#76](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/76) and [#77](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/77) | Both experimental model PRs were closed without merging. |
| [#78](https://github.com/Group-4-CSC/Real-time-xG-engine/pull/78) | A teammate approval and a [green run](https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/46546219310) are visible. Apply the projection and UUID follow-ups above and re-review after the fixes pass. |

## Release sign-off

- [x] Historical scoring, source/reference preservation and 14-match local acceptance.
- [x] Mock AI results, audited fixture set and provenance regression coverage.
- [x] Post the new evidence on Issue #4 and close PRs #77 and #76 without merging.
- [ ] Close Epic #34 for the documented frontend scope.
- [ ] Verify API changes with Jason and Joseph, stage the backfill and reconcile
  readback and dashboard data before authorizing the production change.
- [ ] Review the provider PRs together, run live evaluation with Michael and sign
  off the factual and counterfactual human review.
- [ ] Put this acceptance branch through a teammate review and successful GitHub
  Actions run. Verify the public demo and separately hosted Django service.
  A local build does not verify the deployed site. The GitHub Pages request from
  this workspace was blocked, so the deployed frontend needs a fresh browser check.
