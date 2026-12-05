"""Run Beta guidance and policy checks with an isolated, file-controlled test clock."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALPHA = ROOT / "alpha"
sys.path.insert(0, str(ALPHA))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--browser-only", action="store_true")
    args = parser.parse_args()
    output = args.evidence_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    checks = {}

    def run(name, command, child_env):
        try:
            with (output / (name + ".txt")).open("w", encoding="utf-8") as log:
                result = subprocess.run(
                    command,
                    cwd=ROOT,
                    env=child_env,
                    stdout=log,
                    stderr=log,
                    timeout=180 if name == "beta-browser" else 1800,
                )
            checks[name] = {"command": command, "exit_code": result.returncode}
        except (OSError, subprocess.TimeoutExpired) as error:
            checks[name] = {"command": command, "exit_code": None, "error": str(error)}
        print(f"{name}: exit {checks[name]['exit_code']}", flush=True)

    # Production startup has no controllable-clock endpoint or environment setting.
    # Only this disposable test app reads the private fixture file.
    from werkzeug.serving import make_server

    from studyseat import api, create_app, reservations
    from studyseat.db import initialize
    from studyseat.seed import seed_demo

    with tempfile.TemporaryDirectory(prefix="studyseat-beta-day2-") as temporary:
        directory = Path(temporary)
        clock_file = directory / "clock.txt"
        clock_file.write_text("2026-12-05T00:00:00+00:00", encoding="utf-8")
        old_clock, old_health_clock = reservations.now_utc, api.utc_now
        reservations.now_utc = lambda: datetime.fromisoformat(
            clock_file.read_text(encoding="utf-8")
        )
        api.utc_now = lambda: reservations.utc_text(reservations.now_utc())
        server = thread = None
        try:
            app = create_app(
                {
                    "TESTING": True,
                    "SECRET_KEY": "beta-isolated-fixture-secret-" * 2,
                    "DATABASE": str(directory / "browser.sqlite3"),
                }
            )
            with app.app_context():
                initialize()
                seed_demo()
            server = make_server("127.0.0.1", 0, app, threaded=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            run(
                "beta-browser",
                [os.environ.get("STUDYSEAT_NODE", "node"), "alpha/tests/beta-guidance-browser.cjs"],
                dict(
                    env,
                    STUDYSEAT_TEST_URL=f"http://127.0.0.1:{server.server_port}",
                    STUDYSEAT_TEST_CLOCK=str(clock_file),
                    STUDYSEAT_EVIDENCE_DIR=str(output / "browser"),
                ),
            )
        except (OSError, SystemExit) as error:
            # Werkzeug exits when the environment refuses its local listener.
            checks["beta-browser"] = {
                "exit_code": None,
                "error": str(error.__context__ or error),
            }
        finally:
            if server:
                server.shutdown()
                server.server_close()
            if thread:
                thread.join(timeout=10)
            reservations.now_utc, api.utc_now = old_clock, old_health_clock
    if not args.browser_only:
        run(
            "full-regression",
            [sys.executable, "alpha/scripts/verify_phase4.py"],
            dict(env, STUDYSEAT_EVIDENCE_DIR=str(output / "regression")),
        )
    tracked = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT, text=True
    ).splitlines()
    result = {
        "result": "passed" if all(item["exit_code"] == 0 for item in checks.values()) else "failed",
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "dirty": bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)),
        "platform": platform.platform(),
        "python": sys.version,
        "source_sha256": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in tracked
            if name.startswith(("alpha/studyseat/", "alpha/tests/", "alpha/scripts/"))
        },
        "checks": checks,
        "verification_scope": "browser_only"
        if args.browser_only
        else "browser_and_full_regression",
        "rule_decision": "pending_team_confirmation",
        "formal_non_author_acceptance": "pending",
    }
    (output / "verification.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return result["result"] != "passed"


if __name__ == "__main__":
    sys.exit(main())
