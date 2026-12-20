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

    app.register_blueprint(care)
