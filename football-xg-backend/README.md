# Football xG Backend

Django REST Framework starter for the football expected-goals capstone. MongoDB is configured through Django MongoDB Backend. The project intentionally does not define user, match, shot, or CSV schemas yet; those contracts should be agreed on by the team before implementation.

## Requirements

- Python 3.12 or newer
- MongoDB running locally, or a MongoDB connection URI from the team

## Local setup (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver
```

Configure MongoDB in `.env` with either a full `MONGODB_URI`, or `MONGO_HOST`, `MONGO_USERNAME` and `MONGO_PASSWORD` (credentials are URL-encoded for you), plus `MONGODB_DATABASE` (default `xg_database`). Django settings and the PyMongo reader both resolve the connection through `config/mongo.py`, so there is one source of truth. With nothing set, both use a local MongoDB at `mongodb://127.0.0.1:27017`. Ask the database owner for the shared Atlas host and credentials; never commit them. Your public IP must also be on the Atlas project's IP Access List.

## Production deployment (HTTPS)

Run the app with a production WSGI server behind a platform that terminates HTTPS (for example `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`). With `DJANGO_DEBUG=False` Django **refuses to start** unless these are set correctly:

| Variable | Production value |
| --- | --- |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_SECRET_KEY` | unique random value, 32+ characters (never the development default) |
| `DJANGO_ALLOWED_HOSTS` | exact public host name(s), no `*` |
| `CORS_ALLOWED_ORIGINS` | the deployed frontend origin(s), `https://` only |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | the same `https://` origin(s) if cookies/forms are used |
| `MONGODB_URI` or `MONGO_HOST`/`MONGO_USERNAME`/`MONGO_PASSWORD`, `MONGODB_DATABASE` | the shared Atlas cluster; allow the host's outbound IP on the Atlas IP Access List |
| `AI_PROVIDER` and the matching `GEMINI_API_KEY` / `OPENAI_API_KEY` | set as platform secrets, never in the repo |
| `API_NUM_PROXIES` | `1` behind one reverse proxy, so each client gets its own rate-limit bucket |

In production Django redirects HTTP to HTTPS (except `/api/health/` for platform health checks), trusts `X-Forwarded-Proto` from the proxy (`DJANGO_BEHIND_PROXY`, default on), sets secure session/CSRF cookies and HSTS (`DJANGO_HSTS_SECONDS`, default 3600; raise it once HTTPS is confirmed). Run `python manage.py check --deploy` against the production environment before release.

**Rate limits** (HTTP 429 with `Retry-After`; per client IP, counted in Django's cache, so use a shared cache if you run several workers): `API_RATE_LIMIT` (default `120/min`) applies to every endpoint; the AI endpoint additionally has `AI_RATE_LIMIT_BURST` (`6/min`) and `AI_RATE_LIMIT_DAILY` (`200/day`) because each call can spend provider quota. The frontend treats a failed AI call as the safe stats-only fallback.

## API

### Authentication

Live match data and AI summaries require a signed bearer token.

`POST /api/auth/register/` accepts:

```json
{
  "email": "coach@example.com",
  "password": "a strong unique password"
}
```

It returns HTTP 201 with `token`, `expires_in`, and non-sensitive user details:

```json
{
  "token": "<signed bearer token>",
  "expires_in": 28800,
  "user": {
    "email": "coach@example.com",
    "display_name": "coach@example.com"
  }
}
```

Emails are trimmed and lowercased, and duplicate emails are rejected with HTTP
400. Passwords pass Django's configured password validators before Django's user
manager securely hashes them with `set_password`; plaintext passwords are never
returned or stored. New accounts are active, authenticated frontend users and
receive no staff, superuser, group, or admin permissions.

`POST /api/auth/login/` accepts the same `email` and `password` body,
authenticates only an existing active Django user, and returns the same response
shape. Unknown emails and wrong passwords both return HTTP 401 with the same
`Invalid email or password.` message. Registration and login share
`AUTH_LOGIN_RATE_LIMIT` (default `10/min`), and tokens expire after
`AUTH_TOKEN_TTL_SECONDS` (default 28800 seconds / 8 hours).

For controlled operational accounts, the management command remains available.
It prompts for the password twice and creates a non-staff user:

```powershell
python manage.py create_team_user coach@example.com
```

Public page/demo access remains available, while `/api/matches/` and
`/api/ai/match-summary/` require `Authorization: Bearer <token>`.
`/api/health/`, registration, and login remain public.

- `GET /api/health/` returns `{"status": "ok"}`. This checks that the API process is responding; it does not check MongoDB connectivity.
- `GET /api/matches/` returns the matches from MongoDB as
  `[{match_id, match_date, teams, shots: [{id, player, team, period, minute, x, y, outcome, xg, xg_status, statsbomb_xg, match_id}]}]`.
  `teams` is ordered home team then away team. Identifiers are strings for frontend compatibility, and shots that do not
  reference a returned match are omitted.

  | `xg_status` | `xg` | Meaning |
  | --- | --- | --- |
  | `calculated` | number in 0-1 (`0` is a real value) | Project heuristic xG, stored in MongoDB or computed with `Analytics.xg_model.compute_xg` for unscored shots |
  | `unsupported` | `null` | The model evaluated the shot and has no estimate (for example outside the penalty area) |
  | `pending` | `null` | The shot has no usable `x`, `y` or `body_part`, so it could not be scored |

  `statsbomb_xg` is the original StatsBomb reference value. It is returned separately and never replaces `xg`. The endpoint
  only reads `matchCollection` and `shotCollection`, reuses one pooled `MongoClient` per process, and waits at most 5 seconds
  for the database. A database failure returns HTTP 503 with a generic error and no connection details. Live connectivity is
  not exercised by the unit tests.
- `POST /api/xg/calculate/` accepts a shot in the shared format and returns an xG estimate:

	```json
	{
		"x": 85,
		"y": 50,
		"body_part": "right_foot",
		"outcome": "goal",
		"statsbomb_xg": 0.12
	}
	```

	The backend calls `Analytics.xg_model.compute_xg(shot)` directly. The current analytics model is an untrained, uncalibrated heuristic; its estimates should not be interpreted as validated probabilities. The `shot` passed to the model contains `x`, `y`, `body_part`, and `outcome`; `statsbomb_xg` is accepted as a reference value but excluded from the model input. The response contains an xG value between 0 and 1 and `xg_status: "computed"`. Unsupported shots return `{"xg": null, "xg_status": "unsupported"}`; the frontend should use the `unsupported` status rather than inventing a separate `outside_model` status, and the backend does not convert them to zero. Coordinates must be between 0 and 100; `body_part` must be `left_foot`, `right_foot`, `head`, or `other`; and `outcome` must be `goal`, `saved`, `blocked`, `off_target`, or `post`. Invalid requests return HTTP 400. Running `pip install -r requirements.txt` from `football-xg-backend` installs the repository's Analytics package in editable mode.
- `POST /api/ai/match-summary/` accepts two validated teams and returns AI-assisted match prose. User-controlled names and match identifiers are excluded from the provider prompt; the provider receives fixed `team_a`/`team_b` slots and numeric statistics only. The provider must return exact structured score, xG, and coverage classifications. The backend checks them against independently computed results and renders prose locally. Invalid provider data falls back to a deterministic statistics-only summary.
- Django admin is available at `/admin/` after creating a superuser with `python manage.py createsuperuser`.

Only registration, login, health, and the demo/public calculation endpoints are
anonymous. Live matches and AI summaries require authentication.

## Tests

```powershell
python manage.py test api
```

Prompt-injection coverage is mocked and verifies that suspicious display names do
not enter provider input and that attacker-directed provider prose is rejected.
It does not establish that a real provider is resistant to other indirect
prompt-injection techniques.

## Team contracts to confirm

- MongoDB collections and relationships for users, matches, and shots
- Shot CSV columns and coordinate convention before analytics preprocessing is wired in
- Authentication and role-assignment approach before adding user-facing endpoints