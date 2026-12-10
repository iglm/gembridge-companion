"""Lease/heartbeat in the model (2026-12-10): first-class fields
claimed_by/heartbeat_at/lease_expires_at/size_class/progress/
last_checkpoint, TTL by size class, zombie-delivery rejection and
self-approval rejected for the claimant too, dossier TTL/paths."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gembridge_companion.mission_queue import MissionItem
from gembridge_companion.server import Companion, TOOLS

RESULT = {"diff": ["d"], "tests": ["t"], "risks": ["r"], "next_step": "verify"}
REPORT = "# R\nVerdict: ok\nEvidence: e\nRisks: r\nNext step: n\n"


class LeaseHeartbeatModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ws = root / "ws"; self.ws.mkdir()
        self.state = root / "state"
        self.c = Companion(self.state, self.ws)

    def tearDown(self):
        self.tmp.cleanup()

    def _create(self, mid, owner="w-producer", **kw):
        return self.c.workflow_mission_create(
            {"mission_id": mid, "batch_id": "b", "title": mid,
             "objective": "do", "owner": owner, **kw})

    def _mission(self, mid):
        missions = self.c.workflow_mission_list({"batch_id": "b"})["missions"]
        return next(m for m in missions if m["mission_id"] == mid)

    def _write_report(self, mid):
        report = self.ws / self._mission(mid)["deliverables"][0]["path"]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(REPORT, encoding="utf-8")
        return report

    def _expire_lease(self, mid):
        queue_path = next(self.state.rglob("queue.json"))
        data = json.loads(queue_path.read_text(encoding="utf-8"))
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        for items in data["batches"].values():
            for m in items:
                if m["mission_id"] == mid:
                    m["lease_expires_at"] = past
                    if m.get("claim_lease"):
                        m["claim_lease"]["expires_at"] = past
        queue_path.write_text(json.dumps(data), encoding="utf-8")

    def test_tool_count_unchanged(self):
        self.assertEqual(len(TOOLS), 43)

    def test_claim_sets_first_class_fields_and_ttl_by_size(self):
        self._create("M1", size_class="S")
        nxt = self.c.workflow_mission_next(
            {"batch_id": "b", "claim": True, "actor": "w-alice"})
        m = nxt["mission"]
        self.assertEqual(m["claimed_by"], "w-alice")
        self.assertEqual(m["size_class"], "S")
        self.assertTrue(m["heartbeat_at"] and m["lease_expires_at"])
        self.assertEqual(m["claim_lease"]["owner"], "w-alice")
        self.assertEqual(m["claim_lease"]["expires_at"], m["lease_expires_at"])
        beat = self.c.workflow_mission_heartbeat(
            {"mission_id": "M1", "batch_id": "b", "actor": "w-alice",
             "progress": {"done": 3, "total": 10, "note": "tanda 1"},
             "checkpoint": {"note": "csv guardado",
                            "paths": ["reports/M1/REPORT.md"]}})
        self.assertEqual(beat["progress"]["done"], 3)
        self.assertEqual(beat["last_checkpoint"]["note"], "csv guardado")
        self.assertEqual(beat["last_checkpoint"]["progress"]["total"], 10)
        dossier = self.c.workflow_mission_dossier(
            {"mission_id": "M1", "batch_id": "b"})
        self.assertEqual(dossier["lease_ttl_seconds"], 2700)
        self.assertEqual(dossier["claimed_by"], "w-alice")
        self.assertTrue(dossier["report_paths"])
        self.assertFalse(dossier["must_split"])

    def test_old_queue_file_backfills_fields(self):
        item = MissionItem.from_dict({
            "mission_id": "OLD", "batch_id": "b", "template_id": "manual",
            "title": "t", "objective": "o", "status": "en-curso",
            "owner": "w-producer",
            "claim_lease": {"owner": "w-alice",
                            "heartbeat_at": "2026-12-10T15:00:00+00:00",
                            "expires_at": "2026-12-10T16:00:00+00:00"}})
        self.assertEqual(item.claimed_by, "w-alice")
        self.assertEqual(item.lease_expires_at, "2026-12-10T16:00:00+00:00")
        self.assertEqual(item.size_class, "M")
        self.assertEqual(item.to_dict()["claimed_by"], "w-alice")

    def test_zombie_delivery_rejected_expired_and_wrong_actor(self):
        self._create("M1")
        self.c.workflow_mission_next(
            {"batch_id": "b", "claim": True, "actor": "w-alice"})
        self._write_report("M1")
        with self.assertRaises(ValueError):  # wrong actor
            self.c.workflow_mission_submit_verification(
                {"mission_id": "M1", "batch_id": "b", "result": RESULT,
                 "actor": "w-bob"})
        self._expire_lease("M1")
        with self.assertRaises(ValueError):  # expired lease, even claimant
            self.c.workflow_mission_submit_verification(
                {"mission_id": "M1", "batch_id": "b", "result": RESULT,
                 "actor": "w-alice"})
        # Heartbeat after expiry revives the claim; submit then passes.
        self.c.workflow_mission_heartbeat(
            {"mission_id": "M1", "batch_id": "b", "actor": "w-alice"})
        submitted = self.c.workflow_mission_submit_verification(
            {"mission_id": "M1", "batch_id": "b", "result": RESULT,
             "actor": "w-alice"})
        self.assertEqual(submitted["mission"]["status"], "in-verification")

    def test_claimant_cannot_self_approve_or_claim_verification(self):
        self._create("M1", owner="w-producer")
        self.c.workflow_mission_next(
            {"batch_id": "b", "claim": True, "actor": "w-alice"})
        self._write_report("M1")
        self.c.workflow_mission_submit_verification(
            {"mission_id": "M1", "batch_id": "b", "result": RESULT,
             "actor": "w-alice",
             "verifier_assignee_ref": "w-alice"})  # claimant -> default
        self.assertEqual(self._mission("M1")["verifier_assignee"], "w-claude1")
        with self.assertRaises(ValueError):
            self.c.workflow_verification_claim(
                {"mission_id": "M1", "batch_id": "b", "verifier": "w-alice"})
        with self.assertRaises(ValueError):
            self.c.workflow_mission_complete(
                {"mission_id": "M1", "batch_id": "b", "verifier": "w-alice"})
        done = self.c.workflow_mission_complete(
            {"mission_id": "M1", "batch_id": "b", "verifier": "w-claude1"})
        self.assertEqual(done["mission"]["status"], "done")

    def test_heartbeat_takeover_after_expiry_declared(self):
        self._create("M1")
        self.c.workflow_mission_next(
            {"batch_id": "b", "claim": True, "actor": "w-alice"})
        with self.assertRaises(ValueError):  # live lease not stealable
            self.c.workflow_mission_heartbeat(
                {"mission_id": "M1", "batch_id": "b", "actor": "w-bob"})
        self._expire_lease("M1")
        beat = self.c.workflow_mission_heartbeat(
            {"mission_id": "M1", "batch_id": "b", "actor": "w-bob"})
        self.assertEqual(beat["claimed_by"], "w-bob")
        history = self._mission("M1")["history"]
        self.assertTrue(any("taken over" in h["detail"] for h in history))

    def test_unknown_size_class_rejected(self):
        with self.assertRaises(ValueError):
            self._create("M1", size_class="XXL")


if __name__ == "__main__":
    unittest.main()
