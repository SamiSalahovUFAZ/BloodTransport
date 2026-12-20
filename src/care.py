from datetime import date
import sqlite3
from contextlib import closing

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from .roles import role_required


def add_care(app, accounts):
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

    app.register_blueprint(care)
