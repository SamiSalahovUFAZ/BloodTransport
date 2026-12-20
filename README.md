# MediLink · BloodTransport

[![CI](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/ci.yml)
[![Publish container](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/cd.yml/badge.svg?branch=main)](https://github.com/SamiSalahovUFAZ/BloodTransport/actions/workflows/cd.yml)

[Live application on Render](https://medilink-ue606.onrender.com/) · [Health check](https://medilink-ue606.onrender.com/health) · [GitHub Actions](https://github.com/SamiSalahovUFAZ/BloodTransport/actions)

MediLink is a Flask and SQLite course project. Patients record visits and measurements and can share one laboratory result at a time. The BloodTransport module tracks a sample from dispatch through pickup and laboratory receipt. An approved laboratory can publish a result for the patient without exposing its value to the courier.

**UE606 team** · Sami Salahov, Tamara Hasanova, Tunar (TunarIX), Kamil (KamilNET)

Use fictional data only, including staff documents. The Render demo uses temporary SQLite storage. Records can disappear on restart or redeployment. A sleeping service can take a moment to start.

## Video and chapter index

[Recording guide and demonstration commands](docs/RECORDING.md)

Recording pending. The times below are rehearsal targets and must be checked against the final recording.

| Start | Segment | Evidence |
| --- | --- | --- |
| 00:00 | Introduction | Team, problem and pipeline |
| 00:45 | PW1–2 | Branches, pull requests, commits and routes |
| 02:05 | PW2, PW5 | Local Flask app, Docker build and run |
| 03:45 | PW3 | Passing tests, deliberate failure, repair |
| 05:05 | Design patterns | Repository and Observer |
| 06:20 | PW4, PW6, PW7 | Branch, CI, merge, GHCR, live change on Render |
| 10:40 | PW8 | Incident, Render logs, UptimeRobot, rollback and recovery |
| 13:45 | Wrap-up | Contributions and lessons learned |

## Delivery pipeline

```mermaid
flowchart TD
    A[Feature branch] --> B[Pull request]
    B --> C[CI tests and Docker smoke check]
    C -->|Pass| D[Merge into main]
    C -->|Fail| A
    D --> E[CD verifies and pushes to GHCR]
    D --> F[Render builds from main]
    F --> G[Live application]
    G --> H[UptimeRobot HTTP check]
    H -->|Outage| I[Check Render logs and roll back]
    I --> G
```

[CI](.github/workflows/ci.yml) tests Python 3.9 and 3.12, runs Node tests and starts the Docker Compose service. [CD](.github/workflows/cd.yml) repeats verification before publishing `ghcr.io/samisalahovufaz/bloodtransport` with `latest` and commit SHA tags. Render is configured to build main from GitHub independently. Check the trigger and deployed SHA in Events after each merge. The two builds can finish in either order.

## Run without Docker

Use Python 3.12, Node 22, Make and Git. Run these commands from a Mac or Linux terminal.

```bash
git clone https://github.com/SamiSalahovUFAZ/BloodTransport.git
cd BloodTransport
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
make check PYTHON=python
python -m flask --app src.app run --port 5001
```

Open [local Flask](http://127.0.0.1:5001/). For Python tests alone run `python -m pytest -q`. For browser logic run `node --test tests/js/*.test.mjs`. The database defaults to `instance/transport.sqlite3`. Set `DATABASE_PATH` to use a different file.

## Run and test with Docker

Start Docker Desktop or Docker Engine. From the repository root run

```bash
docker build -t medilink:demo .
docker run -d --name medilink-demo -p 127.0.0.1:5002:5000 medilink:demo
docker logs medilink-demo
curl -fsS http://127.0.0.1:5002/health
```

Open [the container](http://127.0.0.1:5002/). Once the demo is finished, stop and remove this demo container with `docker rm -f medilink-demo`. Use `docker compose up --build -d --wait` and `docker compose down` instead for storage in a named volume.

Run the test suites in disposable containers with a read-only source mount. They use temporary databases.

```bash
docker run --rm -v "$PWD:/work:ro" -w /work -e DATABASE_PATH=/tmp/test.sqlite3 python:3.12-slim sh -c 'pip install -q -r requirements-dev.txt && python -m pytest -q -p no:cacheprovider'
docker run --rm -v "$PWD:/work:ro" -w /work node:22-slim sh -c 'node --test tests/js/*.test.mjs'
```

## Try the application

1. Register as a patient. Save a fictional profile and two journal readings. Check the weight difference.
2. For staff testing locally, use `python -m flask --app src.app create-admin` once in the same environment. Create a dispatcher application, approve it as the administrator, then use the dispatcher account to approve courier and laboratory applications. Use mock documents only.
3. Assign a sample, record pickup and delivery, then accept the sample as the receiving laboratory. Publish a test result with the patient's username.
4. Share the result with a second approved lab, then revoke access. Refresh the second lab's results. [Access tests](tests/test_care.py) also cover other patients and incorrect destinations.

## Design patterns

| Pattern | Code | Why it fits |
| --- | --- | --- |
| Repository | [TransportRequestRepository](src/repository.py), [AccountRepository](src/accounts.py) | Routes ask the repository to load or update records. The SQL and transaction handling stay together. |
| Observer | [TransportEvent and SUBSCRIBERS](src/transport_events.py) | One handoff event updates history and can open an incident. Both subscribers use the same transaction, so a failure rolls back both writes. |
| Application factory | [create_app](src/app.py) | Tests can create independent Flask instances with separate SQLite files. |

## Contributions

The links identify work by GitHub account. Review assignments are tracked separately from commit authorship.

| Account | Work recorded in Git | Examples |
| --- | --- | --- |
| SamiSalahovUFAZ | Integration, patient journal, result sharing and deployment | [PR 14](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/14), [PR 31](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/31) |
| TamaraHasanovaUFAZ | Dispatcher workload, batch assignment and sample registry | [PR 11](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/11), [PR 15](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/15) |
| TunarIX | Courier pickup reconciliation, manifests and QR labels | [PR 12](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/12), [PR 16](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/16) |
| KamilNET | Laboratory follow-up, partial receipt and sample outcomes | [PR 13](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/13), [PR 17](https://github.com/SamiSalahovUFAZ/BloodTransport/pull/17) |
