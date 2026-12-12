"""Tests for v0.10-inspired access modes, conditional reads, schema ledger.

unittest style so CI (python -m unittest discover) runs them without
extra dependencies; also runnable under pytest.
"""
import unittest

from gembridge_companion.server import (
    TOOLS, _conditional_payload, _schema_ledger, _validate_mixed_access)


class V010AccessEtagTests(unittest.TestCase):
    def test_every_tool_has_access_mode(self):
        self.assertLessEqual({t["access"] for t in TOOLS},
                             {"read", "write", "mixed"})
        mixed = {t["name"] for t in TOOLS if t["access"] == "mixed"}
        self.assertEqual(mixed, {"workflow_mission_next",
                                 "workflow_quota_invoice",
                                 "workflow_session_disposable",
                                 "workflow_retrieval_index",
                                 "workflow_delivery_receipt",
                                 "workflow_ops_observe"})

    def test_mixed_validators_fail_closed(self):
        self.assertEqual(
            _validate_mixed_access("workflow_mission_next", {}), "read")
        self.assertEqual(_validate_mixed_access(
            "workflow_mission_next", {"claim": True}), "write")
        with self.assertRaises(ValueError):
            _validate_mixed_access("workflow_mission_next", {"claim": "yes"})
        with self.assertRaises(ValueError):
            _validate_mixed_access("workflow_retrieval_index",
                                   {"action": "delete"})

    def test_conditional_payload_receipt(self):
        payload = {"missions": [{"mission_id": "m1"}], "mission_count": 1}
        first = _conditional_payload(payload, "")
        self.assertIs(first["unchanged"], False)
        self.assertTrue(first["etag"].startswith("sha256:"))
        again = _conditional_payload(payload, first["etag"])
        self.assertIs(again["unchanged"], True)
        self.assertGreater(again["saved_chars"], 0)
        self.assertNotIn("missions", again)
        malformed = _conditional_payload(payload, "not-an-etag")
        self.assertIs(malformed["unchanged"], False)
        self.assertIn("missions", malformed)

    def test_schema_ledger_sorted(self):
        rows = _schema_ledger(TOOLS)
        self.assertEqual(len(rows), len(TOOLS))
        self.assertEqual(rows, sorted(rows, key=lambda r: -r["schema_chars"]))
        self.assertTrue(all(r["schema_tokens_est"] > 0 for r in rows))


if __name__ == "__main__":
    unittest.main()
