import sqlite3
from contextlib import closing
from pathlib import Path

from .workflow import EDITABLE_STAGES
from .transport_events import TransportEvent, publish_transport_event

class TransportRequestRepository:
    def __init__(self, database_path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS transport_requests (
                    id TEXT PRIMARY KEY,
                    sample_code TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    status TEXT NOT NULL,
                    courier_name TEXT
                )
            """)

            columns = connection.execute(
                "PRAGMA table_info(transport_requests)"
            ).fetchall()
            existing_columns = {column[1] for column in columns}
            for name, definition in (
                ("courier_name", "TEXT"),
                ("priority", "TEXT NOT NULL DEFAULT 'standard'"),
                ("due_at", "TEXT"),
                ("created_at", "TEXT"),
                ("sample_type", "TEXT NOT NULL DEFAULT 'unspecified'"),
                ("receipt_condition", "TEXT"),
                ("receipt_note", "TEXT"),
                ("container_count", "INTEGER NOT NULL DEFAULT 1"),
                ("pickup_at", "TEXT"),
                ("pickup_contact", "TEXT NOT NULL DEFAULT ''"),
                ("delivery_contact", "TEXT NOT NULL DEFAULT ''"),
                ("instructions", "TEXT NOT NULL DEFAULT ''"),
                ("revision", "INTEGER NOT NULL DEFAULT 0"),
                ("picked_up_count", "INTEGER"),
                ("received_count", "INTEGER"),
            ):
                if name not in existing_columns:
                    connection.execute(
                        f"ALTER TABLE transport_requests ADD COLUMN {name} {definition}"
                    )

            connection.execute("""
                CREATE TABLE IF NOT EXISTS transport_history (
                    id INTEGER PRIMARY KEY,
                    request_id TEXT NOT NULL,
                    previous_status TEXT NOT NULL,
                    status TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            history_columns = {column[1] for column in connection.execute("PRAGMA table_info(transport_history)")}
            if "note" not in history_columns:
                connection.execute("ALTER TABLE transport_history ADD COLUMN note TEXT")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS transport_incidents (
                    id INTEGER PRIMARY KEY,
                    request_id TEXT NOT NULL REFERENCES transport_requests(id),
                    description TEXT NOT NULL,
                    reported_by TEXT NOT NULL,
                    reported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    resolved_by TEXT,
                    resolved_at TEXT
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS transport_incidents_by_request
                ON transport_incidents (request_id, resolved_at)
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS shipment_samples (
                    id TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL REFERENCES transport_requests(id),
                    code TEXT NOT NULL COLLATE NOCASE,
                    registered_by TEXT NOT NULL,
                    registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    intake_status TEXT,
                    intake_note TEXT,
                    checked_by TEXT,
                    checked_at TEXT,
                    UNIQUE (request_id, code)
                )
            """)

    def list_samples(self, request_id):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM shipment_samples WHERE request_id = ? ORDER BY rowid", (request_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def register_samples(self, job, entries, actor, revision):
        if job["status"] not in EDITABLE_STAGES or revision != str(job["revision"]):
            return "The shipment changed or has already left. Reload the manifest and try again."
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            result = connection.execute(
                "UPDATE transport_requests SET revision = revision + 1 WHERE id = ? AND revision = ?",
                (job["id"], job["revision"]),
            )
            if not result.rowcount:
                return "The shipment changed. Reload the manifest and try again."
            count = connection.execute(
                "SELECT COUNT(*) FROM shipment_samples WHERE request_id = ?", (job["id"],),
            ).fetchone()[0]
            if count + len(entries) > 100:
                connection.rollback()
                return "A shipment can contain at most 100 registered samples."
            try:
                connection.executemany(
                    "INSERT INTO shipment_samples (id, request_id, code, registered_by) VALUES (?, ?, ?, ?)",
                    [(sample_id, job["id"], code, actor) for sample_id, code in entries],
                )
            except sqlite3.IntegrityError:
                connection.rollback()
                return "One of these sample codes is already registered in this shipment."
            publish_transport_event(connection, TransportEvent(
                job["id"], job["status"], job["status"], actor,
                f"Registered {len(entries)} samples in the shipment manifest.",
            ))
        return None

    @staticmethod
    def _request_from_row(row):
        result = dict(row)
        if result["courier_name"] is None:
            del result["courier_name"]
        return result

    def save(self, transport_request):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("""
                INSERT INTO transport_requests
                    (id, sample_code, origin, destination, status, priority, due_at, created_at, sample_type,
                     container_count, pickup_at, pickup_contact, delivery_contact, instructions)
                VALUES
                    (:id, :sample_code, :origin, :destination, :status, :priority, :due_at, :created_at, :sample_type,
                     :container_count, :pickup_at, :pickup_contact, :delivery_contact, :instructions)
            """, transport_request)

    def update_plan(self, current, details, actor):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            result = connection.execute("""
                UPDATE transport_requests
                SET sample_code = :sample_code, origin = :origin, destination = :destination,
                    priority = :priority, sample_type = :sample_type, container_count = :container_count,
                    pickup_at = :pickup_at, due_at = :due_at, pickup_contact = :pickup_contact,
                    delivery_contact = :delivery_contact, instructions = :instructions, revision = revision + 1
                WHERE id = :id AND revision = :revision AND status IN ('pending', 'assigned')
            """, {**details, "id": current["id"], "revision": current["revision"]})
            if result.rowcount != 1:
                return False
            publish_transport_event(connection, TransportEvent(
                current["id"], current["status"], current["status"], actor, note="Request details updated",
            ))
            return True

    def get(self, request_id):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM transport_requests WHERE id = ?", (request_id,)
            ).fetchone()

        return self._request_from_row(row) if row is not None else None

    def list_all(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT request.*, (
                    SELECT COUNT(*) FROM transport_incidents AS incident
                    WHERE incident.request_id = request.id AND incident.resolved_at IS NULL
                ) AS open_incidents
                FROM transport_requests AS request
                ORDER BY request.rowid DESC
                """
            ).fetchall()

        return [self._request_from_row(row) for row in rows]

    def change_status(
        self, current, status, actor, *,
        courier_name=None, receipt_condition=None, receipt_note=None, note=None,
        picked_up_count=None, pickup_issue=None, received_count=None, sample_receipts=(),
    ):
        request_id = current["id"]
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            result = connection.execute("""
                UPDATE transport_requests
                SET status = ?, courier_name = COALESCE(?, courier_name),
                    receipt_condition = COALESCE(?, receipt_condition),
                    receipt_note = COALESCE(?, receipt_note), picked_up_count = COALESCE(?, picked_up_count),
                    received_count = COALESCE(?, received_count),
                    revision = revision + 1
                WHERE id = ? AND revision = ?
            """, (status, courier_name, receipt_condition, receipt_note, picked_up_count, received_count,
                  request_id, current["revision"]))

            if result.rowcount != 1:
                return None

            connection.executemany("""
                UPDATE shipment_samples
                SET intake_status = ?, intake_note = ?, checked_by = ?, checked_at = CURRENT_TIMESTAMP
                WHERE id = ? AND request_id = ?
            """, [(outcome, detail, actor, sample_id, request_id) for outcome, detail, sample_id in sample_receipts])

            publish_transport_event(connection, TransportEvent(
                request_id, current["status"], status, actor, note, receipt_condition, receipt_note, pickup_issue,
            ))

            row = connection.execute(
                "SELECT * FROM transport_requests WHERE id = ?", (request_id,)
            ).fetchone()

        return self._request_from_row(row)

    def assign_batch(self, entries, courier, actor):
        results = []
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            for entry in entries:
                request_id = entry["id"]
                row = connection.execute(
                    "SELECT status, revision FROM transport_requests WHERE id = ?", (request_id,),
                ).fetchone()
                if row is None or row["status"] != "pending" or row["revision"] != entry["revision"]:
                    results.append({"id": request_id, "assigned": False, "reason": "Request changed or is no longer awaiting assignment."})
                    continue
                connection.execute("""
                    UPDATE transport_requests SET status = 'assigned', courier_name = ?, revision = revision + 1
                    WHERE id = ?
                """, (courier, request_id))
                publish_transport_event(connection, TransportEvent(
                    request_id, "pending", "assigned", actor, note="Batch assignment: " + courier,
                ))
                results.append({"id": request_id, "assigned": True})
        return results

    def history(self, request_id):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT previous_status, status, actor, changed_at, note
                FROM transport_history
                WHERE request_id = ?
                ORDER BY id
            """, (request_id,)).fetchall()

        return [dict(row) for row in rows]

    def incidents(self, request_id):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT id, description, reported_by, reported_at, resolved_by, resolved_at
                FROM transport_incidents
                WHERE request_id = ? ORDER BY id DESC
            """, (request_id,)).fetchall()
        return [dict(row) for row in rows]

    def incident_feed(self):
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("""
                SELECT id, request_id, description, reported_by, reported_at, resolved_by, resolved_at
                FROM transport_incidents
                ORDER BY resolved_at IS NOT NULL, id DESC
            """).fetchall()
        return [dict(row) for row in rows]

    def report_incident(self, request_id, description, actor):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            result = connection.execute("""
                INSERT INTO transport_incidents (request_id, description, reported_by)
                VALUES (?, ?, ?)
            """, (request_id, description, actor))
            return result.lastrowid

    def resolve_incident(self, request_id, incident_id, actor):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            result = connection.execute("""
                UPDATE transport_incidents
                SET resolved_by = ?, resolved_at = CURRENT_TIMESTAMP
                WHERE request_id = ? AND id = ? AND resolved_at IS NULL
            """, (actor, request_id, incident_id))
            return result.rowcount == 1
