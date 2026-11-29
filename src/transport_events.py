from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class TransportEvent:
    request_id: str
    previous_status: str
    status: str
    actor: str
    note: Optional[str] = None
    receipt_condition: Optional[str] = None
    receipt_note: Optional[str] = None
    pickup_issue: Optional[str] = None


def record_history(connection, event):
    connection.execute("""
        INSERT INTO transport_history (request_id, previous_status, status, actor, note)
        VALUES (?, ?, ?, ?, ?)
    """, (event.request_id, event.previous_status, event.status, event.actor, event.note))


def report_handoff_issue(connection, event):
    description = event.pickup_issue
    if event.receipt_condition in ("issue", "partial"):
        description = event.receipt_note
    if description:
        connection.execute("""
            INSERT INTO transport_incidents (request_id, description, reported_by)
            VALUES (?, ?, ?)
        """, (event.request_id, description, event.actor))


SUBSCRIBERS = (record_history, report_handoff_issue)


def publish_transport_event(connection, event):
    # Subscribers share the write transaction so failed history or issue writes roll back the handoff.
    for subscriber in SUBSCRIBERS:
        subscriber(connection, event)
