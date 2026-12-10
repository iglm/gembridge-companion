"""Zero-wait delegation: prepare -> tiny poll -> compact report -> review."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from gembridge_companion.delegate_tools import (
    build_delegation, clamp_report_cap, validate_delegate_report)
from gembridge_companion.server import Companion, McpServer, TOOLS

PREPARE = {
    "mission_id": "D1", "batch_id": "delegated",
    "title": "Audit the pricing module",
    "objective": "Review src/pricing.py for rounding bugs and fix them.",
    "worker": "gemini-web", "verifier": "claude-7", "host": "claude-1",
    "context_refs": ["src/pricing.py", "tests/test_pricing.py"],
    "constraints": ["No publishing", "Checkpoint before editing"],
    "acceptance_checks": ["unittest suite green",
                          "rounding uses Decimal, proven by a test"],
    "max_report_bytes": 4096,
}
REPORT = {"outcome": "in-verification",
          "summary": "Fixed float rounding in pricing; Decimal everywhere.",
          "diff": ["src/pricing.py: Decimal quantize"],
          "tests": ["unittest: 42 passed"],
          "risks": ["legacy invoices keep old rounding"],
          "next_step": "verifier cold review",
          "files_changed": ["src/pricing.py", "tests/test_pricing.py"]}


class DelegateToolTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        root = Path(self._td.name)
        self.workspace = root / "ws"
        self.workspace.mkdir()
        self.server = McpServer(Companion(state_dir=root / "state",
                                          workspace=self.workspace))

    def tearDown(self):
        self._td.cleanup()

    def call(self, name, arguments=None):
        resp = self.server.handle({"jsonrpc": "2.0", "id": 1,
                                   "method": "tools/call",
                                   "params": {"name": name,
                                              "arguments": arguments or {}}})
        return resp["result"]

    def payload(self, name, arguments=None):
        result = self.call(name, arguments)
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def test_registry_has_26_tools_including_delegation(self):
        names = {t["name"] for t in TOOLS}
        self.assertEqual(len(names), 26)
        for expected in ("workflow_delegate_prepare",
                         "workflow_delegate_status",
                         "workflow_delegate_report"):
            self.assertIn(expected, names)

    def test_prepare_poll_report_review_flow(self):
        prepared = self.payload("workflow_delegate_prepare", PREPARE)
        self.assertEqual(prepared["status"], "ready")
        self.assertEqual(prepared["wait_policy"]["host_tokens_while_waiting"], 0)
        self.assertIn("workflow__workflow_delegate_report",
                      prepared["dispatch_prompt"])
        self.assertIn("4096", prepared["dispatch_prompt"])
        self.assertIn("claude-7", prepared["dispatch_prompt"])

        status = self.payload("workflow_delegate_status",
                              {"mission_id": "D1"})
        self.assertEqual(status["status"], "ready")
        self.assertFalse(status["wake_host"])
        # The poll reply must stay tiny: that is the whole point.
        self.assertLess(len(json.dumps(status).encode()), 700)

        # Delivery gate: compact report alone is not enough.
        gated = self.call("workflow_delegate_report",
                          {"mission_id": "D1", "report": REPORT})
        self.assertTrue(gated["isError"])
        self.assertIn("delivery gate", gated["content"][0]["text"])
        report = self.workspace / prepared["report_path"]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# Verdict\nFixed.\n# Evidence\n42 tests.\n"
                          "# Risks\nLegacy rounding.\n"
                          "# Next step\nCold review.\n")
        accepted = self.payload("workflow_delegate_report",
                                {"mission_id": "D1", "report": REPORT})
        self.assertTrue(accepted["accepted"])
        self.assertEqual(accepted["status"], "in-verification")
        self.assertTrue(accepted["wake_host"])
        self.assertLessEqual(accepted["report_bytes"], 4096)
        self.assertEqual(len(accepted["report_sha256"]), 64)
        self.assertIn("COLD REVIEW", accepted["review_prompt"])
        self.assertIn("must not trust its summary",
                      accepted["review_prompt"])

        # Worker still cannot complete its own mission.
        selfish = self.call("workflow_mission_complete", {
            "mission_id": "D1", "batch_id": "delegated",
            "verifier": "gemini-web"})
        self.assertTrue(selfish["isError"])
        done = self.payload("workflow_mission_complete", {
            "mission_id": "D1", "batch_id": "delegated",
            "verifier": "claude-7"})
        self.assertEqual(done["mission"]["status"], "done")

    def test_blocked_report_wakes_host_with_coded_blocker(self):
        self.payload("workflow_delegate_prepare", PREPARE)
        accepted = self.payload("workflow_delegate_report", {
            "mission_id": "D1",
            "report": {"outcome": "blocked",
                       "summary": "Context file missing from workspace.",
                       "blocker": {
                           "reason": "src/pricing.py not in workspace",
                           "unblocked_by": "host seeds the file",
                           "advances_while_blocked": ["read tests"]}}})
        self.assertEqual(accepted["status"], "blocked")
        self.assertTrue(accepted["wake_host"])
        self.assertEqual(accepted["unblocked_by"], "host seeds the file")
        inbox = self.payload("workflow_blocker_inbox")
        self.assertEqual(inbox["blocked_total"], 1)

    def test_report_byte_cap_and_shape_enforced(self):
        self.payload("workflow_delegate_prepare",
                     {**PREPARE, "max_report_bytes": 1024})
        bloated = {**REPORT, "summary": "x" * 590,
                   "diff": ["y" * 290] * 12}
        bad = self.call("workflow_delegate_report",
                        {"mission_id": "D1", "report": bloated})
        self.assertTrue(bad["isError"])
        self.assertIn("cap is 1024", bad["content"][0]["text"])

        unknown = self.call("workflow_delegate_report", {
            "mission_id": "D1",
            "report": {**REPORT, "full_transcript": "..."}})
        self.assertTrue(unknown["isError"])
        self.assertIn("unknown report fields",
                      unknown["content"][0]["text"])

        no_tests = self.call("workflow_delegate_report", {
            "mission_id": "D1", "report": {**REPORT, "tests": []}})
        self.assertTrue(no_tests["isError"])

    def test_prepare_guards(self):
        same = self.call("workflow_delegate_prepare",
                         {**PREPARE, "verifier": "gemini-web"})
        self.assertTrue(same["isError"])
        no_checks = self.call("workflow_delegate_prepare",
                              {**PREPARE, "acceptance_checks": []})
        self.assertTrue(no_checks["isError"])
        bad_cap = self.call("workflow_delegate_prepare",
                            {**PREPARE, "max_report_bytes": 999999})
        self.assertTrue(bad_cap["isError"])

    def test_report_rejected_for_non_delegated_mission(self):
        self.payload("workflow_mission_create", {
            "mission_id": "M9", "batch_id": "B", "title": "t",
            "objective": "o", "owner": "producer"})
        bad = self.call("workflow_delegate_report",
                        {"mission_id": "M9", "batch_id": "B",
                         "report": REPORT})
        self.assertTrue(bad["isError"])
        self.assertIn("workflow_delegate_prepare",
                      bad["content"][0]["text"])

    def test_pure_functions(self):
        self.assertEqual(clamp_report_cap(None), 4096)
        with self.assertRaises(ValueError):
            clamp_report_cap(10)
        built = build_delegation(
            mission_id="X", batch_id="B", title="t", objective="o",
            worker="w", verifier="v", acceptance_checks=["c"])
        self.assertEqual(built["meta"]["protocol"], "delegate-zero-wait/1")
        normalized = validate_delegate_report(REPORT, 4096)
        self.assertLessEqual(normalized["_bytes"], 4096)


if __name__ == "__main__":
    unittest.main()
