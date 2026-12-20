import pytest

from src.accounts import AccountRepository
from src.app import create_app


@pytest.fixture
def clients(tmp_path):
    path = tmp_path / "demo.db"
    app = create_app(path)
    app.testing = True
    accounts = AccountRepository(path)
    users = {}
    for name, role in [("Pat", "patient"), ("Bob", "patient"), ("East", "laboratory"),
                       ("West", "laboratory"), ("Desk", "dispatcher"), ("Van", "courier")]:
        accounts.create(name, "unused", role, name if role == "laboratory" else None)
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(username=name, csrf_token="demo")
        users[name] = client
    return users


def submit(client, path, **fields):
    return client.post(path, data=dict(csrf_token="demo", **fields), follow_redirects=True)


def test_patient_journal(clients):
    pat = clients["Pat"]
    assert pat.get("/").location == "/profile"
    assert pat.get("/profile").status_code == 200
    assert pat.post("/profile", data={"name": "Example"}).status_code == 400
    assert b"Example" in submit(pat, "/profile", name="Example", blood="AB+").data
    assert b"Example" not in clients["Bob"].get("/profile").data
    assert clients["East"].get("/journal").status_code == 403
    assert clients["Desk"].get("/results").status_code == 403
    assert b"Dr Green" in submit(pat, "/journal", kind="visit", day="2025-01-01", doctor="Dr Green").data
    assert b"Dr Green" not in clients["Bob"].get("/journal").data
    for weight in ["72", "71.5"]:
        response = submit(pat, "/journal", kind="reading", day="2025-01-01",
                          weight=weight, pulse="72", high="120", low="80")
    assert b"-0.5 kg" in response.data
    assert b"Check the date" in submit(pat, "/journal", kind="reading", day="bad").data


def test_result_access(clients):
    pat, east, west = clients["Pat"], clients["East"], clients["West"]
    result = dict(patient="pat", test="Glucose", value="5 mmol/L")
    assert submit(pat, "/results", **result).status_code == 403
    assert b"Glucose" in submit(east, "/results", **result).data
    submit(east, "/results", patient="Pat", test="Second test", value="42")
    assert b"Glucose" in pat.get("/results").data
    assert b"Glucose" not in clients["Bob"].get("/results").data
    access = "/results/1/access"
    assert submit(clients["Bob"], access, recipient="West", action="share").status_code == 404
    assert b"Glucose" not in west.get("/results").data
    submit(pat, access, recipient="west", action="share")
    page = west.get("/results").data
    assert b"Glucose" in page and b"Second test" not in page
    submit(pat, access, recipient="West", action="revoke")
    assert b"Glucose" not in west.get("/results").data


def test_accepted_sample(clients):
    desk, van, east = clients["Desk"], clients["Van"], clients["East"]
    headers = {"X-CSRF-Token": "demo"}
    api = "/api/transport-requests"
    job = desk.post(api, json=dict(sample_code="BT-001", origin="Clinic", destination="East"), headers=headers).json
    route = api + "/" + job["id"]
    link = "/results?sample=" + job["id"]
    assert clients["Pat"].get(route).status_code == 403
    assert east.get(link).status_code == 404
    desk.post(route + "/assign", json=dict(courier_name="Van"), headers=headers)
    for status in ("picked_up", "delivered"):
        van.patch(route + "/status", json=dict(status=status), headers=headers)
    east.post(route + "/receipt", json=dict(condition="accepted"), headers=headers)
    assert clients["West"].get(link).status_code == 404
    assert b"BT-001" in east.get(link).data
    assert b"BT-001" in submit(east, link, patient="Pat", test="Test A", value="12").data
    assert b"Test A" in clients["Pat"].get("/results").data


def test_subpath_registration(tmp_path):
    app = create_app(tmp_path / "prefix.db")
    client = app.test_client()
    root = "https://example.org/bloodtransport"
    client.get("/register", base_url=root)
    with client.session_transaction(base_url=root) as session:
        token = session["csrf_token"]
    response = client.post("/register", base_url=root, data={
        "username": "demoPat", "password": "sample-pass", "confirm_password": "sample-pass",
        "role": "patient", "csrf_token": token,
    })
    assert response.location == "/bloodtransport/"
    assert client.get("/", base_url=root).location == "/bloodtransport/profile"
    assert b'href="/bloodtransport/journal"' in client.get("/profile", base_url=root).data
    assert client.get("/api/transport-requests", base_url=root).status_code == 403
