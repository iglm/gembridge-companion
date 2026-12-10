"""Tests for v0.10-inspired access modes, conditional reads, schema ledger.

Not executed in the 2026-12-10 session: companion code execution remains
gated on Lucas's explicit authorization for the cloned commit. Run with
pytest once that gate opens.
"""
import pytest

from gembridge_companion.server import (
    TOOLS, _conditional_payload, _schema_ledger, _validate_mixed_access)


def test_every_tool_has_access_mode():
    assert {t["access"] for t in TOOLS} <= {"read", "write", "mixed"}
    mixed = {t["name"] for t in TOOLS if t["access"] == "mixed"}
    assert mixed == {"workflow_mission_next", "workflow_quota_invoice",
                     "workflow_session_disposable",
                     "workflow_retrieval_index"}


def test_mixed_validators_fail_closed():
    assert _validate_mixed_access("workflow_mission_next", {}) == "read"
    assert _validate_mixed_access(
        "workflow_mission_next", {"claim": True}) == "write"
    with pytest.raises(ValueError):
        _validate_mixed_access("workflow_mission_next", {"claim": "yes"})
    with pytest.raises(ValueError):
        _validate_mixed_access("workflow_retrieval_index",
                               {"action": "delete"})


def test_conditional_payload_receipt():
    payload = {"missions": [{"mission_id": "m1"}], "mission_count": 1}
    first = _conditional_payload(payload, "")
    assert first["unchanged"] is False and first["etag"].startswith("sha256:")
    again = _conditional_payload(payload, first["etag"])
    assert again["unchanged"] is True and again["saved_chars"] > 0
    assert "missions" not in again
    malformed = _conditional_payload(payload, "not-an-etag")
    assert malformed["unchanged"] is False and "missions" in malformed


def test_schema_ledger_sorted():
    rows = _schema_ledger(TOOLS)
    assert len(rows) == len(TOOLS)
    assert rows == sorted(rows, key=lambda r: -r["schema_chars"])
    assert all(r["schema_tokens_est"] > 0 for r in rows)
