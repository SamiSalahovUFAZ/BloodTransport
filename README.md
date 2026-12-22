# MediLink · BloodTransport

[![CI](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/ci.yml)
[![Publish container](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/cd.yml/badge.svg?branch=main)](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/cd.yml)

**[Watch the UE606 presentation on YouTube](https://youtu.be/iea5cF5t0JU)** · [Open the live demo](https://medilink-ue606.onrender.com/login) · [Run locally](#run-locally) · [Meet the team](#contributions)

MediLink connects the people who move a sample with the patient waiting for the result. Its BloodTransport module records who took responsibility at each handoff, how many containers changed hands, and what went wrong. Patients can keep a journal of visits and measurements, view results, and share an individual result with another laboratory.

**Why separate delivery from receipt?** A courier can confirm that a shipment arrived. Only the receiving laboratory can say what it accepted. MediLink records those decisions separately, so a delivery can be complete while a discrepancy still needs attention.

> [!NOTE]
> This is a UE606 course project. Use fictional patient data and mock staff documents only. The Render demo may take a moment to wake up. Its temporary SQLite database can reset on restart or redeployment.

## Video Presentation – Timestamps

| Start | Segment | Presenter |
| --- | --- | --- |
| [00:00](https://youtu.be/iea5cF5t0JU?t=0) | Introduction | Sami |
| [01:13](https://youtu.be/iea5cF5t0JU?t=73) | Repository Tour (PW#1–PW#2) | Tamara |
| [02:33](https://youtu.be/iea5cF5t0JU?t=153) | Application and Docker (PW#2, PW#5) | Tamara |
| [04:09](https://youtu.be/iea5cF5t0JU?t=249) | Unit Tests (PW#3) | Tunar |
| [05:24](https://youtu.be/iea5cF5t0JU?t=324) | Design Patterns | Tunar |
| [06:38](https://youtu.be/iea5cF5t0JU?t=398) | Commit to Production (PW#4, PW#6, PW#7) | Sami |
| [11:19](https://youtu.be/iea5cF5t0JU?t=679) | Failure and Recovery (PW#8) | Kamil |

## Follow a shipment

A dispatcher creates a request and assigns a courier. The courier records pickup and delivery. The destination laboratory reviews the shipment and records its receipt.

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> assigned : Dispatcher assigns courier
    assigned --> picked_up : Courier records count
    picked_up --> delivered : Courier confirms delivery
    delivered --> received : Laboratory records outcome
    pending --> cancelled
    assigned --> cancelled
```

The [transition rules](src/workflow.py) allow reassignment and cancellation before pickup. Once a shipment is in transit, the team records discrepancies in its history.

### Five expected, three collected, two accepted

In the [partial receipt test](tests/test_laboratory.py), a dispatcher expects **five** containers. The courier collects **three** and reports two missing. At delivery, the lab finds one damaged seal and accepts **two**.

The history says **“Accepted 2 of 3 containers.”** The original plan still accounts for five. Comparing the receipt with the pickup count lets the dispatcher distinguish the two missing containers from the one the lab rejected. The lab must supply a note, which becomes an incident for follow-up.

Run just this scenario after [setting up Python](#python-and-flask).

```bash
python -m pytest -q tests/test_laboratory.py::test_partial_receipt_uses_actual_pickup_count
```

## Run locally

From a terminal on macOS or Linux, clone the repository once. In GitHub Codespaces, start in the existing repository directory and skip this step.

```bash
git clone https://github.com/SamiSalahovUFAZ/BloodTransport.git
cd BloodTransport
```

Choose either setup. Each uses its own database.

### Docker Compose

With Docker and Compose v2 running, build the image and wait for the health check.

```bash
docker compose up --build --detach --wait
curl -fsS http://127.0.0.1:5002/health
```

Open [MediLink on port 5002](http://127.0.0.1:5002/login). The health endpoint should return `{"status":"ok"}`. The [Dockerfile](Dockerfile) runs Gunicorn as a non-root user. [Compose](compose.yaml) maps port 5002 to container port 5000 and stores SQLite in the `transport-data` volume.

Use `docker compose logs app` to inspect startup errors. Stop the service with `docker compose down`. The volume retains your demo data.

### Python and Flask

Use Python 3.12 for local development. The full test suite also needs Node.js 22 and Make.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m flask --app src.app run --port 5001
```

Open [MediLink on port 5001](http://127.0.0.1:5001/login). Flask stores data in `instance/transport.sqlite3` unless you set `DATABASE_PATH`. In Codespaces, open the **Ports** tab and select the forwarded URL for your chosen port.

## Try the application

**Patient walkthrough.** Register a patient account, open the journal, and enter two fictional weight readings of 72 kg and 71.5 kg. The journal should show a change of **−0.5 kg**. No staff approval is needed for this walkthrough.

**Team walkthrough.** Create the first administrator once in your local database. In a second terminal at the repository root, run the command for your setup and follow the prompts.

| Setup | Command |
| --- | --- |
| Docker Compose | `docker compose exec app python -m flask --app src.app create-admin` |
| Python | `.venv/bin/python -m flask --app src.app create-admin` |

1. **Administrator** · Approve a dispatcher application. The dispatcher can then approve a courier and two laboratories. Use separate accounts for each role.
2. **Dispatcher** · Create a request for sample `BT-001`. Choose the first laboratory as the destination and assign the courier.
3. **Courier** · Record pickup, then confirm delivery. The courier can track the shipment without seeing the patient's result.
4. **Receiving laboratory** · Accept the sample and publish a fictional result using the patient's username.
5. **Patient** · Share that result with the second laboratory. Check its visibility from the second lab account, revoke access as the patient, then refresh the lab's results page.

The [access tests](tests/test_care.py) cover both sides of this workflow. A different patient cannot share the result, and the second lab loses access after revocation.

## Architecture and design patterns

Flask serves HTML pages and a JSON transport API. The browser uses JavaScript for queues, assignment, and intake. The server checks roles and status changes before writing to SQLite.

| Design choice | Where to look | Why it matters |
| --- | --- | --- |
| Repository | [Transport requests](src/repository.py) · [Accounts](src/accounts.py) | Routes work with requests and accounts while the repositories handle SQL and transactions. |
| Observer | [Transport events](src/transport_events.py) | A handoff notifies history and incident handlers in the same transaction. If a handler fails, the handoff rolls back too. |
| Application factory | [`create_app`](src/app.py) | Tests create isolated Flask instances with their own SQLite files. |
| Revision checks | [Batch assignment tests](tests/test_dispatcher.py) | If a request changes while a dispatcher is selecting a batch, the server skips the stale request and assigns the others. |

## Run the tests

From the repository root with the Python environment active, run the same checks used by the [Makefile](Makefile).

```bash
make check PYTHON=python
```

This runs Ruff, JavaScript syntax checks, Node tests, and pytest. To narrow down a failure, run an individual suite.

| Scope | Command |
| --- | --- |
| Python suite | `python -m pytest -q` |
| Allowed and blocked transitions | `python -m pytest -v tests/test_transitions.py` |
| Patient access and sharing | `python -m pytest -q tests/test_care.py` |
| Browser logic | `node --test tests/js/*.test.mjs` |

<details>
<summary>Run Python and JavaScript tests with Docker only</summary>

Run the test suites in disposable containers with a read-only source mount. They use temporary databases.

```bash
docker run --rm -v "$PWD:/work:ro" -w /work -e DATABASE_PATH=/tmp/test.sqlite3 python:3.12-slim sh -c 'pip install -q -r requirements-dev.txt && python -m pytest -q -p no:cacheprovider'
docker run --rm -v "$PWD:/work:ro" -w /work node:22-slim sh -c 'node --test tests/js/*.test.mjs'
```

</details>

## Delivery pipeline

```mermaid
flowchart TD
    A[Feature branch] --> B[Pull request]
    B --> C{CI checks}
    C -->|Fail| A
    C -->|Pass| D[Merge into main]
    D --> E[Verify and publish image to GHCR]
    D --> F[Render build from GitHub]
    F --> G[Live demo]
    G --> H[UptimeRobot monitors /login]
    H -->|Outage| I[Inspect logs and roll back]
    I --> G
```

- **Before merge** · [CI](.github/workflows/ci.yml) runs the checks on Python 3.9 and 3.12 with Node.js 22. A separate Docker smoke test starts Compose, checks the exact JSON response from `/health`, and looks for the registration heading on `/register`.
- **Image publication** · On a push to `main`, the [publish workflow](.github/workflows/cd.yml) reruns CI and publishes `ghcr.io/samisalahovufaz/bloodtransport` with both `latest` and the full commit SHA. The SHA identifies the image built for a specific revision.
- **Deployment** · [Render configuration](render.yaml) specifies a separate Docker build from GitHub after checks pass. Verify the actual deployment trigger and commit SHA in Render Events. A successful [GitHub Actions run](https://github.com/SamiSalahovUFAZ/BloodTransport/actions) confirms the workflow outcome, while Render Events identifies the version serving users.

### What the recovery demo shows

During the [controlled outage](https://youtu.be/iea5cF5t0JU?t=679), the [sign-in page](https://medilink-ue606.onrender.com/login) returned HTTP 503 while the [health endpoint](https://medilink-ue606.onrender.com/health) continued to respond. A process can be running even when users cannot sign in. That is why the external monitor checks the sign-in page.

The recovery procedure is to locate the failed request in Render logs, then roll back to the previous working deployment. The [follow-up change](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/36) removed the simulated failure from `main`. After a rollback, verify the sign-in page, monitor status, deployed commit, and automatic deployment setting before the next release.

## Contributions

| Team member | Project contributions | Example pull requests |
| --- | --- | --- |
| [Sami Salahov](https://github.com/SamiSalahovUFAZ) (`SamiSalahovUFAZ`) | Integration, patient journal, result sharing and deployment | [PR 14](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/14), [PR 31](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/31) |
| [Tamara Hasanova](https://github.com/TamaraHasanovaUFAZ) (`TamaraHasanovaUFAZ`) | Dispatcher workload, batch assignment and sample registry | [PR 11](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/11), [PR 15](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/15) |
| [Tunar](https://github.com/TunarIX) (`TunarIX`) | Courier pickup reconciliation, manifests and QR labels | [PR 12](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/12), [PR 16](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/16) |
| [Kamil](https://github.com/KamilNET) (`KamilNET`) | Laboratory follow-up, partial receipt and sample outcomes | [PR 13](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/13), [PR 17](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/17) |

[Commit history](https://github.com/SamiSalahovUFAZ/BloodTransport/commits/main/) · [Pull requests](https://github.com/SamiSalahovUFAZ/BloodTransport/pulls?q=is%3Apr) · [Recording guide and demo commands](docs/RECORDING.md)
