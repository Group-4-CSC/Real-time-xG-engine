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

Set `MONGODB_URI` and `MONGODB_DATABASE` in `.env` to the values shared by the database owner. The defaults target a local MongoDB server at `mongodb://127.0.0.1:27017` and use the `football_xg` database.

## API

- `GET /api/health/` returns `{"status": "ok"}`. This checks that the API process is responding; it does not check MongoDB connectivity.
- `GET /api/matches/` returns the matches from MongoDB as
  `[{match_id, teams, shots: [{id, player, team, minute, x, y, outcome, xg, match_id}]}]`.
  `teams` is ordered as home team then away team. Identifiers are strings for
  frontend compatibility, missing shot xG values are returned as `null`, and
  shots that do not reference a returned match are omitted. This endpoint only
  reads `matchCollection` and `shotCollection`; `MONGODB_URI` and
  `MONGODB_DATABASE` configure its database. A database failure returns HTTP
  503 with a generic error and no provider or connection details. Live
  connectivity is not exercised by the unit tests.- `POST /api/xg/calculate/` accepts a shot in the shared format and returns an xG estimate:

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
- Django admin is available at `/admin/` after creating a superuser with `python manage.py createsuperuser`.

Both API endpoints are currently public. Authentication and role-based access are still to be agreed and implemented.

## Tests

```powershell
python manage.py test api
```

## Team contracts to confirm

- MongoDB collections and relationships for users, matches, and shots
- Shot CSV columns and coordinate convention before analytics preprocessing is wired in
- Authentication and role-assignment approach before adding user-facing endpoints
