import re
from hashlib import sha256
from hmac import compare_digest
from io import BytesIO
from os import environ
from secrets import token_urlsafe
from time import time

import click
from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .roles import ROLE_LABELS

USERNAME = re.compile(r"[A-Za-z0-9_.-]{3,32}")
PASSWORD_HASH_METHOD = "pbkdf2:sha256:1000000"
PUBLIC_ENDPOINTS = {"health", "static", "auth.login", "auth.register", "auth.setup_administrator"}
READ_METHODS = {"GET", "HEAD", "OPTIONS"}
DOCUMENT_KINDS = ("authorization", "license")
DOCUMENT_LIMIT = 2 * 1024 * 1024
REVIEW_ROLES = {"administrator": ("dispatcher", "dispatcher"), "dispatcher": ("courier", "laboratory")}
ADMIN_ENDPOINTS = {"index", "auth.logout", "auth.review_applications", "auth.decide_application", "auth.download_document"}
ONBOARDING_ENDPOINTS = {"auth.application_status", "auth.setup_role", "auth.logout"}


def read_documents(role):
    if role == "dispatcher":
        return []
    documents = []
    for kind in DOCUMENT_KINDS:
        item = request.files.get(kind)
        if not item or not item.filename.lower().endswith(".pdf"):
            raise ValueError("Upload both supporting documents as PDFs.")
        content = item.stream.read(DOCUMENT_LIMIT + 1)
        if not content.startswith(b"%PDF-") or len(content) > DOCUMENT_LIMIT:
            raise ValueError("Each document must be a PDF no larger than 2 MB.")
        documents.append((kind, content))
    return documents


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = token_urlsafe(32)
    return session["csrf_token"]


def add_auth(app, accounts):
    auth = Blueprint("auth", __name__)
    missing_account_hash = generate_password_hash(token_urlsafe(32), method=PASSWORD_HASH_METHOD)
    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.globals["role_labels"] = {**ROLE_LABELS, "administrator": "Administrator"}
    app.jinja_env.globals["registration_roles"] = ROLE_LABELS

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.password_option()
    def create_admin(username, password):
        """Create the first administrator from a trusted server console."""
        if not USERNAME.fullmatch(username) or not 10 <= len(password) <= 128:
            raise click.ClickException("Use a valid username and a password of 10–128 characters.")
        error = accounts.create_first_admin(username, generate_password_hash(password, method=PASSWORD_HASH_METHOD))
        if error:
            raise click.ClickException(error)
        click.echo("Administrator created.")


    @app.cli.command("promote-first-admin")
    @click.option("--username", required=True)
    def promote_first_admin(username):
        """Assign the first administrator role to a trusted existing account."""
        if not USERNAME.fullmatch(username):
            raise click.ClickException("Enter a valid existing username.")
        error = accounts.promote_first_admin(username)
        if error:
            raise click.ClickException(error)
        click.echo("Administrator assigned.")

    @app.before_request
    def require_session():
        if request.endpoint is None:
            return None
        is_api = request.path.startswith("/api/")
        tracking_id = request.view_args.get("request_id") if request.endpoint == "workspace_tools.track" else None
        scan_path = url_for("sample_registry.scan", **request.view_args) if request.endpoint == "sample_registry.scan" else None
        if request.endpoint not in {"static", "health"}:
            username = session.get("username")
            g.account = accounts.find(username) if username else None
            if username and g.account is None:
                session.clear()
            if request.endpoint not in PUBLIC_ENDPOINTS:
                if g.account is None:
                    if is_api:
                        return jsonify(error="Sign in to continue."), 401
                    if scan_path:
                        session["scan_return"] = scan_path
                    if tracking_id and len(tracking_id) <= 36:
                        session["tracking_return"] = tracking_id
                    return redirect(url_for("auth.login"))
                if g.account["role"] is None and request.endpoint not in {"auth.setup_role", "auth.logout"}:
                    if is_api:
                        return jsonify(error="Choose a workspace role first."), 403
                    if scan_path:
                        session["scan_return"] = scan_path
                    if tracking_id and len(tracking_id) <= 36:
                        session["tracking_return"] = tracking_id
                    return redirect(url_for("auth.setup_role"))

                if g.account["approval_status"] != "approved" and request.endpoint not in ONBOARDING_ENDPOINTS:
                    if is_api:
                        return jsonify(error="Your account is awaiting approval."), 403
                    return redirect(url_for("auth.application_status"))
                if g.account["role"] == "patient" and request.blueprint != "care" and request.endpoint not in {"index", "auth.logout"}:
                    abort(403)
                if g.account["role"] == "administrator" and request.endpoint not in ADMIN_ENDPOINTS:
                    abort(403)

        if request.method not in READ_METHODS:
            submitted = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
            expected = session.get("csrf_token")
            if not expected or not submitted.isascii() or not compare_digest(expected, submitted):
                if is_api:
                    return jsonify(error="Refresh the page and try again."), 400
                return render_template(
                    "auth.html",
                    registering=request.endpoint == "auth.register",
                    setting_up=request.endpoint == "auth.setup_role",
                    admin_setup=request.endpoint == "auth.setup_administrator",
                    error="This form has expired. Please try again.",
                ), 400

    @app.after_request
    def prevent_private_caching(response):
        if request.endpoint not in {"static", "health"}:
            response.headers["Cache-Control"] = "no-store"
        return response

    def workspace_destination(tracking_return, scan_return=None):
        if scan_return:
            return redirect(scan_return, code=303)
        if tracking_return:
            return redirect(url_for("workspace_tools.track", request_id=tracking_return), code=303)
        return redirect(url_for("index"), code=303)

    def sign_in(username, application_pending=False):
        tracking_return = session.get("tracking_return")
        scan_return = session.get("scan_return")
        session.clear()
        session["username"] = username
        if application_pending:
            return redirect(url_for("auth.application_status"), code=303)
        return workspace_destination(tracking_return, scan_return)

    def role_selection():
        role = request.form.get("role", "")
        facility = request.form.get("facility", "").strip()
        if role == "patient" and request.endpoint == "auth.register":
            return role, None, None
        if role not in ROLE_LABELS:
            return role, facility, "Select a workspace role."
        if role == "laboratory" and not 1 <= len(facility) <= 100:
            return role, facility, "Enter your laboratory location (1–100 characters)."
        return role, facility if role == "laboratory" else None, None

    @auth.route("/login", methods=["GET", "POST"])
    def login():
        if "username" in session:
            return redirect(url_for("index"))
        if request.method in READ_METHODS:
            return render_template("auth.html", registering=False)

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        account = accounts.find(username) if USERNAME.fullmatch(username) else None
        stored_hash = account["password_hash"] if account is not None else missing_account_hash
        valid = 0 < len(password) <= 128 and check_password_hash(stored_hash, password)
        if account is not None and valid:
            return sign_in(account["username"], application_pending=account["approval_status"] != "approved")
        return render_template(
            "auth.html", registering=False, username=username[:32],
            error="That username or password did not match.",
        ), 401

    @auth.route("/administrator-setup", methods=["GET", "POST"])
    def setup_administrator():
        expected = environ.get("BLOODTRANSPORT_ADMIN_SETUP_HASH", "")
        expires = environ.get("BLOODTRANSPORT_ADMIN_SETUP_EXPIRES", "")
        if not re.fullmatch(r"[0-9a-f]{64}", expected) or not expires.isdecimal() or time() >= int(expires):
            abort(404)
        if accounts.has_administrator():
            abort(404)
        if request.method in READ_METHODS:
            return render_template("auth.html", admin_setup=True)

        code = request.form.get("setup_code", "")
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if len(code) > 128 or not compare_digest(sha256(code.encode()).hexdigest(), expected):
            error = "The setup code is invalid."
        elif not USERNAME.fullmatch(username):
            error = "Use 3–32 letters, numbers, dots, hyphens or underscores for your username."
        elif not 10 <= len(password) <= 128 or password != request.form.get("confirm_password"):
            error = "Enter matching passwords of 10–128 characters."
        else:
            error = accounts.create_first_admin(username, generate_password_hash(password, method=PASSWORD_HASH_METHOD))
            if error is None:
                return sign_in(username)
        return render_template("auth.html", admin_setup=True, error=error, username=username[:32]), 400

    @auth.route("/register", methods=["GET", "POST"])
    def register():
        if "username" in session:
            return redirect(url_for("index"))
        if request.method in READ_METHODS:
            return render_template("auth.html", registering=True)

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role, facility, role_error = role_selection()
        if not USERNAME.fullmatch(username):
            error = "Use 3–32 letters, numbers, dots, hyphens or underscores for your username."
        elif not 10 <= len(password) <= 128:
            error = "Choose a password with 10–128 characters."
        elif password != request.form.get("confirm_password"):
            error = "The passwords do not match."
        elif role_error:
            error = role_error
        elif role == "patient":
            if accounts.create(username, generate_password_hash(password, method=PASSWORD_HASH_METHOD), role, None):
                return sign_in(username)
            error = "That username is already in use."
        else:
            try:
                documents = read_documents(role)
            except ValueError as failure:
                error = str(failure)
            else:
                error = accounts.submit_application(
                    username, role, facility, documents,
                    password_hash=generate_password_hash(password, method=PASSWORD_HASH_METHOD),
                )
                if error is None:
                    return sign_in(username, application_pending=True)
        return render_template(
            "auth.html", registering=True, username=username[:32], role=role, facility=facility, error=error,
        ), 400

    @auth.route("/choose-role", methods=["GET", "POST"])
    def setup_role():
        account = g.account
        if account["role"] is not None and account["approval_status"] not in {"rejected", "documents_required"}:
            return redirect(url_for("index"))
        if request.method in READ_METHODS:
            return render_template("auth.html", setting_up=True, role=account["role"], facility=account["facility"])
        role, facility, error = role_selection()
        if error is None:
            try:
                documents = read_documents(role)
            except ValueError as failure:
                error = str(failure)
            else:
                error = accounts.submit_application(account["username"], role, facility, documents)
                if error is None:
                    return redirect(url_for("auth.application_status"), code=303)
        return render_template("auth.html", setting_up=True, role=role, facility=facility, error=error), 400

    @auth.get("/application-status")
    def application_status():
        if g.account["approval_status"] == "approved":
            return redirect(url_for("index"))
        return render_template("application_status.html", decision=accounts.latest_review(g.account["username"]))

    def review_roles():
        roles = REVIEW_ROLES.get(g.account["role"])
        if roles is None:
            abort(403)
        return roles

    @auth.get("/applications")
    def review_applications():
        return render_template("applications.html", applications=accounts.review_queue(review_roles()))

    @auth.get("/applications/<username>/documents/<kind>")
    def download_document(username, kind):
        document = accounts.review_document(username, kind, review_roles())
        if document is None:
            abort(404)
        response = send_file(BytesIO(document), mimetype="application/octet-stream",
                             as_attachment=True, download_name=f"{kind}.pdf", max_age=0)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @auth.post("/applications/<username>/decision")
    def decide_application(username):
        roles = review_roles()
        decision = request.form.get("decision")
        note = request.form.get("note", "").strip()
        if decision not in {"approved", "rejected"} or len(note) > 500 or (decision == "rejected" and not note):
            return render_template(
                "applications.html", applications=accounts.review_queue(roles),
                error="Enter a reason when rejecting an application (maximum 500 characters).",
            ), 400
        if not accounts.decide_application(username, g.account["username"], roles, decision, note):
            abort(409)
        return redirect(url_for("auth.review_applications"), code=303)

    @auth.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("auth.login"), code=303)

    app.register_blueprint(auth)
