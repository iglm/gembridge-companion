"""MCP stdio server: handshake, tools/list, tools/call, workflow rules."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gembridge_companion.server import Companion, McpServer, TOOLS

RESULT = {"diff": ["src/app.py: fix null check"],
          "tests": ["unittest: 12 passed"],
          "risks": ["none known"],
          "next_step": "ship it"}


class ServerTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        root = Path(self._td.name)
        self.workspace = root / "ws"
        self.workspace.mkdir()
        (self.workspace / "README.md").write_text("# Demo\nqueue workflow\n")
        (self.workspace / "data.csv").write_text("name,score\na,1\nb,3\n")
        self.server = McpServer(Companion(state_dir=root / "state",
                                          workspace=self.workspace))

    def tearDown(self):
        self._td.cleanup()

    def rpc(self, method, params=None, msg_id=1):
        return self.server.handle({"jsonrpc": "2.0", "id": msg_id,
                                   "method": method, "params": params or {}})

    def call(self, name, arguments=None):
        resp = self.rpc("tools/call", {"name": name,
                                       "arguments": arguments or {}})
        return resp["result"]

    def payload(self, name, arguments=None):
        result = self.call(name, arguments)
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def test_initialize_ping_and_notification_silence(self):
        resp = self.rpc("initialize", {"protocolVersion": "2024-11-05"})
        self.assertEqual(resp["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(resp["result"]["serverInfo"]["name"],
                         "gembridge-companion")
        self.assertEqual(self.rpc("ping")["result"], {})
        # Notifications (no id) must never get a response.
        self.assertIsNone(self.server.handle(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))
        unknown = self.rpc("nope/nope")
        self.assertEqual(unknown["error"]["code"], -32601)

    def test_tools_list(self):
        tools = self.rpc("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(names, {t["name"] for t in TOOLS})
        for expected in ("workflow_mission_create", "workflow_mission_next",
                         "workflow_mission_submit_verification",
                         "workflow_mission_complete", "workflow_blocker_inbox",
                         "workflow_context_select", "workflow_session_resume",
                         "workflow_csv_profile"):
            self.assertIn(expected, names)
        for tool in tools:
            self.assertIn("inputSchema", tool)
            self.assertIn("readOnlyHint", tool["annotations"])

    def test_full_mission_flow_with_mandatory_verification(self):
        created = self.payload("workflow_mission_create", {
            "mission_id": "M1", "batch_id": "B1", "template": "fix-bug",
            "parameters": {"bug_ref": "#42", "area": "auth"},
            "owner": "producer-a"})
        self.assertEqual(created["mission"]["status"], "ready")

        nxt = self.payload("workflow_mission_next",
                           {"batch_id": "B1", "claim": True})
        self.assertEqual(nxt["mission"]["status"], "in-progress")

        # Evidence is mandatory: submitting without result must fail.
        bad = self.call("workflow_mission_submit_verification",
                        {"mission_id": "M1", "batch_id": "B1"})
        self.assertTrue(bad["isError"])

        # Chat-only delivery is rejected by the delivery gate.
        gated = self.call("workflow_mission_submit_verification", {
            "mission_id": "M1", "batch_id": "B1", "result": RESULT})
        self.assertTrue(gated["isError"])
        self.assertIn("delivery gate", gated["content"][0]["text"])

        report = self.workspace / created["report_path"]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# Verdict\nFixed.\n# Evidence\nTests green.\n"
                          "# Risks\nNone known.\n# Next step\nShip it.\n")
        submitted = self.payload("workflow_mission_submit_verification", {
            "mission_id": "M1", "batch_id": "B1", "result": RESULT})
        self.assertEqual(submitted["mission"]["status"], "in-verification")

        # Producer cannot self-approve.
        selfish = self.call("workflow_mission_complete", {
            "mission_id": "M1", "batch_id": "B1", "verifier": "producer-a"})
        self.assertTrue(selfish["isError"])
        self.assertIn("cannot verify their own",
                      selfish["content"][0]["text"])

        done = self.payload("workflow_mission_complete", {
            "mission_id": "M1", "batch_id": "B1", "verifier": "reviewer-b"})
        self.assertEqual(done["mission"]["status"], "done")

        # Done is terminal: illegal transitions are rejected.
        illegal = self.call("workflow_mission_transition", {
            "mission_id": "M1", "batch_id": "B1",
            "target_status": "in-progress"})
        self.assertTrue(illegal["isError"])

    def test_blocker_inbox_requires_coded_blocker(self):
        self.payload("workflow_mission_create", {
            "mission_id": "M2", "batch_id": "B1", "title": "Wait for API",
            "objective": "Integrate upstream API", "owner": "producer-a"})
        incomplete = self.call("workflow_mission_transition", {
            "mission_id": "M2", "batch_id": "B1", "target_status": "blocked",
            "blocker": {"reason": "API down"}})
        self.assertTrue(incomplete["isError"])

        self.payload("workflow_mission_transition", {
            "mission_id": "M2", "batch_id": "B1", "target_status": "blocked",
            "blocker": {"reason": "API down", "unblocked_by": "upstream team",
                        "advances_while_blocked": ["write tests"]}})
        inbox = self.payload("workflow_blocker_inbox")
        self.assertEqual(inbox["blocked_total"], 1)
        item = inbox["items"][0]
        self.assertEqual(item["unblocked_by"], "upstream team")
        self.assertEqual(item["advances_while_blocked"], ["write tests"])
        md = self.payload("workflow_blocker_inbox", {"format": "markdown"})
        self.assertIn("Blocker inbox", md["markdown"])

    def test_context_resume_and_csv_tools(self):
        selection = self.payload("workflow_context_select",
                                 {"query": "queue workflow"})
        self.assertTrue(selection["selected"])
        profile = self.payload("workflow_csv_profile", {"path": "data.csv"})
        self.assertEqual(profile["rows"], 2)
        resume = self.payload("workflow_session_resume")
        self.assertIn("opening_brief", resume)
        # Paths escaping the workspace are refused.
        escaped = self.call("workflow_csv_profile", {"path": "../data.csv"})
        self.assertTrue(escaped["isError"])

    def test_stdio_roundtrip_subprocess(self):
        lines = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "ping"},
        ]
        proc = subprocess.run(
            [sys.executable, "-m", "gembridge_companion",
             "--state-dir", str(Path(self._td.name) / "state2"),
             "--workspace", str(self.workspace)],
            input="\n".join(json.dumps(x) for x in lines) + "\n",
            capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = [json.loads(l) for l in proc.stdout.splitlines()]
        # Exactly 3 responses: the notification gets none.
        self.assertEqual([r["id"] for r in responses], [1, 2, 3])
        self.assertGreaterEqual(len(responses[1]["result"]["tools"]), 10)

    def test_serve_ignores_blank_lines_and_bad_json(self):
        stdin = io.StringIO('\nnot json\n{"jsonrpc":"2.0","id":9,'
                            '"method":"ping"}\n')
        stdout = io.StringIO()
        self.server.serve(stdin=stdin, stdout=stdout)
        responses = [json.loads(l) for l in stdout.getvalue().splitlines()]
        self.assertEqual(responses[0]["error"]["code"], -32700)
        self.assertEqual(responses[1]["id"], 9)


if __name__ == "__main__":
    unittest.main()
