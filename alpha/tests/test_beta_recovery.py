"""Recovery must preserve history and avoid duplicate timeout effects."""

import pytest

from scripts.verify_beta_recovery import rehearse


def test_recovery_preserves_data_and_worker_is_idempotent(tmp_path):
    report = rehearse(tmp_path / "fresh")
    assert report["source_unchanged"]
    assert report["audit_counts"] == {"RESERVATION_CREATED": 1, "CHECKIN_EXPIRED": 1}
    assert report["schema_before"] == 1
    assert report["schema_after"] == 5


def test_recovery_does_not_overwrite_evidence(tmp_path):
    marker = tmp_path / "recovery.json"
    marker.write_text("previous", encoding="utf-8")
    with pytest.raises(FileExistsError):
        rehearse(tmp_path)
    assert marker.read_text(encoding="utf-8") == "previous"
