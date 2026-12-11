"""P1 quota: incremental verification, disposable session, delta reads,
retrieval index, routing, quota calendar, terse schemas."""
import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gembridge_companion.p1_tools import (  # noqa: E402
    build_index, delta_read, disposable_context, etag_of, line_hashes,
    query_index, quota_calendar, route_phase, terse_description,
    verify_incremental)
from gembridge_companion.server import TOOLS, Companion, McpServer  # noqa: E402


class TestDeltaRead(unittest.TestCase):
    TEXT = "uno\ndos\ntres\n"

    def test_unchanged_receipt_is_tiny(self):
        out = delta_read(self.TEXT, "a.md", known_etag=etag_of(self.TEXT))
        self.assertTrue(out["unchanged"])
        self.assertEqual(out["saved_chars"], len(self.TEXT))
        self.assertNotIn("content", out)

    def test_changed_lines_only(self):
        first = delta_read(self.TEXT, "a.md")
        out = delta_read("uno\nDOS\ntres\ncuatro\n", "a.md",
                         known_line_hashes=first["line_hashes"])
        self.assertEqual([c["line"] for c in out["changed_lines"]], [2, 4])
        self.assertGreater(out["saved_chars"], 0)

    def test_malformed_etag_fails_safe_to_content(self):
        out = delta_read(self.TEXT, "a.md", known_etag="not-an-etag")
        self.assertFalse(out["unchanged"])
        self.assertEqual(out["content"], self.TEXT)


class TestVerifyIncremental(unittest.TestCase):
    def _item(self, key, text, **kw):
        return {"key": key,
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "line_hashes": line_hashes(text), **kw}

    def test_reuse_record_and_delta(self):
        r1 = verify_incremental(
            [self._item("a", "x\ny\n"), self._item("b", "p\n")], {})
        self.assertEqual(r1["pending"], 2)
        r2 = verify_incremental(
            [self._item("a", "x\ny\n", verdict="ok"),
             self._item("b", "p\n", verdict="ok")], r1["ledger"])
        self.assertEqual(r2["recorded"], 2)
        r3 = verify_incremental(
            [self._item("a", "x\ny\n"), self._item("b", "p\nq\n")],
            r2["ledger"])
        by_key = {r["key"]: r for r in r3["results"]}
        self.assertEqual(by_key["a"]["status"], "reused")
        self.assertFalse(by_key["a"]["needs_model"])
        self.assertEqual(by_key["b"]["status"], "changed")
        self.assertEqual(by_key["b"]["changed_lines"], [2])
        self.assertEqual(r3["needs_model_count"], 1)


class TestDisposableAndCacheOrder(unittest.TestCase):
    def test_stable_prefix_same_cache_key_across_missions(self):
        base = {"phase": "production",
                "tool_profile": {"tools": [{"name": "t1"}, {"name": "t2"}]}}
        a = disposable_context({**base, "mission_id": "M1", "title": "A"})
        b = disposable_context({**base, "mission_id": "M2", "title": "B"})
        self.assertEqual(a["cache_key"], b["cache_key"])
        self.assertEqual(a["stable_prefix"], b["stable_prefix"])
        self.assertNotEqual(a["volatile_suffix"], b["volatile_suffix"])


class TestRetrieval(unittest.TestCase):
    def test_cited_paragraph_not_chapter(self):
        docs = [{"path": "cafe.md",
                 "text": "La roya del cafeto se maneja con monitoreo.\n\n"
                         "El embolse del plátano protege el racimo.\n"},
                {"path": "suelo.md",
                 "text": "La cal corrige acidez tras análisis de suelo.\n"}]
        out = query_index(build_index(docs), "roya cafeto monitoreo")
        self.assertEqual(out["results"][0]["path"], "cafe.md")
        self.assertIn("roya", out["results"][0]["text"])


class TestRoutingAndCalendar(unittest.TestCase):
    def test_sensitive_veto_and_two_failure_escalation(self):
        self.assertEqual(route_phase("extract")["tier"],
                         "deterministic-or-cheapest")
        self.assertEqual(route_phase("extract", sensitive=True)["tier"],
                         "expensive-or-human")
        self.assertEqual(route_phase("synthesize", failures=2)["tier"],
                         "expensive")
        self.assertEqual(route_phase("judge")["tier"], "expensive")

    def test_expiring_first_reserve_protected(self):
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        out = quota_calendar([
            {"name": "later", "remaining_tokens": 1000,
             "expires_at": (now + timedelta(days=30)).strftime(fmt),
             "reserve_percent": 20},
            {"name": "soon", "remaining_tokens": 500,
             "expires_at": (now + timedelta(days=1)).strftime(fmt)}])
        self.assertEqual(out["spend_first"], "soon")
        later = [p for p in out["pools"] if p["name"] == "later"][0]
        self.assertEqual(later["reserve_tokens"], 200)
        self.assertEqual(later["usable_tokens"], 800)


class TestServerWiring(unittest.TestCase):
    def test_46_tools_and_terse_schemas_save(self):
        self.assertEqual(len(TOOLS), 46)
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            server = McpServer(Companion(Path(tmp) / "state", Path(tmp)))
            full = server.handle({"jsonrpc": "2.0", "id": 1,
                                  "method": "tools/list", "params": {}})
            terse = server.handle({"jsonrpc": "2.0", "id": 2,
                                   "method": "tools/list",
                                   "params": {"detail": "terse"}})
            full_chars = sum(len(t["description"])
                             for t in full["result"]["tools"])
            terse_chars = sum(len(t["description"])
                              for t in terse["result"]["tools"])
            self.assertLess(terse_chars, full_chars)
            self.assertTrue(all(len(t["description"]) <= 90
                                for t in terse["result"]["tools"]))

    def test_disposable_session_lifecycle_and_incremental(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            (ws / "doc.md").write_text("línea uno\nlínea dos\n",
                                       encoding="utf-8")
            c = Companion(Path(tmp) / "state", ws)
            c.workflow_mission_create(
                {"mission_id": "M1", "batch_id": "b", "title": "T",
                 "objective": "O", "owner": "w"})
            started = c.workflow_session_disposable(
                {"action": "start", "mission_id": "M1", "batch_id": "b"})
            self.assertIn("cache_key", started["context"])
            checked = c.workflow_session_disposable(
                {"action": "check", "session_id": started["session_id"]})
            self.assertTrue(checked["usable"])
            closed = c.workflow_session_disposable(
                {"action": "close", "session_id": started["session_id"]})
            self.assertEqual(closed["status"], "closed")
            r1 = c.workflow_verify_incremental(
                {"mission_id": "M1", "items": [{"path": "doc.md"}]})
            self.assertEqual(r1["pending"], 1)
            c.workflow_verify_incremental(
                {"mission_id": "M1",
                 "items": [{"path": "doc.md", "verdict": "ok"}]})
            r3 = c.workflow_verify_incremental(
                {"mission_id": "M1", "items": [{"path": "doc.md"}]})
            self.assertEqual(r3["reused"], 1)
            self.assertEqual(r3["needs_model_count"], 0)
            d = c.workflow_delta_read({"path": "doc.md"})
            d2 = c.workflow_delta_read(
                {"path": "doc.md", "known_etag": d["etag"]})
            self.assertTrue(d2["unchanged"])


if __name__ == "__main__":
    unittest.main()
