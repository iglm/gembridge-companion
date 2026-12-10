import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gembridge_companion.server import Companion, McpServer, TOOLS
from gembridge_companion.quota_tools import invoice_summary, receipt, tool_profile

class QuotaP0Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ws = root / "ws"; self.ws.mkdir()
        self.c = Companion(root / "state", self.ws)
        self.c.workflow_mission_create({"mission_id": "M1", "batch_id": "b",
            "title": "T", "objective": "O", "owner": "worker"})
    def tearDown(self): self.tmp.cleanup()
    def test_profile_saves(self):
        p = tool_profile(TOOLS, "claim")
        self.assertLess(p["tool_count"], len(TOOLS))
        self.assertGreater(p["saved_tokens_est_per_round"], 0)
        self.assertEqual(p["missing_from_registry"], [])
    def test_tools_list_phase_filter(self):
        r = McpServer(self.c).handle({"jsonrpc": "2.0", "id": 1,
            "method": "tools/list", "params": {"phase": "delegate"}})
        self.assertEqual(len(r["result"]["tools"]), 4)
    def test_receipt_compact(self):
        r = receipt({"ok": False, "errors": ["a"] * 20})
        self.assertEqual(r["verdict"], "attention")
        self.assertEqual(len(r["first_failures"]), 5)
        self.assertLess(r["receipt_tokens_est"], r["payload_tokens_est"] + 50)
    def test_invoice_budget_alert(self):
        out = self.c.workflow_quota_invoice({"mission_id": "M1",
            "budget_tokens": 1000,
            "record": [{"phase": "production", "category": "tools",
                        "tokens": 850, "measured": True}]})
        self.assertTrue(out["alert_80_percent"])
        self.assertEqual(out["measured_tokens"], 850)
    def test_preflight_and_dossier(self):
        pre = self.c.workflow_mission_preflight({"mission_id": "M1", "batch_id": "b"})
        self.assertTrue(pre["ready_to_wake"], pre)
        d = self.c.workflow_mission_dossier({"mission_id": "M1", "batch_id": "b"})
        self.assertEqual(d["phase"], "claim")
        self.assertTrue(d["dossier_sha256"])
        self.assertIn("tool_profile", d)
    def test_auto_invoice_on_tool_call(self):
        McpServer(self.c).handle({"jsonrpc": "2.0", "id": 2,
            "method": "tools/call", "params": {
                "name": "workflow_mission_dossier",
                "arguments": {"mission_id": "M1", "batch_id": "b"}}})
        inv = self.c.workflow_quota_invoice({"mission_id": "M1"})
        self.assertGreater(inv["total_tokens"], 0)
    def test_invoice_summary_cost(self):
        s = invoice_summary([{"tokens": 100, "phase": "a", "category": "x"}],
                            0, 2)
        self.assertEqual(s["cost_per_verified_deliverable"], 50.0)

if __name__ == "__main__":
    unittest.main()
