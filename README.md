# MediLink

MediLink is a Flask and SQLite course project. Patients record visits and measurements, laboratories publish individual results, and BloodTransport handles sample delivery.

**Use fictional records only.** Roles and laboratory locations are self-selected at registration. This demo does not verify identities or connect to real laboratory systems.

## Run locally

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app src.app run --port 5001
```

Open [http://127.0.0.1:5001/](http://127.0.0.1:5001/) and choose **Create an account**. The SQLite database is created in the Flask instance directory.

## Three-minute demo

1. Register a **Patient** named `Pat`. Save a profile and open **Journal**. Add a visit and two sets of measurements to see the weight change.
2. Register two **Laboratory** users, `EastLab` at `Central Lab` and `WestLab` at `West Lab`. Use separate browser profiles or sign out between roles.
3. As `EastLab`, open **Results**, enter patient ID `Pat`, a fictional test name and a value with units. Publish a second test so the scope of sharing is visible.
4. As `Pat`, open **Results** and share just the first report with username `WestLab`. Check that only this report is visible to `WestLab`.
5. Revoke access as `Pat`. Refresh the other lab's page. The issuing laboratory retains its own record. Revocation cannot remove any copies already made.

## BloodTransport demo

1. Register three demo accounts with the **Dispatcher**, **Courier**, and **Laboratory** roles. Use `Alex` for the courier username and `Central Lab` for the laboratory location.
2. Sign in as the dispatcher, create a typed sample request to `Central Lab`, and assign `Alex`.
3. Sign in as Alex to see the assigned run, record pickup and delivery, and report any delays.
4. Sign in with the laboratory account to filter the sample queue by type or stage and record the intake outcome. Choosing **Received with issue** requires a note and opens an issue for the dispatcher.

5. For an accepted sample, select **Publish result** on its queue card. Confirm the sample code and enter the fictional patient ID manually. The issuing lab can see the sample reference with the report. The transport queue does not receive the test value.

The dispatcher dashboard includes a summary of transport activity, search and filters, optional delivery deadlines, and CSV export of the current view. Open a request's details to see status changes, report an issue, or resolve a reported issue.

The request form also records container count, scheduled pickup, pickup and delivery contacts, and handoff instructions. Dispatchers can edit, reassign, or cancel a request before pickup. Cancellation requires a reason. Couriers can add a note when recording pickup or delivery, and all three teams can review the handoff history for requests they can access.

Each signed-in account opens its own workspace. The API enforces the role and limits courier and laboratory records to their assignments and registered destinations. Existing accounts choose their role once at sign-in. Registration is self-service for the classroom demo, so role and laboratory ownership are not verified.

## Tests

```bash
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
```

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATABASE_PATH` | Override the persistent SQLite file location. |
| `SECRET_KEY` | Set a session signing key. The app creates and persists a local fallback when this variable is unset. |
| `SESSION_COOKIE_SECURE` | Set to `1` when serving the app over HTTPS. |

## Docker and course documentation

```bash
docker compose up --build --detach --wait
curl -f http://127.0.0.1:5002/health
docker compose down
```

Compose stores the SQLite database in a named volume. Install `requirements-dev.txt` before running `make check PYTHON=.venv/bin/python`.

- [Technical specification and design patterns](docs/TECH_TASK.md)
- [PW1–PW8, CI/CD, monitoring and rollback](docs/OPERATIONS.md)
