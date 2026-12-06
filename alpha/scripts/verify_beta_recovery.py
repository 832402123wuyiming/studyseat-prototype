"""Rehearse backup, restore, upgrade and independent timeout CLI replay on demo data."""

import argparse
import hashlib
import json
import os
import platform
import secrets
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.backup_db import backup  # noqa: E402
from studyseat import create_app  # noqa: E402
from studyseat.db import SCHEMA_VERSION, get_db  # noqa: E402
from studyseat.seed import DEFAULT_RULES, seed_demo  # noqa: E402


def rehearse(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    original, saved, restored = [output / n for n in ("original.db", "backup.db", "restored.db")]
    secret = secrets.token_hex(32)
    now = datetime.now(timezone.utc)

    def text(value):
        return value.isoformat(timespec="microseconds").replace("+00:00", "Z")

    app = create_app({"DATABASE": str(original), "SECRET_KEY": secret})
    with app.app_context():
        db = get_db()
        db.executescript((ROOT / "studyseat/schema.sql").read_text(encoding="utf-8"))
        db.execute("PRAGMA user_version=1")
        db.execute("INSERT INTO schema_versions VALUES(1,?)", (text(now),))
        seed_demo()
        db.execute(
            "INSERT INTO reservations(id,student_id,seat_id,start_at,end_at,status,"
            "rule_version_id,rule_snapshot_json,idempotency_key,created_at) "
            "VALUES('recovery-fixture','student01','activity-24:A01',?,?,'PENDING_CHECKIN',1,?,'recovery',?)",
            (
                text(now - timedelta(minutes=20)),
                text(now + timedelta(hours=1)),
                json.dumps(DEFAULT_RULES),
                text(now),
            ),
        )
        db.execute(
            "INSERT INTO audit_events(actor_id,reservation_id,action,target_id,occurred_at) "
            "VALUES('student01','recovery-fixture','RESERVATION_CREATED','recovery-fixture',?)",
            (text(now),),
        )
        backup(original, saved)
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    backup(saved, restored)
    env = dict(
        os.environ,
        STUDYSEAT_DATABASE=str(restored),
        STUDYSEAT_SECRET_KEY=secret,
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
    )
    runs = []
    for name, args in [
        ("upgrade", ["init-db"]),
        ("upgrade-replay", ["init-db"]),
        ("worker-first", ["expire-reservations"]),
        ("worker-restart", ["expire-reservations"]),
    ]:
        result = subprocess.run(
            [sys.executable, "-m", "flask", "--app", "studyseat", *args],
            cwd=ROOT,
            env=env,
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        (output / f"{name}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        assert result.returncode == 0, result.stderr
        runs.append({"step": name, "exit_code": result.returncode})
    with sqlite3.connect(restored) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        state = db.execute(
            "SELECT status FROM reservations WHERE id='recovery-fixture'"
        ).fetchone()[0]
        events = dict(db.execute("SELECT action,COUNT(*) FROM audit_events GROUP BY action"))
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        assert version == SCHEMA_VERSION and state == "EXPIRED" and integrity == "ok"
        assert events == {"RESERVATION_CREATED": 1, "CHECKIN_EXPIRED": 1}
    assert hashlib.sha256(original.read_bytes()).hexdigest() == digest
    report = {
        "result": "passed",
        "source_basis": "Day 2 ab71b8a89243a21b24196e4c60716d0151efbdbc plus recovery verifier",
        "latest_second_stage_integration": "See current regression and process-smoke logs",
        "python": sys.version,
        "platform": platform.platform(),
        "executed_at": text(now),
        "schema_before": 1,
        "schema_after": version,
        "state": state,
        "audit_counts": events,
        "integrity_check": integrity,
        "source_unchanged": True,
        "runs": runs,
        "http_service_started": False,
        "non_author_acceptance": "pending",
    }
    (output / "recovery.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    print(json.dumps(rehearse(parser.parse_args().output), indent=2))
