from datetime import date
import sqlite3
from contextlib import closing

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .roles import can_view, role_required


def add_care(app, accounts, repository):
    care = Blueprint("care", __name__)

    def connect():
        db = sqlite3.connect(accounts.database_path)
        db.row_factory = sqlite3.Row
        return db

    with closing(connect()) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS profiles (
                patient TEXT PRIMARY KEY, name TEXT, blood TEXT, allergies TEXT
            );
            CREATE TABLE IF NOT EXISTS visits (patient TEXT, day TEXT, doctor TEXT, notes TEXT);
            CREATE TABLE IF NOT EXISTS readings (
                patient TEXT, day TEXT, weight REAL, pulse INTEGER, high INTEGER, low INTEGER
            );
            CREATE TABLE IF NOT EXISTS results (
                id INTEGER PRIMARY KEY, patient TEXT, issuer TEXT, test TEXT, value TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS result_samples (
                result_id INTEGER PRIMARY KEY, request_id TEXT, sample_code TEXT
            );
            CREATE TABLE IF NOT EXISTS shares (
                result_id INTEGER, recipient TEXT, PRIMARY KEY(result_id, recipient)
            );
        """)

    @care.route("/profile", methods=["GET", "POST"])
    @role_required("patient")
    def profile():
        user = g.account["username"]
        groups = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
        with closing(connect()) as db, db:
            if request.method == "POST":
                name = request.form.get("name", "").strip()
                blood = request.form.get("blood", "")
                allergies = request.form.get("allergies", "").strip()
                if not 1 <= len(name) <= 80 or blood not in ("", *groups) or len(allergies) > 300:
                    flash("Check your name, blood group and allergy notes.")
                else:
                    db.execute("INSERT OR REPLACE INTO profiles VALUES (?, ?, ?, ?)",
                               (user, name, blood, allergies))
                    flash("Profile saved.")
                return redirect(url_for("care.profile"), 303)
            info = db.execute("SELECT * FROM profiles WHERE patient = ?", (user,)).fetchone()
            return render_template("profile.html", info=info, groups=groups)

    @care.route("/journal", methods=["GET", "POST"])
    @role_required("patient")
    def journal():
        user = g.account["username"]
        today = date.today()
        with closing(connect()) as db, db:
            if request.method == "POST":
                kind = request.form.get("kind")
                try:
                    day = date.fromisoformat(request.form.get("day", ""))
                    if day > today:
                        raise ValueError
                    if kind == "visit":
                        doctor = request.form.get("doctor", "").strip()
                        notes = request.form.get("notes", "").strip()
                        if not 1 <= len(doctor) <= 100 or len(notes) > 500:
                            raise ValueError
                        db.execute("INSERT INTO visits VALUES (?, ?, ?, ?)",
                                   (user, day.isoformat(), doctor, notes))
                    elif kind == "reading":
                        weight = float(request.form.get("weight", ""))
                        pulse, high, low = (int(request.form.get(k, "")) for k in ("pulse", "high", "low"))
                        if not (0 < weight <= 1000 and 0 < pulse <= 500 and 0 < low < high <= 500):
                            raise ValueError
                        db.execute("INSERT INTO readings VALUES (?, ?, ?, ?, ?, ?)",
                                   (user, day.isoformat(), weight, pulse, high, low))
                    else:
                        raise ValueError
                except ValueError:
                    flash("Check the date and values. Systolic pressure must be higher than diastolic.")
                else:
                    flash("Entry saved.")
                return redirect(url_for("care.journal"), 303)

            visits = db.execute("SELECT * FROM visits WHERE patient=? ORDER BY day DESC, rowid DESC",
                                (user,)).fetchall()
            readings = db.execute("SELECT * FROM readings WHERE patient=? ORDER BY day DESC, rowid DESC",
                                  (user,)).fetchall()
            return render_template("journal.html", visits=visits, readings=readings, today=today)

    @care.route("/results", methods=["GET", "POST"])
    def results():
        user = g.account["username"]
        lab = g.account["role"] == "laboratory"
        sample = None
        if "sample" in request.args:
            sample = repository.get(request.args["sample"])
            if not lab or not sample or not can_view(g.account, sample) or sample.get("receipt_condition") != "accepted":
                abort(404)
        if not lab and g.account["role"] != "patient":
            abort(403)
        with closing(connect()) as db, db:
            if request.method == "POST":
                if not lab:
                    abort(403)
                owner = accounts.find(request.form.get("patient", "").strip())
                test = request.form.get("test", "").strip()
                value = request.form.get("value", "").strip()
                if not owner or owner["role"] != "patient":
                    flash("Enter a valid patient username.")
                elif not 1 <= len(test) <= 100 or not 1 <= len(value) <= 300:
                    flash("Enter the test name and result.")
                else:
                    result = db.execute(
                        "INSERT INTO results(patient, issuer, test, value) VALUES (?, ?, ?, ?)",
                        (owner["username"], user, test, value),
                    )
                    if sample:
                        db.execute("INSERT INTO result_samples VALUES (?, ?, ?)",
                                   (result.lastrowid, sample["id"], sample["sample_code"]))
                    flash("Published to " + owner["username"] + ".")
                return redirect(url_for("care.results"), 303)

            if lab:
                rows = db.execute("""
                    SELECT results.*, sample_code FROM results LEFT JOIN result_samples ON id=result_id
                    WHERE issuer=? OR id IN
                    (SELECT result_id FROM shares WHERE recipient=?) ORDER BY id DESC
                """, (user, user)).fetchall()
            else:
                rows = db.execute("SELECT * FROM results WHERE patient=? ORDER BY id DESC", (user,)).fetchall()
            access = {}
            if not lab:
                for row in db.execute("""
                    SELECT result_id, recipient FROM shares JOIN results ON results.id=shares.result_id
                    WHERE patient=? ORDER BY recipient
                """, (user,)):
                    access.setdefault(row["result_id"], []).append(row["recipient"])
            return render_template("results.html", rows=rows, lab=lab, access=access, sample=sample)

    @care.post("/results/<int:result_id>/access")
    @role_required("patient")
    def change_access(result_id):
        with closing(connect()) as db, db:
            row = db.execute("SELECT issuer FROM results WHERE id=? AND patient=?",
                             (result_id, g.account["username"])).fetchone()
            if not row:
                abort(404)
            target = accounts.find(request.form.get("recipient", "").strip())
            action = request.form.get("action")
            if not target or target["approval_status"] != "approved" or target["role"] != "laboratory" or target["username"] == row["issuer"]:
                flash("Choose another laboratory by username.")
            elif action == "share":
                db.execute("INSERT OR IGNORE INTO shares VALUES (?, ?)", (result_id, target["username"]))
                flash("Access granted to " + target["username"] + ".")
            elif action == "revoke":
                db.execute("DELETE FROM shares WHERE result_id=? AND recipient=?", (result_id, target["username"]))
                flash("Access revoked.")
            else:
                abort(400)
        return redirect(url_for("care.results"), 303)

    app.register_blueprint(care)
