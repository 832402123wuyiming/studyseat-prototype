"""Collect repeatable Beta day one checks without touching the daily database."""

import argparse
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[1]
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    temporary = output / "temporary"
    temporary.mkdir()
    environment.update(TEMP=str(temporary), TMP=str(temporary))
    commands = {
        "ruff-check": ["-m", "ruff", "check", "."],
        "ruff-format": ["-m", "ruff", "format", "--check", "."],
        "pytest": [
            "-m",
            "pytest",
            "-q",
            f"--basetemp={output / 'pytest-temp'}",
            f"--junitxml={output / 'pytest.xml'}",
        ],
        "process-smoke": ["scripts/process_smoke.py"],
    }
    checks = {}
    for name, command in commands.items():
        result = subprocess.run(
            [sys.executable, *command],
            cwd=root,
            env=environment,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        (output / f"{name}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        checks[name] = {"arguments": command, "exit_code": result.returncode}
        print(name, result.returncode, flush=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    report = {
        "revision": revision,
        "python": sys.version,
        "platform": platform.platform(),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "formal_non_author_acceptance": "pending",
    }
    (output / "verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return int(any(item["exit_code"] for item in checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
