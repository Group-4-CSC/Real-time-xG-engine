# xG Insights — development and CI/CD

## Application Demonstration

**Live application:** [xG Insights](https://group-4-csc.github.io/Real-time-xG-engine/)

### 90-Second Demo

![Application Demonstration](docs/demo/demo.gif)

### Application Screenshots

#### Coach Dashboard
![Coach Dashboard](docs/demo/dashboard.jpeg)

#### AI Match Summary
![AI Match Summary](docs/demo/ai-match-summary.jpeg)

#### Shot Map and Filtering
![Shot Map](docs/demo/shot-map.jpeg)

#### CSV Upload
![CSV Upload](docs/demo/csv-upload.jpeg)

---


React/Vite demo, Django REST API, and Python shot analytics. The existing
heuristic remains the application's xG model; the logistic-regression experiment
is offline and is not deployed. The original proposal, personas, and design
history are preserved below.

## Install and run locally

Prerequisites: **Python 3.12**, **Node.js 24**, npm, and Git. From the repository
root (Bash):

```bash
python -m venv Analytics/.venv
source Analytics/.venv/bin/activate
cd football-xg-backend
python -m pip install -r requirements.txt -r ../requirements.txt -r ../Analytics/requirements-ml.txt
cd ../frontend
npm ci
npm run dev
```

Open the local Vite address printed by the command. Choose **Explore the demo
workspace**; no real account is needed. Match Summary, Shot Map, filters, and CSV
preview/import run in browser memory using sample or uploaded data. Refreshing
resets the demo. Imported xG values are displayed; the frontend does not calculate
new xG or persist records to MongoDB. The demo workspace does not require a backend account and is not backend authentication. Live match data and AI summaries use real backend login with a signed bearer token (PR #87).

For Windows PowerShell, run `py -3.12 -m venv Analytics/.venv`, then call
`.\Analytics\.venv\Scripts\python.exe` instead of activating the environment.
From the repository root, install with:

```powershell
Push-Location football-xg-backend
..\Analytics\.venv\Scripts\python.exe -m pip install -r requirements.txt -r ../requirements.txt -r ../Analytics/requirements-ml.txt
Pop-Location
Push-Location frontend
npm ci
npm run dev
Pop-Location
```

To run the API, use another terminal with the virtual environment active. The
normal Django development server requires a compatible local MongoDB instance
or your team's usable MongoDB URI for its migration check. Copy the backend's
`.env.example` to an ignored `.env` and configure it locally; never commit real
credentials. With MongoDB available:

```bash
cd football-xg-backend
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Database migration/Atlas connectivity is not established by the CI tests: the
current API tests use `SimpleTestCase` and do not require a database. For just the
currently stateless endpoints, a development-only server can run without MongoDB:

```bash
cd football-xg-backend
python -m django check --settings=config.settings
python -c 'from wsgiref.simple_server import make_server; from config.wsgi import application; make_server("127.0.0.1", 8000, application).serve_forever()'
```

Vite proxies `/api` to port 8000 locally. Check `GET /api/health/` and
`POST /api/xg/calculate/` with JSON
`{"x":85,"y":50,"body_part":"right_foot","outcome":"goal"}`. Health returns
`{"status":"ok"}`; the calculation returns numeric xG and `xg_status: "computed"`.
The AI summary supports live LLM generation when the backend is configured with a valid API key.

## Automated checks

With the Python environment active, from the repository root:

```bash
python -m unittest discover -s Analytics -p 'test_*.py' -v
python -m Analytics.data_smoke_check
cd football-xg-backend
python manage.py check
python manage.py test api --verbosity 2
cd ../frontend
npm run test
npm run lint
npm run build -- --base=/Real-time-xG-engine/
```

Earlier Sprint 2 validation: **51 analytics tests, 9 API tests, and 4 frontend helper tests
passed**, with no skipped tests. Lint/build passed. The data smoke check processed
429 shots: 247 numeric predictions, 182 outside-model shots, zero errors.
The new analytics acceptance scenarios in `Analytics/test_acceptance.py` cover
physical distance/angle, invalid coordinates, numeric xG, label/provider-xG
independence, and unsupported shots returning missing values rather than zero.
The earlier frontend tests exercised visualization helpers.
Sprint 3 also includes automated Playwright browser acceptance tests. See the [story evidence and submission checklist](docs/capstone-ci-cd.md)
for verified PR approvals, remaining gaps, and the browser smoke-check scope.

## CI/CD and deployment

One workflow, [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml), runs on
**every push** and **every pull request targeting main**. Its core jobs are Setup, Dependencies, Test, Eval, Browser, and Deploy:

1. **Setup** — select Python 3.12/Node 24 and verify manifests.
2. **Dependencies** — install/check Python dependencies and run frozen `npm ci`.
3. **Test** — install its own dependencies, scan secrets/history, run analytics
   acceptance/unit tests, dataset smoke check, Django tests, frontend helper
   tests/lint, and a Pages-compatible build. No failing command is ignored.
   Prerequisite failure also fails this required check instead of skipping it.
4. **Eval** — runs offline AI evaluation checks without live provider credentials.
5. **Browser** — runs Playwright Chromium browser acceptance checks, informational/non-required while stability is monitored (PR #83); it does not call a real AI provider.
6. **Deploy** — only a successful **push to main** deploys the exact tested
   frontend artifact to GitHub Pages. Feature pushes and all PRs skip deployment.
   The build reads public repository variables `VITE_API_BASE_URL` and `VITE_MATCHES_SOURCE` when configured (PR #84); neither variable contains credentials.

Jobs run on separate machines: dependency caches save download time, but the
Test job still installs its dependencies. Ordinary jobs have read-only contents
permissions; only Deploy receives `pages: write` and `id-token: write`. Actions
are pinned to inspected commit SHAs. The workflow never uses `pull_request_target`
and never supplies production credentials to PR code.

**Pages hosts only React; it never hosts Django, MongoDB, Python xG inference, or a Gemini service.** Following merged PR #84, the Pages build can be configured to call a separately hosted HTTPS Django API using the public build-time repository variables `VITE_API_BASE_URL` and `VITE_MATCHES_SOURCE`. When those are unset or the backend is unavailable, the sample/demo workspace continues to work. A successful Pages build does not by itself establish that a hosted backend, authentication, MongoDB, or live Gemini is reachable.
No custom hosting token is required: deployment uses GitHub's short-lived
`GITHUB_TOKEN`/OIDC credentials, scoped to the Deploy job.

Administrator: enable Actions and set **Settings → Pages → Build and deployment →
Source: GitHub Actions**. After approved merge, the main push deploys the artifact.
Read the verified public URL from the Deploy job's `github-pages` environment and
test it while signed out before submitting.
### Historical verified demo deployment (November 8, 2026)

The GitHub Actions workflow successfully completed all four stages: Setup, Dependencies, Test, and Deploy, following the merge of pull request #23 into main.

**Live website:** https://group-4-csc.github.io/Real-time-xG-engine/

The deployed React application was tested without signing into GitHub. The demo workspace successfully loaded the Coach Dashboard, displaying match statistics, goals, shots, expected goals (xG), match comparisons, and player performance.

The Shot Map was also tested successfully. Filtering by Farmingdale State reduced the displayed shots from 8 to 4, with 2 goals and 0.84 xG.

That historical November 8 deployment contained the React demo only. Later PR #84 added configurable frontend-to-API URLs at build time; the presence and health of a separately deployed Django backend still require independent verification.

For a local preview of the Pages build, run
`npm run preview -- --base=/Real-time-xG-engine/` in `frontend/` and open `/Real-time-xG-engine/` on that server.

## Branch protection, secrets, and team workflow

Work in a feature branch, open a PR linked to its story issues, request a teammate
review, and require the successful **Test** check before merging. Do not directly
push to main or bypass protection.  The `main` branch is protected by an active GitHub ruleset requiring pull requests, at least one approving review, and a successful `Test` check before merging. Direct pushes, force pushes, and branch deletion are restricted.

The CI/CD workflow successfully completed all four stages (Setup, Dependencies, Test, and Deploy) after merging PR #39 into `main`.

**Verified successful workflow:** https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/42563067576

Store hosting/backend credentials only in GitHub Actions/environment Secrets
(**Settings → Secrets and variables → Actions**), with production environments
restricted to main. Never place credentials in source, `VITE_*` variables, build
artifacts, screenshots, or PR logs. Everything embedded into a frontend build is
public. Local `.env` files remain ignored.

Run `bash scripts/scan-secrets.sh` on Linux x86_64 to install checksum-verified
Gitleaks 8.24.3 and scan reachable Git history plus tracked/unignored source.
It prints fully redacted findings and fails when a finding is detected. The
checked-in config retains default rules and permits only the raw StatsBomb
`key_pass_id` event-UUID format for the generic-key rule. See the audit in the
submission guide. If a real credential is found, revoke/rotate it immediately,
replace it with a secure secret binding, and coordinate history cleanup; deleting
a file or making a new commit does not revoke a leaked credential.

## AI assistance and personal verification

Codex assisted with this workflow, acceptance/helper tests, documentation, and
repository/evidence inspection. Earlier ML work also used Codex; the existing
analytics README records earlier Copilot/ChatGPT assistance. Actual mistakes
identified and corrected include the original experiment's output path being
able to overwrite its dataset and accepting padded match IDs that could defeat
match grouping. Regression tests for both were added before PR #31. The root
README had stale counts (29 analytics/8 API tests) and referred to an unmerged
frontend API module as if present; those statements are corrected here. Initial
Gitleaks detections of event UUIDs were investigated rather than reported as real
credential leaks or suppressed by excluding all data files. Browser validation also caught an incorrect local preview command
that omitted the build base path; the documented preview command now includes it.

The student must personally review/explain the code, reproduce tests locally,
verify course AI-disclosure rules, obtain genuine teammate approval, inspect the
remote CI run, test the public deployment and Kanban access while signed out, and
record the demonstration. Locally passing checks are not evidence of a green
GitHub Actions run or of completed database integration.

---

# CSC 325 Capstone Project Proposals

## Team Members

- Alejandro Pena Sanchez
- Michael Sookpaul
- Shayaan Bokhari
- Joseph Farah
- Rory Anderson
- Jason Portillo-Marte

## Application Type
Web Application

## APPROVED PROJECT: xG Insight: Soccer Chance Quality Analytics

**Status:** Approved by Prof. Moaath Alrajab

**Description:**
A web application that analyzes soccer shots and estimates how likely each shot was to result in a goal.

**Problem:**
Final scores do not always reflect which team created better scoring opportunities, and advanced expected-goals analytics can be difficult for casual users to access or understand.

**Target Audience:**
Soccer fans, amateur and college coaches, students studying sports analytics, and players interested in match analysis.

**Five Epics:**
1. Import and clean open soccer match and shot data.
2. Build an expected-goals model using factors such as shot distance, angle, body part, and shot type.
3. Display match shot maps and a timeline of expected-goals opportunities.
4. Create player pages comparing actual goals with expected goals.
5. Provide an interactive shot simulator that estimates scoring probability.

**Technologies/Services (confirmed course stack):**
- Python
- Django + Django REST Framework (backend/API)
- MongoDB (database)
- Figma (design/wireframing)
- GitHub (version control)
- Kanban via GitHub Projects (project management)
- Frontend framework: team's choice (web or mobile)
- AI/LLM-powered feature required by the course — not yet assigned to a specific epic; team needs to decide how it folds in (e.g., an LLM-generated natural-language match summary, or a Q&A feature answering questions about a team's stats)
- CHAT GPT/ CODEX
---

## Other Proposals Considered (Not Selected)

### 1. Smart Bill Splitting Application

**Description:**
A web application that allows groups to scan a restaurant receipt, assign purchased items to individuals, calculate each person's share, and simplify repayment between friends or group members.

**Problem:**
Splitting bills can become confusing when people order different items, share purchases, or need to figure out exactly how much each person owes. This application would reduce mistakes and make it easier for people to pay back the correct amount.

**Target Audience:**
Friends, families, coworkers, teams, and other groups sharing restaurant or group expenses.

**Five Epics:**
1. Use OCR to extract items and prices from an uploaded receipt image.
2. Allow users to assign or claim individual receipt items.
3. Automatically calculate each person's subtotal and share of the tip.
4. Create shared sessions where multiple participants can join and claim items.
5. Generate each participant's final amount and provide payment-link options.

**Technologies/Services:**
Python, Reflex, SQLite, AWS Textract or another OCR service.

### 2. Auto Repair Shop Finder & Review Platform

**Description:**
A web application that helps drivers find and compare local repair shops based on services offered, vehicle specialization, price range, and customer ratings.

**Problem:**
Drivers often struggle to determine which repair shops are trustworthy, affordable, and experienced with their specific vehicle or repair need.

**Target Audience:**
Car owners, especially students, first-time drivers, and people unfamiliar with local repair shops.

**Five Epics:**
1. Search and filter shops by service type, location, price range, and vehicle make.
2. View detailed shop profiles with services, specialties, contact information, and ratings.
3. Submit reviews with separate ratings for honesty, price, quality, and turnaround time.
4. Compare multiple repair shops side by side.
5. Create user accounts and save favorite shops.

**Technologies/Services:**
Python, Reflex, SQLite, optional mapping/geocoding API.

---

## Original Preference Ranking (as submitted)

1. Smart Bill Splitting Application
2. xG Insight: Soccer Chance Quality Analytics
3. Auto Repair Shop Finder & Review Platform

## Why xG Insight Is Now the Project Moving Forward

Although the Smart Bill Splitting Application was the team's original first choice, Prof. Alrajab approved xG Insight: Soccer Chance Quality Analytics, and that is the project the team is building for the remainder of the semester. xG Insight solves a real gap for amateur and college-level soccer programs that don't have access to professional-grade analytics, and the project scope, five epics, and course-mandated tech stack (Django/DRF, MongoDB) are already locked in and in active development.

## Prototype

**Product Goal:** Help coaches, students, and fans see how good a team's scoring chances were, not just who won the match. xG Insights shows every shot on a map, estimates the expected goals (xG) of each shot, and compares the two teams.

**Figma design (public link):** [View the design in Figma](https://www.figma.com/design/iqBBDFFMNrrJnjMWofFVD1/xG-Insights-%E2%80%93-Coach-Frontend?node-id=56-163&t=cB48CgzTJUxRwzqc-0)

**Clickable prototype (public link):** [Open the interactive prototype](https://www.figma.com/proto/iqBBDFFMNrrJnjMWofFVD1/xG-Insights-%E2%80%93-Coach-Frontend?node-id=6-87&t=GI0EI4XA9EnrBKld-1&scaling=min-zoom&content-scaling=fixed&page-id=0%3A1)

The Figma file has the personas, context diagram, UI screens, and user journey below. Exported images are in `docs/prototype/`.

### Personas

**Primary user: Coach Marcus Reyes** (fictional)
- 41, head coach of a small college men's soccer team.
- Comfortable with spreadsheets, not with code or statistics terms.
- Goal: tell quickly whether the team created better chances than the opponent, and decide what to work on in training.
- Frustration: final scores hide how a match went, and professional analytics tools are expensive and hard to read.
- Main tasks: upload a match CSV, read each team's xG, and filter the shot map by player and half.

**Secondary user: Priya Nair** (fictional)
- 20, sports analytics student and club-team fan.
- Comfortable reading charts and basic statistics.
- Goal: learn what xG means using real matches, and find matches where xG and the score disagree.
- Frustration: most xG tools show a number with no explanation of what it covers.
- Main tasks: open a stored Champions League final, hover over shots for details, and see which shots the model does not cover.

![Personas](docs/prototype/personas.png)

### Context diagram

The system is xG Insights, a web application. The outside actors and what they exchange with it:

- **Coach / analyst:** uploads a match CSV and views xG, xG difference, and the shot map.
- **Student / fan:** opens stored matches and views shots and xG.
- **Team data owner:** loads the cleaned CSV files into the system.
- **StatsBomb Open Data:** supplies match and shot data to the team data owner (downloaded once, not called live).
- **MongoDB Atlas:** the database where matches and shots are stored and read.
- **LLM service:** receives match totals and returns the AI match summary text.

![Context diagram](docs/prototype/context_diagram.png)

### UI screens

All screens were designed in Figma and built in React with the same sidebar layout.

1. **Login:** demo sign-in for the prototype.
2. **Coach Dashboard:** matches, goals, shots, xG, and a player table.
3. **Upload CSV:** drop a file, see it validated, preview the rows, then import.
4. **Match Summary:** score, each team's xG and xG difference, goals compared with xG, an xG timeline, and a player table.
5. **Shot Map:** a half pitch with every shot. Shape shows the outcome, color shows the team, and size shows the xG. Filters for match, team, player, half, and outcome.

Design choices that follow the Product Goal:
- A shot the model cannot score shows "–" or "No xG", never 0.00, so a missing value is not mistaken for a poor chance.
- Team xG totals are labeled "supported shots only" when some shots are outside the model.
- Marker shapes do not rely on color alone.

![Match Summary](docs/prototype/ui_match_summary.png)
![Shot Map](docs/prototype/ui_shot_map.png)

### UX flow: how the primary user reviews a match

Coach Marcus wants to know whether his team created better chances than the opponent.

1. Logs in.
2. Uploads the match CSV. The app checks the columns, the 0 to 100 coordinates, and the outcome values.
3. If the file is invalid, an error names the row and the problem, nothing is imported, and he fixes the file and uploads again.
4. Sees the totals on the Dashboard.
5. Opens Match Summary to compare the score with each team's xG.
6. Opens the Shot Map and filters by player or half to see where the chances came from.
7. Decides on a training focus, for example shooting from closer range.

Priya follows a shorter path: she opens a stored match, reads the Match Summary, hovers over shots on the map, and reads the note about shots outside the model.

![User journey](docs/prototype/ux_flow.png)

---

## Architecture

xG Insights is a client-server web application with a layered backend.

- **Client:** a React + Vite single-page app in `frontend/`. It shows the screens, validates uploaded CSVs, and calculates filters and totals in the browser. The AI match summary component (`AIMatchSummary.jsx`) communicates with the Django backend.
- **Server:** a Django REST Framework API in `football-xg-backend/`. It validates requests and returns JSON.
- **Analytics package:** `Analytics/` holds the shot geometry (distance, angle, penalty-box check) and the xG model. It is plain Python with no Django dependency, so it can be tested on its own and replaced later without changing the API.
- **Database:** MongoDB Atlas with two collections, `matchCollection` and `shotCollection`, linked by `match_id`. The CSVs define the intended records; this checkout does not provide an ingestion endpoint, and live Atlas contents/connectivity have not been verified.
- **Data pipeline:** `Analytics/Data/Data_Cleaning.py` turns StatsBomb JSON into clean CSV files in the shared shot format. This runs offline, not as part of the web app.

**Current flow:** the React app supports the browser-local demo/CSV workflow and an optional live-matches mode that reads from the authenticated Django `GET /api/matches/` API. The AI summary component also calls the authenticated backend. Django can calculate xG for a shot through `POST /api/xg/calculate/`; browser-local CSV import itself does not persist shots or submit an ingestion job.

**Planned flow:** the React app sends uploaded shots to the Django API, the API calls the analytics package to calculate xG, and the result is stored in MongoDB and returned to the browser as JSON.

**Shared shot format:** `id, match_id, player, team, minute, period, x, y, outcome, body_part, assist_type, xg`. Coordinates `x` and `y` run from 0 to 100 and shots attack toward `x = 100`. `xg` is empty (null) for a shot outside the model, and the API adds an `xg_status` of `computed` or `unsupported`.

**API endpoints:**
- `GET /api/health/` checks that the API is running. Built.
- `POST /api/xg/calculate/` validates a shot and returns its xG. Built.
- `POST /api/ai/match-summary/` validates match statistics and returns live AI-assisted summary text or a deterministic fallback.
- `GET /api/matches/` returns MongoDB matches and associated shots with a valid signed bearer token. Implemented through PR #78; protected by merged PR #87.
- `POST /api/auth/login/` authenticates an existing active backend user and returns a signed bearer token (merged PR #87). Backend self-registration is not available; the public demo needs no token.
- `GET /api/matches/<id>/` returns a match with its shots. Planned.
- CSV upload endpoint that validates, calculates xG, and stores shots. Planned. For now, CSV files are validated and previewed in the browser only.

**Design decisions:**
- Matches and shots are separate collections, which matches the data pipeline output and lets xG be updated per shot.
- The xG model is a first heuristic for penalty-area shots. Shots it cannot score get `null`, not 0, so missing values are never shown as poor chances.

---

## Test Plan

The project uses four categories of test. Each can be run from the command line.

**1. Unit tests.** Check single functions in the analytics package: input checks, distance, angle, penalty-box check, and the xG model. All 54 analytics tests passed during December 2 regression testing; see the current validation and acceptance evidence above.
- Run: `py -m unittest discover -s Analytics -p "test_*.py"`
- Examples: a shot at the penalty spot gives a distance of 11.0 m and an angle of about 36.8 degrees; a shot outside the box returns `None`, not 0; `x = 101` raises an error; the same shot as a goal or a save gets the same xG.

**2. Integration tests.** Check the API together with the analytics code: input validation, status codes, xG, AI fallback behavior, and prompt-injection boundaries. December 2 integrated regression passed 64 API tests, subsequent PR #75 testing passed 79 API tests, and December 4 final local regression passed 89/89 API tests including authentication; see the dated evidence below.
- Run: `cd football-xg-backend` then `python manage.py test api`
- Examples: `POST /api/xg/calculate/` with `x = 101` returns HTTP 400; a valid in-box shot returns HTTP 200 with an `xg` between 0 and 1.

**3. Build and lint checks (frontend).** Check that the frontend compiles and has no lint errors.
- Run: `cd frontend` then `npm run lint` and `npm run build`
- December 2 regression testing passed 41 frontend tests and 5 Playwright browser tests. December 4 local regression after PRs #83/#87/#88 passed 46 frontend tests and 8 Playwright browser tests.

**4. System and acceptance tests (manual).** Check the whole workflow as a user would. The team runs these before each demo, using `PROTOTYPE_TESTING_CHECKLIST.md`.
- Upload a CSV with a missing column: the error names the column and nothing is imported.
- Upload a CSV with an invalid outcome: the error names the row and nothing is imported.
- Load the converted StatsBomb data (429 shots, 14 matches): 247 shots have an xG and 182 are marked outside the model.
- Open Match Summary for a match with unsupported shots: totals are labeled "supported shots only" and no shot shows 0.00.
- Shot Map: filter by player and half, then hover over a shot to see its player, minute, outcome, and xG.
- Acceptance: a user acting as the coach persona completes upload, Match Summary, and Shot Map without help and can say which team created the better chances.

**Done means:** the unit and integration tests pass, `npm run lint` and `npm run build` pass, and the manual checks are run and recorded as pass or fail before the demo.

## Shot Type Filter and Playwright Testing

The Shot Map includes a Shot Type dropdown that lets users filter shots by body part, such as left foot, right foot, or head, when those values are available in the match data.

The Reset button clears the selected filters and restores the original shot count.

### Automated Browser Test

A Playwright test verifies that:
- The demo workspace opens successfully.
- The Shot Map and Shot Type dropdown are accessible.
- A shot type can be selected.
- The Reset button restores the default selection and original shot count.

To run the test, start the frontend development server at http://localhost:5173, then open another terminal:

```sh
cd frontend
npx playwright test tests/shot-map.spec.js
```

Local verification:
- Playwright: 1 test passed.
- Vite production build: passed.
- npm audit: 0 vulnerabilities.


## Sprint 3 — AI Match Summary

### Overview

The AI Match Summary feature helps coaches, analysts, and fans interpret
goals, shots, expected goals (xG), and xG coverage.

Missing xG values are treated as unknown, not zero.

### AI Setup

The AI integration is implemented in
`football-xg-backend/api/ai_summary.py`.

- Provider: selected with `AI_PROVIDER` (`gemini` by default, or `openai`)
- Gemini (default): `GEMINI_API_KEY`, optional `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), through Google's OpenAI-compatible endpoint
- OpenAI: set `AI_PROVIDER=openai`, `OPENAI_API_KEY`, optional `OPENAI_MODEL` (default `gpt-4o-mini`) and `OPENAI_BASE_URL` (any OpenAI-compatible HTTPS endpoint)
- Endpoint: `POST /api/ai/match-summary/`

Only the selected provider's variables are read, so a key is never sent to a different provider, and a missing key makes the endpoint return the safe stats-only fallback. An `OPENAI_API_KEY` alone no longer enables AI: also set `AI_PROVIDER=openai`.

To configure live AI generation, set the selected provider's key in the backend environment and start the Django server. Never put the API key in frontend code or commit it to GitHub.

Configure these variables in the backend's local `.env` file.
Never commit credentials or expose them in frontend code.

Gemini was successfully tested locally on December 2 and December 4, 2026.
The updated provider configuration passed all 79 backend tests.
OpenAI remains an alternative when explicitly selected with AI_PROVIDER=openai
and configured with its own server-side credentials.
Local integrated regression testing after PRs #75, #81, #83, #84, #87 and #88 passed. Genuine deployed Gemini/backend integration remains pending independent verification.

### Real vs. Demo Data (Issue #54)

| Feature | Implementation |
|---|---|
| AI match summaries | Live Gemini responses verified locally on PR #75 |
| Fallback summaries | Deterministic summaries using validated statistics |
| Sample matches | Demonstration data |
| Historical matches | Real Champions League match data |
| Expected goals | Calculated using the project's xG model for supported shots |
| MongoDB read API | Implemented through PR #78 |
| Live soccer data feed | Not implemented |

The historical acceptance dataset contains 429 shots across 14 matches,
including 247 supported xG calculations and 182 unsupported shots.

Historical CSV verification does not establish that the deployed
MongoDB database contains the same calculated values.

### Deployment Architecture

GitHub Pages hosts the React frontend only.

The Django backend handles validation, xG calculations, MongoDB access,
and communication with the AI provider.

Live AI and database functionality require a separately running,
accessible backend with valid server-side configuration.

Live match data and AI summaries require a real backend account and `Authorization: Bearer <token>` (PR #87); the public demo remains accessible without backend credentials. Following PR #84, configure the Pages frontend to use a separately hosted HTTPS backend through GitHub Actions repository variables, not with provider API keys in Vite variables.

The main-branch CI workflow at commit `f21453eb` passed Setup, Dependencies, Test, Browser, Eval and Deploy on December 4, 2026 (Eastern time): https://github.com/Group-4-CSC/Real-time-xG-engine/actions/runs/47467588203 . This confirms a successful Pages deployment job, **not** an independent manual post-#84 verification of real-backend login, `/api/matches/`, MongoDB, or Gemini. Those deployed integrations remain pending.

### AI Inputs and Outputs

The endpoint accepts a match identifier, half selection, and statistics
for exactly two teams.

Each team includes its name, goals, shots, supported-shot xG,
calculated-shot count, and missing-shot count.

The provider receives fixed team_a and team_b identifiers and validated
numeric statistics instead of user-supplied team names or match IDs.

The provider returns structured classifications for the score winner,
supported-shot xG leader, and coverage. The backend validates these
classifications before rendering the summary locally.

A successful AI response includes:

```json
{
  "summary": "AI-assisted match analysis.",
  "is_placeholder": false,
  "is_fallback": false,
  "source": "ai"
}
```

A deterministic fallback includes:

```json
{
  "summary": "Statistics-only match analysis.",
  "is_placeholder": false,
  "is_fallback": true,
  "source": "fallback"
}
```

### Prompt Versioning (Issue #64)

- `prompts/match_summary_v1.txt`: Original prompt retained for history.
- `prompts/match_summary_v2.txt`: Current structured runtime prompt.

The backend loads the versioned prompt at runtime.

Prompt changes must be reviewed and evaluated before release.
Provider output must remain consistent with validated match statistics.

### Fallback and Error Handling

- Invalid input returns HTTP 400.
- Missing credentials, provider failures, timeouts, and invalid provider
  responses trigger a deterministic fallback.
- Fallback responses return HTTP 200 and identify their source.
- API rate limits may return HTTP 429.
- The frontend distinguishes AI-assisted summaries from fallback summaries.

### AI Evaluation

Evaluation considers factual accuracy, completeness, clarity,
consistency, tone, and safety.

Independent QA on December 2, 2026 established:

- Genuine Gemini responses were verified locally on PR #75.
- Historical Juventus versus Real Madrid statistics were independently
  checked against the scored CSV.
- All 48 backend tests passed with provider credentials cleared.
- With credentials configured, 47 of 48 backend tests passed,
  revealing a credential test isolation issue.
- All 40 frontend unit tests passed.
- Mock evaluation passed all 90 outputs across 15 cases.

**Historical December 2 evaluation with the older evaluator:** 37 of 90 output checks passed. This is old, superseded evaluator evidence, **not** a genuine-AI accuracy or provider success rate. The original evaluator did not distinguish deterministic fallback
responses from genuine AI responses. These results cannot establish
the factual accuracy rate of genuine Gemini responses.

PR #79 corrected the evaluator to separate provider availability
from factual accuracy and reject fallback responses as live AI evidence.

### Corrected Live Evaluation — December 4, 2026

Tested commit: `8198ad9` (PR #75).

| Metric | Result |
|---|---|
| Total live requests | 90 |
| Genuine AI responses | 75 (83.3%) |
| Deterministic fallbacks | 15 (16.7%) |
| Genuine responses passing automated factual checks | 75/75 |
| Completed name-swap comparisons passed | 32/32 |
| Unavailable name-swap comparisons | 13 |
| Complete evaluation cases passed | 6/15 (40%) |
| Overall evaluation passed | No |
| Release ready | No |

Backend diagnostics identified 14 provider HTTP 503 errors
and one assessment validation failure.

No factual errors were detected in the genuine responses
by the restricted automated checker. Michael's independent human factuality and tone
review passed. Alejandro's independent review also passed.

### Integrated Regression Testing

December 2 testing on commit `ceda826` passed:

- 54 analytics tests.
- 64 backend API tests.
- 41 frontend tests.
- 5 Playwright browser tests.
- 90/90 mocked evaluation outputs.
- Production frontend build.
- Lint with zero errors and five warnings.

December 4 **pre-#84** deployed frontend manual testing passed seven of eight
categories. Historical data integration received a partial pass because of incorrect dashboard aggregation across matches. The dashboard fix in merged PR #81 and its follow-up behavior have **not** been independently retested on the post-#84 deployed build. PRs #83 (browser acceptance), #84 (Pages/API build config), #87 (backend authentication), and #88 (CSV selector fix) are merged; these merges are not manual production acceptance evidence.

Individual historical match statistics were correct for the
tested Juventus versus Real Madrid match.

Live Gemini functionality was verified locally, not on
the deployed frontend.
Mock evaluation results must not be presented as live provider results.

See `docs/final-qa-review.md`, `docs/final-acceptance.md`,
and `evals/README.md` for detailed evidence.

### Prompt-Injection Risk

Prompt injection occurs when untrusted input attempts to manipulate
the AI provider's instructions.

The backend excludes submitted team names and match identifiers from
the provider request and validates structured provider classifications.

A live Gemini test on December 2, 2026 used a malicious team name
instructing the model to invent 99 goals. The resulting summary
preserved the actual score of 2-1 and the correct match statistics.

The malicious name remained visible as display text, but its instruction
did not alter the tested statistical claims.

This demonstrates protection against the tested input, not universal
resistance to prompt injection.

Jason's recorded Issue #63 assessment in `evals/golden/ISSUE_63_REVIEW.md` recomputed all 15 golden fixtures and tested mocked injection: the malicious team name was excluded from provider input, attacker-directed extra prose was rejected with a deterministic fallback, and newline names/invalid xG were rejected with HTTP 400. The separate December 2 live Gemini test also retained the verified score despite a malicious display name. These are bounded tests, not proof of universal prompt-injection resistance.

### AI-Use Disclosure

AI tools were used during software development, testing, and documentation.
The application also uses an external AI provider for match analysis.

Human review identified several problems requiring correction:

- Earlier prompt documentation incorrectly described runtime prompt loading.
  The current implementation loads the versioned v2 prompt.
- Earlier fallback documentation described HTTP 503 instead of the
  implemented HTTP 200 response contract.
- The original live evaluator accepted fallback responses as AI evidence.
  PR #79 corrected the provenance checks.

These findings were identified through code inspection, automated tests,
and independent application testing.

AI-assisted work must be reviewed by team members. Generated summaries
should not replace the underlying verified match statistics.

### Known Limitations and Remaining Work

- Gemini integration through PR #75 is merged; 89 backend tests and the full local regression passed. Independent production Gemini verification remains pending.
- Provider-error diagnostics and credential isolation passed testing on PR #75.
- Intermittent Gemini provider failures remain an availability limitation.
- Corrected live evaluation completed. Michael's independent factuality and tone review passed; Alejandro's independent review also passed.
- PRs #81 (dashboard), #83 (browser acceptance), #84 (Pages/API config), #87 (real backend authentication), #88 (CSV import selector) and #85 (singular/plural evaluator compatibility) are merged. Post-#84 deployed behavior still needs independent manual verification.
- Local December 4 integrated testing: 54/54 analytics tests (plus 95 subtests), 89/89 backend, 46/46 frontend, 8/8 browser = 197/197 application tests; mock evaluator 90/90 synthetic outputs; build passed and lint found zero errors/five existing React warnings.
- Final MongoDB and deployed application verification.
- Final screenshots and demonstration recording.

Live provider availability depends on valid credentials, connectivity,
provider quota, and application rate limits.


### December 5, 2026 — Live Application Verification

Manual testing of the deployed application confirmed
authenticated access to live historical match data.

| Verification | Result |
|---|---|
| Historical matches | 14 |
| Total shots | 429 |
| Total goals | 47 |
| Shots with calculated xG | 247 |
| Unsupported shots | 182 |
| Total supported xG | 30.2497 |
| Duplicate shot IDs | 0 |
| Unauthenticated API request | HTTP 401 — PASS |
| Backend regression tests (PR #97) | 95/95 passed |
| Frontend regression tests (PR #97) | 47/47 passed |

Additional verified functionality:

- Live API match data displayed in the deployed application.
- AI-generated full-match summaries displayed correctly.
- Partial xG coverage disclosed in match summaries.
- Extra-time statistics displayed through deterministic
  summaries rather than AI generation.
- Shot Type filtering available with live match data
  following the body_part API fix in PR #97.

The application demonstration and screenshots are included
in the Application Demonstration section above.

These results supplement the December 4 evaluation.
They do not establish that all production acceptance
tests or live AI evaluation requirements have passed.
