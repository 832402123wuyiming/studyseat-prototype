"""Beta policy candidates: verify API outcomes, persisted state and audit effects."""

from datetime import datetime, timedelta, timezone

import pytest
from test_phase3 import act, admin_post, auth, book, rows

from studyseat import reservations

START = datetime(2026, 12, 5, 1, 0, tzinfo=timezone.utc)


@pytest.fixture
def clock(monkeypatch):
    value = [START - timedelta(hours=1)]
    monkeypatch.setattr(reservations, "now_utc", lambda: value[0])
    return value


def reserve(client, headers, **changes):
    return book(
        client,
        headers,
        **{
            "start_at": reservations.utc_text(START),
            "end_at": reservations.utc_text(START + timedelta(minutes=15)),
            **changes,
        },
    )


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_short_booking_cutoff_audit_and_retry(client, app, clock, offset):
    headers = auth(client)
    record = reserve(client, headers)
    end = START + timedelta(minutes=15)
    clock[0] = end + timedelta(microseconds=offset)
    response = act(client, headers, record, "check-in", "boundary")
    allowed = offset < 0
    assert response.status_code == (200 if allowed else 409)
    if not allowed:
        assert response.json["error"]["code"] == "STATE_NOT_ALLOWED"
    current = next(row for row in rows(app, "reservations") if row["id"] == record["id"])
    assert current["status"] == ("IN_USE" if allowed else "EXPIRED")
    assert current["checked_in_at"] == (reservations.utc_text(clock[0]) if allowed else None)
    assert current["ended_at"] == (None if allowed else reservations.utc_text(end))
    events = [row for row in rows(app, "audit_events") if row["reservation_id"] == record["id"]]
    assert [row["action"] for row in events] == [
        "RESERVATION_CREATED",
        "CHECKED_IN" if allowed else "CHECKIN_EXPIRED",
    ]
    assert act(client, headers, record, "check-in", "boundary-retry").status_code == (
        200 if allowed else 409
    )
    assert rows(app, "reservations") == [current]
    assert [
        row for row in rows(app, "audit_events") if row["reservation_id"] == record["id"]
    ] == events


@pytest.mark.parametrize("status", ["IN_USE", "ON_LEAVE"])
@pytest.mark.parametrize("scope", ["seat", "room"])
def test_blocked_closure_preserves_pending_records_and_all_audits(
    client, app, clock, status, scope
):
    headers = auth(client)
    record = reserve(client, headers, end_at=reservations.utc_text(START + timedelta(hours=1)))
    pending = reserve(
        client,
        headers,
        start_at=reservations.utc_text(START + timedelta(hours=1)),
        end_at=reservations.utc_text(START + timedelta(hours=2)),
        idempotency_key="pending",
    )
    clock[0] = START
    assert act(client, headers, record, "check-in").status_code == 200
    if status == "ON_LEAVE":
        assert act(client, headers, record, "leave").status_code == 200
    admin = app.test_client()
    ah = auth(admin, admin=True)
    target = {"seat_id": record["seat_id"]} if scope == "seat" else {"room_id": record["room_id"]}
    before = {
        table: rows(app, table)
        for table in ("reservations", "resource_closures", "audit_events", "operation_receipts")
    }
    preview = admin_post(admin, ah, "closures/preview", reason="Beta 边界复验", **target)
    assert preview.status_code == 200
    data = preview.json["data"]
    assert [(row["id"], row["status"]) for row in data["blockers"]] == [(record["id"], status)]
    assert [row["id"] for row in data["affected"]] == [pending["id"]]
    response = admin_post(
        admin, ah, "closures", preview_token=data["preview_token"], idempotency_key="blocked"
    )
    assert response.status_code == 409
    assert response.json["error"]["code"] == "RESOURCE_IN_USE"
    for table, expected in before.items():
        assert rows(app, table) == expected
