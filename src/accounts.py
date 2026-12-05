import sqlite3
from contextlib import closing
from secrets import token_hex


class AccountRepository:
    def __init__(self, database_path):
        self.database_path = database_path
        with closing(sqlite3.connect(database_path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    username TEXT COLLATE NOCASE PRIMARY KEY NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT,
                    facility TEXT
                )
            """)
            columns = {column[1] for column in connection.execute("PRAGMA table_info(accounts)")}
            if "role" not in columns:
                connection.execute("ALTER TABLE accounts ADD COLUMN role TEXT")
            if "facility" not in columns:
                connection.execute("ALTER TABLE accounts ADD COLUMN facility TEXT")
            if "approval_status" not in columns:
                connection.execute("ALTER TABLE accounts ADD COLUMN approval_status TEXT NOT NULL DEFAULT 'approved'")
                connection.execute("""
                    UPDATE accounts SET approval_status = CASE
                        WHEN role = 'dispatcher' THEN 'pending'
                        WHEN role IN ('courier', 'laboratory') THEN 'documents_required'
                        ELSE 'approved'
                    END
                """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS onboarding_documents (
                    username TEXT COLLATE NOCASE NOT NULL REFERENCES accounts(username),
                    kind TEXT NOT NULL,
                    content BLOB NOT NULL,
                    PRIMARY KEY (username, kind)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS onboarding_reviews (
                    id INTEGER PRIMARY KEY,
                    username TEXT COLLATE NOCASE NOT NULL REFERENCES accounts(username),
                    reviewer TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    note TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS application_settings (
                    name TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)

    def session_secret(self):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute(
                "INSERT OR IGNORE INTO application_settings VALUES (?, ?)",
                ("session_secret", token_hex(32)),
            )
            return connection.execute(
                "SELECT value FROM application_settings WHERE name = ?", ("session_secret",)
            ).fetchone()[0]

    def create(self, username, password_hash, role, facility):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            result = connection.execute(
                "INSERT OR IGNORE INTO accounts (username, password_hash, role, facility) VALUES (?, ?, ?, ?)",
                (username, password_hash, role, facility),
            )
            return result.rowcount == 1

    def find(self, username):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT username, password_hash, role, facility, approval_status FROM accounts WHERE username = ?", (username,)
            ).fetchone()
        return dict(row) if row is not None else None

    def submit_application(self, username, role, facility, documents, password_hash=None):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if documents:
                stored = connection.execute("SELECT COALESCE(SUM(length(content)), 0) FROM onboarding_documents").fetchone()[0]
                if stored + sum(len(content) for _, content in documents) > 64 * 1024 * 1024:
                    return "Document storage is full. Contact the administrator."
            if password_hash is not None:
                result = connection.execute(
                    "INSERT OR IGNORE INTO accounts (username, password_hash, role, facility, approval_status) "
                    "VALUES (?, ?, ?, ?, 'pending')",
                    (username, password_hash, role, facility),
                )
                if not result.rowcount:
                    return "That username is already in use."
            else:
                result = connection.execute("""
                    UPDATE accounts SET role = ?, facility = ?, approval_status = 'pending'
                    WHERE username = ? AND (role IS NULL OR approval_status IN ('rejected', 'documents_required'))
                """, (role, facility, username))
                if not result.rowcount:
                    return "This application is already pending or approved."
            connection.executemany(
                "INSERT INTO onboarding_documents VALUES (?, ?, ?)",
                [(username, kind, content) for kind, content in documents],
            )
        return None

    def review_queue(self, roles):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT a.username, a.role, a.facility,
                    (SELECT COUNT(*) FROM onboarding_documents d WHERE d.username = a.username) AS documents
                FROM accounts a WHERE a.approval_status = 'pending' AND a.role IN (?, ?)
                ORDER BY a.rowid
            """, roles)
            return [dict(row) for row in rows]

    def review_document(self, username, kind, roles):
        with closing(sqlite3.connect(self.database_path)) as connection:
            row = connection.execute("""
                SELECT d.content FROM onboarding_documents d JOIN accounts a ON a.username = d.username
                WHERE a.username = ? AND d.kind = ? AND a.approval_status = 'pending' AND a.role IN (?, ?)
            """, (username, kind, *roles)).fetchone()
            return row[0] if row else None

    def decide_application(self, username, reviewer, roles, decision, note):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            result = connection.execute("""
                UPDATE accounts SET approval_status = ?
                WHERE username = ? AND username != ? AND approval_status = 'pending' AND role IN (?, ?)
            """, (decision, username, reviewer, *roles))
            if not result.rowcount:
                return False
            connection.execute(
                "INSERT INTO onboarding_reviews (username, reviewer, decision, note) VALUES (?, ?, ?, ?)",
                (username, reviewer, decision, note),
            )
            connection.execute("DELETE FROM onboarding_documents WHERE username = ?", (username,))
        return True

    def latest_review(self, username):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute("""
                SELECT reviewer, decision, note, reviewed_at FROM onboarding_reviews
                WHERE username = ? ORDER BY id DESC LIMIT 1
            """, (username,)).fetchone()
            return dict(row) if row else None

    def has_administrator(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            return connection.execute(
                "SELECT 1 FROM accounts WHERE role = 'administrator' LIMIT 1",
            ).fetchone() is not None

    def create_first_admin(self, username, password_hash):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM accounts WHERE role = 'administrator' LIMIT 1").fetchone():
                return "An administrator already exists."
            result = connection.execute(
                "INSERT OR IGNORE INTO accounts (username, password_hash, role) VALUES (?, ?, 'administrator')",
                (username, password_hash),
            )
            return None if result.rowcount else "That username is already in use."

    def promote_first_admin(self, username):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            if connection.execute("SELECT 1 FROM accounts WHERE role = 'administrator' LIMIT 1").fetchone():
                return "An administrator already exists."
            account = connection.execute("SELECT role FROM accounts WHERE username = ?", (username,)).fetchone()
            if account is None:
                return "No account exists with that username."
            if account[0] not in {None, "dispatcher"}:
                return "Choose an existing dispatcher or an account without a role."
            connection.execute(
                "UPDATE accounts SET role = 'administrator', approval_status = 'approved' WHERE username = ?",
                (username,),
            )
        return None

    def directory(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT username, role, facility FROM accounts
                WHERE approval_status = 'approved' AND role IN ('courier', 'laboratory') ORDER BY username
            """).fetchall()
        facilities = {row["facility"].casefold(): row["facility"] for row in rows if row["facility"]}
        return {
            "couriers": [row["username"] for row in rows if row["role"] == "courier"],
            "laboratories": sorted(facilities.values(), key=str.casefold),
        }
