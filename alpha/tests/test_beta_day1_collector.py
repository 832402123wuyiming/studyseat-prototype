"""Protect existing verification evidence from accidental replacement."""

import subprocess
import sys
from pathlib import Path


def test_beta_collector_preserves_existing_evidence(tmp_path):
    marker = tmp_path / "verification.json"
    marker.write_text('"previous run"', encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "scripts" / "verify_beta_day1.py"
    result = subprocess.run(
        [sys.executable, str(script), "--output", str(tmp_path)],
        capture_output=True,
        timeout=10,
    )
    assert result.returncode != 0
    assert marker.read_text(encoding="utf-8") == '"previous run"'
    assert list(tmp_path.iterdir()) == [marker]
