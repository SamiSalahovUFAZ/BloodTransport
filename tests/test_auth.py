import hashlib
import sqlite3
from io import BytesIO
from contextlib import closing

from src.accounts import AccountRepository
from src.app import create_app


def get_token(client, page):
    assert client.get(page).status_code == 200
    with client.session_transaction() as session:
        return session["csrf_token"]


def test_account_registration_login_and_logout_without_scrypt(tmp_path, monkeypatch):
    monkeypatch.delattr(hashlib, "scrypt", raising=False)
    database = tmp_path / "transport.sqlite3"
    client = create_app(database).test_client()
    assert client.get("/courier").location == "/login"
    assert client.get("/api/transport-requests").status_code == 401

    password = "test-password-42"
    registration = {
        "username": "Team.Member",
        "role": "dispatcher",
        "password": password,
        "confirm_password": password,
    }
    assert client.post("/register", data=registration).status_code == 400
    registration["csrf_token"] = get_token(client, "/register")
    assert client.post("/register", data=registration).location == "/application-status"
    assert client.get("/").location == "/application-status"
    assert client.post("/api/transport-requests", json={}).status_code == 403

    with closing(sqlite3.connect(database)) as connection:
        (password_hash,) = connection.execute("SELECT password_hash FROM accounts").fetchone()
    assert password_hash.startswith("pbkdf2:sha256:") and password not in password_hash

    assert client.post("/logout").status_code == 400
    client.get("/application-status")
    with client.session_transaction() as session:
        csrf_token = session["csrf_token"]
    assert client.post("/logout", data={"csrf_token": csrf_token}).location == "/login"
    assert client.get("/laboratory").location == "/login"

    restarted = create_app(database).test_client()
    token = get_token(restarted, "/login")
    credentials = {"username": "team.member", "password": password, "csrf_token": token}
    assert restarted.post("/login", data={**credentials, "password": "wrong"}).status_code == 401
    assert restarted.post("/login", data=credentials).location == "/application-status"
    assert b"Team.Member" in restarted.get("/application-status").data

    another_client = create_app(database).test_client()
    registration["username"] = "team.member"
    registration["csrf_token"] = get_token(another_client, "/register")
    assert another_client.post("/register", data=registration).status_code == 400


def test_existing_account_must_apply_for_a_role(tmp_path):
    database = tmp_path / "legacy.sqlite3"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE accounts (username TEXT COLLATE NOCASE PRIMARY KEY, password_hash TEXT)")
        connection.execute("INSERT INTO accounts VALUES ('Legacy', 'unused')")
    client = create_app(database).test_client()
    with client.session_transaction() as session:
        session["username"] = "Legacy"
    assert client.get("/").location == "/choose-role"
    assert client.get("/api/transport-requests").status_code == 403
    token = get_token(client, "/choose-role")
    assert client.post("/choose-role", data={"role": "laboratory", "csrf_token": token}).status_code == 400
    assert client.post("/choose-role", data={
        "role": "laboratory", "facility": "Central Lab", "csrf_token": token,
        **sample_documents(),
    }).location == "/application-status"
    assert client.get("/").location == "/application-status"
    assert client.post("/choose-role", data={"role": "dispatcher", "csrf_token": token}).location == "/"


def sample_documents():
    return {kind: (BytesIO(b"%PDF-1.4\nExam fixture"), f"{kind}.pdf") for kind in ("authorization", "license")}


def test_registration_review_gate_and_private_documents(tmp_path):
    database = tmp_path / "review.sqlite3"
    app = create_app(database)
    accounts = AccountRepository(database)
    password = "test-password-42"
    runner = app.test_cli_runner()
    assert runner.invoke(args=["create-admin", "--username", "SamiAdmin", "--password", password]).exit_code == 0
    assert runner.invoke(args=["create-admin", "--username", "OtherAdmin", "--password", password]).exit_code != 0

    admin = app.test_client()
    admin.post("/login", data={"username": "SamiAdmin", "password": password, "csrf_token": get_token(admin, "/login")})
    assert admin.get("/").location == "/applications"
    assert admin.get("/api/transport-requests").status_code == 403
    admin_token = get_token(admin, "/applications")

    def register(client, username, role, **details):
        return client.post("/register", data={
            "username": username, "role": role, "password": password, "confirm_password": password,
            "csrf_token": get_token(client, "/register"), **details,
        })

    dispatcher = app.test_client()
    assert register(dispatcher, "FalseAdmin", "administrator").status_code == 400
    assert register(dispatcher, "Desk", "dispatcher").location == "/application-status"
    assert dispatcher.get("/applications").location == "/application-status"
    assert b"Desk" in admin.get("/applications").data
    assert admin.post("/applications/Desk/decision", data={
        "decision": "approved", "csrf_token": admin_token,
    }).status_code == 303
    assert dispatcher.get("/").status_code == 200
    dispatcher_token = get_token(dispatcher, "/applications")

    lab = app.test_client()
    assert register(lab, "CentralLab", "laboratory", facility="Central Lab").status_code == 400
    invalid_documents = sample_documents()
    invalid_documents["license"] = (BytesIO(b"<html>not a PDF</html>"), "license.pdf")
    assert register(lab, "CentralLab", "laboratory", facility="Central Lab", **invalid_documents).status_code == 400
    assert register(lab, "CentralLab", "laboratory", facility="Central Lab", **sample_documents()).status_code == 303
    assert accounts.directory()["laboratories"] == []
    assert lab.get("/api/transport-requests").status_code == 403
    doc = "/applications/CentralLab/documents/license"
    assert admin.get(doc).status_code == 404
    assert lab.get(doc).location == "/application-status"
    response = dispatcher.get(doc)
    assert response.status_code == 200
    assert response.headers["Content-Disposition"].startswith("attachment;")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.data.startswith(b"%PDF-")
    rejection = {"decision": "rejected", "note": "Please upload the complete licence.", "csrf_token": dispatcher_token}
    assert dispatcher.post("/applications/CentralLab/decision", data={**rejection, "note": ""}).status_code == 400
    assert dispatcher.post("/applications/CentralLab/decision", data=rejection).status_code == 303
    assert b"Please upload the complete licence." in lab.get("/application-status").data
    assert dispatcher.get(doc).status_code == 404

    token = get_token(lab, "/choose-role")
    assert lab.post("/choose-role", data={
        "role": "laboratory", "facility": "Central Lab", "csrf_token": token, **sample_documents(),
    }).status_code == 303
    assert admin.post("/applications/CentralLab/decision", data={
        "decision": "approved", "csrf_token": admin_token,
    }).status_code == 409
    approval = {"decision": "approved", "csrf_token": dispatcher_token}
    assert dispatcher.post("/applications/CentralLab/decision", data=approval).status_code == 303
    assert dispatcher.post("/applications/CentralLab/decision", data=approval).status_code == 409
    assert dispatcher.get(doc).status_code == 404
    assert accounts.directory()["laboratories"] == ["Central Lab"]
    assert lab.get("/laboratory").status_code == 200


def test_legacy_staff_are_not_automatically_trusted(tmp_path):
    database = tmp_path / "previous.sqlite3"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE accounts (username TEXT COLLATE NOCASE PRIMARY KEY, password_hash TEXT, role TEXT, facility TEXT)")
        connection.execute("INSERT INTO accounts VALUES ('OldDesk', 'unused', 'dispatcher', NULL)")
        connection.execute("INSERT INTO accounts VALUES ('OldLab', 'unused', 'laboratory', 'Legacy Lab')")
    app = create_app(database)
    accounts = AccountRepository(database)
    assert accounts.find("OldDesk")["approval_status"] == "pending"
    assert accounts.find("OldLab")["approval_status"] == "documents_required"
    assert accounts.directory()["laboratories"] == []
    old_desk = app.test_client()
    with old_desk.session_transaction() as session:
        session["username"] = "OldDesk"
    assert old_desk.get("/applications").location == "/application-status"


def test_web_administrator_setup_is_opt_in_and_single_use(tmp_path, monkeypatch):
    from hashlib import sha256

    app = create_app(tmp_path / "bootstrap.sqlite3")
    client = app.test_client()
    path = "/administrator-setup"
    assert client.get(path).status_code == 404
    code = "a-fixture-code-for-first-owner"
    monkeypatch.setenv("BLOODTRANSPORT_ADMIN_SETUP_HASH", sha256(code.encode()).hexdigest())
    monkeypatch.setenv("BLOODTRANSPORT_ADMIN_SETUP_EXPIRES", "4102444800")
    values = {"username": "OwnerAdmin", "password": "test-password-42",
              "confirm_password": "test-password-42", "csrf_token": get_token(client, path)}
    assert client.post(path, data={**values, "setup_code": "wrong"}).status_code == 400
    assert client.post(path, data={**values, "setup_code": code}).status_code == 303
    assert client.get("/").location == "/applications"
    assert app.test_client().get(path).status_code == 404


def test_public_forms_accept_head_without_authenticating(tmp_path):
    client = create_app(tmp_path / "monitor.sqlite3").test_client()
    for route in ("/login", "/register"):
        response = client.head(route)
        assert response.status_code == client.get(route).status_code == 200
        assert not response.data
    assert client.get("/api/transport-requests").status_code == 401
    assert client.get("/").location == "/login"
