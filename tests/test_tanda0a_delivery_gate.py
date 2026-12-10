"""Tanda 0 defects + tanda A delivery gate."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from gembridge_companion.batch_tools import claims_validate
from gembridge_companion.context_tools import (create_checkpoint,
                                               diff_checkpoint, rollback,
                                               select_context)
from gembridge_companion.mission_queue import (BatchQueue, MissionItem,
                                               MissionStatus)
from gembridge_companion.mission_queue.templates_generic import \
    get_generic_templates
from gembridge_companion.quality_tools import (csv_schema_validate,
                                               privacy_guard)
from gembridge_companion.server import Companion, McpServer

RESULT = {"diff": ["x"], "tests": ["ok"], "risks": ["none"],
          "next_step": "review"}
REPORT = ("# Verdict\nOk.\n# Evidence\nFiles.\n# Risks\nNone.\n"
          "# Next step\nReview.\n")


class Tanda0Tests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.ws = self.root / "ws"
        self.ws.mkdir()

    def tearDown(self):
        self._td.cleanup()

    def test_load_does_not_fabricate_created_events_and_schema(self):
        q = BatchQueue(queue_id="q", domain="d")
        q.add_mission(MissionItem(mission_id="M", batch_id="B",
                                  template_id="t", title="t", objective="o"))
        path = self.root / "queue.json"
        q.save_json(path)
        raw = json.loads(path.read_text())
        self.assertEqual(raw["schema_version"], 1)
        self.assertEqual(raw["revision"], 1)
        for _ in range(3):
            loaded = BatchQueue.load_json(path)
            hist = loaded.batches["B"][0].history
            self.assertEqual([h["event"] for h in hist], ["created"])
            loaded.save_json(path)
        self.assertEqual(json.loads(path.read_text())["revision"], 4)

    def test_legacy_queue_migrates_and_future_schema_rejected(self):
        path = self.root / "queue.json"
        path.write_text(json.dumps({"queue_id": "q", "domain": "d",
                                    "batches": {}}))
        self.assertEqual(BatchQueue.load_json(path).schema_version, 1)
        path.write_text(json.dumps({"schema_version": 99, "queue_id": "q",
                                    "domain": "d", "batches": {}}))
        with self.assertRaises(ValueError):
            BatchQueue.load_json(path)

    def test_privacy_guard_never_clean_when_nothing_scanned(self):
        self.assertFalse(privacy_guard([self.root / "missing"])["clean"])
        empty = self.root / "empty"
        empty.mkdir()
        out = privacy_guard([empty])
        self.assertFalse(out["clean"])
        self.assertEqual(out["scanned_files"], 0)

    def test_checkpoint_id_manifest_and_hash_confined(self):
        (self.ws / "a.txt").write_text("one\n")
        ck = create_checkpoint(self.ws, ["a.txt"], label="base")
        with self.assertRaises(ValueError):
            diff_checkpoint(self.ws, "../escape")
        stored = (self.ws / ".gembridge-checkpoints" / ck["id"] / "a.txt")
        stored.write_text("tampered\n")
        with self.assertRaises(ValueError):
            rollback(self.ws, ck["id"])

    def test_selector_and_privacy_skip_escaping_symlinks(self):
        outside = self.root / "outside.md"
        outside.write_text("secretword context\n")
        (self.ws / "link.md").symlink_to(outside)
        (self.ws / "real.md").write_text("context here\n")
        selected = select_context(self.ws, query="context")
        self.assertNotIn("link.md",
                         [s["path"] for s in selected["selected"]])
        guard = privacy_guard([self.ws])
        self.assertFalse(guard["clean"])  # escaping symlink is an error

    def test_template_title_rendered(self):
        tpl = get_generic_templates()["fix-bug"]
        item = tpl.instantiate("M", "B", {"bug_ref": "#7", "area": "auth"})
        self.assertEqual(item.title, "Fix bug #7")

    def test_mcp_non_object_message_rejected_not_crash(self):
        server = McpServer(Companion(state_dir=self.root / "s",
                                     workspace=self.ws))
        for bad in ([1, 2], "x", 42, None):
            resp = server.handle(bad)
            self.assertEqual(resp["error"]["code"], -32600)
        resp = server.handle({"jsonrpc": "2.0", "id": 1, "method": "ping",
                              "params": [1]})
        self.assertEqual(resp["error"]["code"], -32602)


class TandaATests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = Path(self._td.name)
        self.ws = self.root / "ws"
        self.ws.mkdir()
        self.c = Companion(state_dir=self.root / "state", workspace=self.ws)

    def tearDown(self):
        self._td.cleanup()

    def _create_claim(self, **extra):
        created = self.c.workflow_mission_create({
            "mission_id": "M1", "batch_id": "B", "title": "t",
            "objective": "o", "owner": "producer", **extra})
        self.c.workflow_mission_next({"batch_id": "B", "claim": True})
        return created

    def test_gate_rejects_missing_then_accepts_full_report(self):
        created = self._create_claim()
        with self.assertRaises(ValueError):
            self.c.workflow_mission_submit_verification(
                {"mission_id": "M1", "batch_id": "B", "result": RESULT})
        report = self.ws / created["report_path"]
        report.parent.mkdir(parents=True)
        report.write_text("# Verdict\nOnly verdict.\n")
        with self.assertRaises(ValueError):
            self.c.workflow_mission_submit_verification(
                {"mission_id": "M1", "batch_id": "B", "result": RESULT})
        report.write_text(REPORT)
        out = self.c.workflow_mission_submit_verification(
            {"mission_id": "M1", "batch_id": "B", "result": RESULT})
        mission = out["mission"]
        self.assertEqual(mission["status"], "in-verification")
        validation = mission["delivery_validation"]
        self.assertTrue(validation["ok"])
        self.assertEqual(len(validation["deliverables"][0]["sha256"]), 64)
        names = {v["name"] for v in
                 validation["deliverables"][0]["validators"]}
        self.assertEqual(names, {"report_sections", "privacy_guard"})

    def test_declared_csv_deliverable_validated_by_machine(self):
        created = self._create_claim(deliverables=[
            {"path": "data.csv", "kind": "csv"}])
        report = self.ws / created["report_path"]
        report.parent.mkdir(parents=True)
        report.write_text(REPORT)
        (self.ws / "data.csv").write_text("a,b\n1,2,3\n")
        with self.assertRaises(ValueError):
            self.c.workflow_mission_submit_verification(
                {"mission_id": "M1", "batch_id": "B", "result": RESULT})
        (self.ws / "data.csv").write_text("a,b\n1,2\n")
        out = self.c.workflow_mission_submit_verification(
            {"mission_id": "M1", "batch_id": "B", "result": RESULT})
        self.assertTrue(out["mission"]["delivery_validation"]["ok"])

    def test_empty_deliverables_rejected(self):
        with self.assertRaises(ValueError):
            self.c.workflow_mission_create({
                "mission_id": "M2", "batch_id": "B", "title": "t",
                "objective": "o", "owner": "p", "deliverables": []})

    def test_numeric_null_semantics(self):
        p = self.ws / "claims.csv"
        header = ("afirmacion,valor,unidad,base,condicion,"
                  "fuente_en_workspace,estado,observacion\n")
        p.write_text(header + "Dosis,NA,,,,,[por verificar],sin dato\n")
        out = claims_validate(p)
        self.assertTrue(any(e["error"] == "numeric_null_undeclared"
                            for e in out["errors"]))
        p.write_text(header
                     + "Dosis,NA,,,,,[por verificar],B-DATOS falta fuente\n")
        self.assertTrue(claims_validate(p)["valid"])
        p2 = self.ws / "schema.csv"
        p2.write_text("valor,estado,observacion\nNA,unverified,B-DATA\n")
        self.assertTrue(csv_schema_validate(
            p2, ["valor"], ["valor"], "estado", None)["valid"])
        p2.write_text("valor,estado,observacion\nNA,verified,\n")
        self.assertFalse(csv_schema_validate(
            p2, ["valor"], ["valor"], "estado", None)["valid"])


if __name__ == "__main__":
    unittest.main()
