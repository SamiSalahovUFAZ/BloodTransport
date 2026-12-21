import re

from src.accounts import AccountRepository
from src.app import create_app
from src.auth import PASSWORD_HASH_METHOD
from werkzeug.security import generate_password_hash


def test_sample_manifest_and_intake(tmp_path):
    database = tmp_path / "samples.sqlite3"
    app = create_app(database)
    accounts = AccountRepository(database)
    token = "test-token"
    headers = {"X-CSRF-Token": token}

    def sign_in(name, role, facility=None):
        accounts.create(name, "unused", role, facility)
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(username=name, csrf_token=token)
        return client

    dispatcher = sign_in("Sam", "dispatcher")
    courier = sign_in("Alex", "courier")
    lab = sign_in("Maya", "laboratory", "Lab")
    other_lab = sign_in("Lee", "laboratory", "Other Lab")
    base = "/api/transport-requests"
    job = dispatcher.post(base, json={
        "sample_code": "DEMO-MANIFEST", "origin": "Clinic", "destination": "Lab", "container_count": 2,
    }, headers=headers).json
    url = f"{base}/{job['id']}"
    manifest = f"/samples/shipments/{job['id']}"
    registration = {"csrf_token": token, "codes": "A-01\nA-02", "revision": job["revision"]}

    assert dispatcher.post(manifest, data=registration).status_code == 303
    assert dispatcher.post(manifest, data=registration).status_code == 409
    current = dispatcher.get(url).json
    duplicate = {**registration, "codes": "a-01\nA-03", "revision": current["revision"]}
    assert dispatcher.post(manifest, data=duplicate).status_code == 409
    assert dispatcher.get(url).json["revision"] == current["revision"]
    assert other_lab.get(manifest).status_code == 404
    assert courier.get(manifest).status_code == 404
    assert lab.post(manifest, data=registration).status_code == 403

    page = dispatcher.get(manifest).get_data(as_text=True)
    assert "A-03" not in page
    first, second = re.findall(r'id="sample-([^"]+)"', page)
    assert dispatcher.get(f"{manifest}/labels/{first}/qr.svg").mimetype == "image/svg+xml"
    assert dispatcher.get(f"{manifest}/labels/not-a-sample/qr.svg").status_code == 404
    assert dispatcher.post(url + "/assign", json={"courier_name": "Alex"}, headers=headers).status_code == 200
    assert b"A-02" in courier.get(manifest).data
    assert courier.patch(url + "/status", json={"status": "picked_up", "picked_up_count": 2}, headers=headers).status_code == 200
    assert courier.patch(url + "/status", json={"status": "delivered"}, headers=headers).status_code == 200
    delivered = dispatcher.get(url).json
    assert dispatcher.post(manifest, data={**registration, "revision": delivered["revision"]}).status_code == 409
    assert b"Confirm sample intake" in lab.get(manifest).data

    receipt = {
        "condition": "issue", "note": "One sample needs review.", "revision": delivered["revision"],
        "received_count": 2,
    }
    assert lab.post(url + "/receipt", json=receipt, headers=headers).status_code == 400
    results = [
        {"id": first, "status": "accepted"},
        {"id": second, "status": "check", "note": "Label unreadable."},
    ]
    assert lab.post(url + "/receipt", json={**receipt, "sample_receipts": [results[0], results[0]]}, headers=headers).status_code == 400
    assert b"Confirm sample intake" in lab.get(manifest).data
    response = lab.post(url + "/receipt", json={**receipt, "sample_receipts": results}, headers=headers)
    assert response.status_code == 200
    assert response.json["status"] == "received"
    assert lab.post(url + "/receipt", json={**receipt, "sample_receipts": results}, headers=headers).status_code == 409
    completed = dispatcher.get(manifest).data
    assert b"Label unreadable." in completed and b"Checked by Maya" in completed
    assert dispatcher.get(url + "/history").json["incidents"][0]["description"] == receipt["note"]


    password = "sample-demo-123"
    accounts.create("LabScan", generate_password_hash(password, method=PASSWORD_HASH_METHOD), "laboratory", "Lab")
    scan = f"/samples/scan/{job['id']}/{first}"
    assert other_lab.get(scan).status_code == 404
    assert lab.get(scan).location == f"{manifest}#sample-{first}"
    visitor = app.test_client()
    assert visitor.get(scan).location == "/login"
    visitor.get("/login")
    with visitor.session_transaction() as session:
        csrf = session["csrf_token"]
    logged_in = visitor.post("/login", data={"username": "LabScan", "password": password, "csrf_token": csrf})
    assert logged_in.location == scan
    assert visitor.get(logged_in.location).location == f"{manifest}#sample-{first}"
