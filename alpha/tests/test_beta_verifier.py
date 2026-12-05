"""Evidence safety: preserve old runs and never report a blocked browser as passed."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from werkzeug import serving

from studyseat import api, reservations


def verifier():
    path = Path(__file__).resolve().parents[1] / "scripts/verify_beta_day2.py"
    spec = importlib.util.spec_from_file_location("beta_day2_verifier", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_existing_evidence_is_never_overwritten(tmp_path, monkeypatch):
    target = tmp_path / "old"
    target.mkdir()
    report = target / "verification.json"
    original = b'{"historical":"preserve bytes"}\n'
    report.write_bytes(original)
    monkeypatch.setattr(sys, "argv", ["verify_beta_day2", "--evidence-dir", str(target)])
    with pytest.raises(FileExistsError):
        verifier().main()
    assert report.read_bytes() == original
    assert list(target.iterdir()) == [report]


@pytest.mark.parametrize("error_type", [PermissionError, SystemExit])
def test_blocked_listener_is_failed_evidence_and_restores_clocks(tmp_path, monkeypatch, error_type):
    target = tmp_path / "new"
    old_clock, old_health_clock = reservations.now_utc, api.utc_now

    def denied(*args, **kwargs):
        raise error_type("controlled listener denial")

    monkeypatch.setattr(serving, "make_server", denied)
    monkeypatch.setattr(
        sys, "argv", ["verify_beta_day2", "--browser-only", "--evidence-dir", str(target)]
    )
    assert verifier().main()
    report = json.loads((target / "verification.json").read_text(encoding="utf-8"))
    assert report["result"] == "failed"
    assert report["verification_scope"] == "browser_only"
    assert report["checks"] == {
        "beta-browser": {"exit_code": None, "error": "controlled listener denial"}
    }
    assert reservations.now_utc is old_clock
    assert api.utc_now is old_health_clock
    assert not (target / "browser/results.json").exists()
