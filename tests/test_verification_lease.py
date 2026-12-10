"""Verification lease + escalation (2026-12-10).

In-verification must not be a silent waiting room: entering verification
assigns a verifier (never the producer), claiming takes a lease with
heartbeat renewal, a deterministic sweep reannounces expired or unclaimed
verifications, and after N expiries the mission escalates with visible
code B-VERIFICATION-LEASE until a verifier claims it.
"""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gembridge_companion.mission_queue import BatchQueue, MissionItem
from gembridge_companion.server import Companion, McpServer, TOOLS

RESULT = {"diff": ["src/app.py: fix"], "tests": ["unittest: green"],
          "risks": ["none known"], "next_step": "ship it"}


def _future(hours: float) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


class VerificationLeaseTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        root = Path(self._td.name)
        self.workspace = root / "ws"
        self.workspace.mkdir()
        self.state = root / "state"
        self.companion = Companion(state_dir=self.state,
                                   workspace=self.workspace)

    def tearDown(self):
        self._td.cleanup()

    def _mission_in_verification(self, mission_id="M1", owner="producer-a",
                                 **submit_args):
        created = self.companion.workflow_mission_create({
            "mission_id": mission_id, "batch_id": "B1", "title": "T",
            "objective": "Deliver the thing", "owner": owner})
        self.companion.workflow_mission_next({"batch_id": "B1", "claim": True})
        report = self.workspace / created["report_path"]
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("# Verdict\nOk.\n# Evidence\nGreen.\n"
                          "# Risks\nNone.\n# Next step\nShip.\n")
        return self.companion.workflow_mission_submit_verification({
            "mission_id": mission_id, "batch_id": "B1", "result": RESULT,
            **submit_args})

    def test_default_verifier_assigned_and_never_producer(self):
        submitted = self._mission_in_verification()
        mission = submitted["mission"]
        self.assertEqual(mission["status"], "in-verification")
        self.assertEqual(mission["verifier_assignee"], "w-claude1")
        self.assertNotEqual(mission["verifier_assignee"], mission["owner"])
        self.assertIsNone(mission["verification_lease"])
        self.assertEqual(mission["verification_reannounces"], 0)

    def test_explicit_assignee_and_producer_fallback(self):
        submitted = self._mission_in_verification(
            verifier_assignee_ref="w-claude10")
        self.assertEqual(submitted["mission"]["verifier_assignee"],
                         "w-claude10")
        # Asking for the producer as verifier falls back to the default.
        submitted2 = self._mission_in_verification(
            mission_id="M2", verifier_assignee_ref="producer-a")
        self.assertEqual(submitted2["mission"]["verifier_assignee"],
                         "w-claude1")

    def test_producer_cannot_claim_own_verification(self):
        self._mission_in_verification()
        with self.assertRaises(ValueError) as ctx:
            self.companion.workflow_verification_claim(
                {"mission_id": "M1", "batch_id": "B1",
                 "verifier": "producer-a"})
        self.assertIn("cannot claim verification", str(ctx.exception))

    def test_claim_heartbeat_and_live_lease_not_stealable(self):
        self._mission_in_verification()
        claimed = self.companion.workflow_verification_claim(
            {"mission_id": "M1", "batch_id": "B1", "verifier": "w-claude1",
             "ttl_seconds": 3600})
        self.assertEqual(claimed["verification_lease"]["owner"], "w-claude1")
        with self.assertRaises(ValueError):
            self.companion.workflow_verification_claim(
                {"mission_id": "M1", "batch_id": "B1",
                 "verifier": "w-claude10"})
        renewed = self.companion.workflow_verification_claim(
            {"mission_id": "M1", "batch_id": "B1", "verifier": "w-claude1",
             "ttl_seconds": 7200})
        self.assertEqual(renewed["verification_lease"]["claimed_at"],
                         claimed["verification_lease"]["claimed_at"])
        self.assertGreater(renewed["verification_lease"]["expires_at"],
                           claimed["verification_lease"]["expires_at"])

    def test_expired_verification_lease_is_reannounced(self):
        self._mission_in_verification()
        self.companion.workflow_verification_claim(
            {"mission_id": "M1", "batch_id": "B1", "verifier": "w-claude1",
             "ttl_seconds": 3600})
        sweep = self.companion.workflow_verification_sweep(
            {"now": _future(2), "grace_seconds": 3600})
        self.assertEqual(len(sweep["reannounced"]), 1)
        self.assertEqual(sweep["reannounced"][0]["kind"], "expired")
        self.assertEqual(sweep["reannounced"][0]["reannounces"], 1)
        self.assertEqual(sweep["escalated"], [])
        self.assertTrue(sweep["backup"])
        self.assertTrue(Path(sweep["backup"]).is_file())
        health = self.companion.workflow_batch_health({})
        self.assertEqual(health["verification_unclaimed"], ["M1"])
        self.assertEqual(health["verification_escalated"], [])

    def test_unclaimed_verification_reannounced_after_grace(self):
        self._mission_in_verification()
        early = self.companion.workflow_verification_sweep(
            {"now": _future(0.5), "grace_seconds": 3600})
        self.assertEqual(early["reannounced"], [])
        self.assertEqual(early["waiting"], ["M1"])
        late = self.companion.workflow_verification_sweep(
            {"now": _future(2), "grace_seconds": 3600})
        self.assertEqual(late["reannounced"][0]["kind"], "unclaimed")

    def test_escalation_at_third_expiry_and_claim_recovers(self):
        self._mission_in_verification()
        # Expiry 1 and 2 reannounce; expiry 3 escalates (default max = 3).
        for step, hours in enumerate((2, 4, 6), start=1):
            sweep = self.companion.workflow_verification_sweep(
                {"now": _future(hours), "grace_seconds": 3600})
            if step < 3:
                self.assertEqual(len(sweep["reannounced"]), 1, sweep)
                self.assertEqual(sweep["escalated"], [])
            else:
                self.assertEqual(sweep["reannounced"], [])
                self.assertEqual(len(sweep["escalated"]), 1)
                self.assertEqual(sweep["escalated"][0]["code"],
                                 "B-VERIFICATION-LEASE")
                self.assertEqual(sweep["escalated"][0]["reannounces"], 3)
        health = self.companion.workflow_batch_health({})
        self.assertEqual(health["verification_escalated"], ["M1"])
        self.assertEqual(health["in_verification"], ["M1"])  # recoverable
        # A verifier claim clears the escalation immediately.
        self.companion.workflow_verification_claim(
            {"mission_id": "M1", "batch_id": "B1", "verifier": "w-claude10"})
        health = self.companion.workflow_batch_health({})
        self.assertEqual(health["verification_escalated"], [])

    def test_dry_run_reports_without_writing(self):
        self._mission_in_verification()
        sweep = self.companion.workflow_verification_sweep(
            {"now": _future(2), "grace_seconds": 3600, "dry_run": True})
        self.assertEqual(len(sweep["reannounced"]), 1)
        self.assertIsNone(sweep["backup"])
        health = self.companion.workflow_batch_health({})
        row = health["missions"][0]
        self.assertEqual(row["verification_reannounces"], 0)

    def test_old_queue_file_without_new_fields_loads(self):
        legacy = {"queue_id": "companion", "domain": "generic",
                  "batches": {"B1": [{
                      "mission_id": "OLD", "batch_id": "B1",
                      "template_id": "manual", "title": "Old",
                      "objective": "Legacy", "status": "en-verificacion",
                      "owner": "producer-a",
                      "result": {**RESULT, "report": None,
                                 "report_sha256": None,
                                 "recorded_at": "2026-12-10T00:00:00+00:00"}}]}}
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "queue.json").write_text(json.dumps(legacy))
        queue = BatchQueue.load_json(self.state / "queue.json")
        mission = queue.get_mission("B1", "OLD")
        self.assertIsNone(mission.verifier_assignee)
        self.assertEqual(mission.verification_reannounces, 0)
        # Sweep still reannounces the legacy unclaimed verification.
        sweep = self.companion.workflow_verification_sweep(
            {"now": _future(2), "grace_seconds": 3600})
        self.assertEqual(sweep["reannounced"][0]["mission_id"], "OLD")

    def test_concurrent_writes_do_not_corrupt_queue(self):
        self._mission_in_verification()
        errors = []

        def claim_loop(actor):
            try:
                comp = Companion(state_dir=self.state,
                                 workspace=self.workspace)
                for _ in range(15):
                    try:
                        comp.workflow_verification_claim(
                            {"mission_id": "M1", "batch_id": "B1",
                             "verifier": actor, "ttl_seconds": 3600})
                    except ValueError:
                        pass  # live lease held by the other verifier
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        def sweep_loop():
            try:
                comp = Companion(state_dir=self.state,
                                 workspace=self.workspace)
                for _ in range(15):
                    comp.workflow_verification_sweep(
                        {"grace_seconds": 3600, "dry_run": True})
                    comp.workflow_batch_health({})
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=claim_loop, args=("w-claude1",)),
                   threading.Thread(target=claim_loop, args=("w-claude10",)),
                   threading.Thread(target=sweep_loop),
                   threading.Thread(target=sweep_loop)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertEqual(errors, [])
        # Queue file is intact, loadable JSON with the mission present.
        raw = json.loads((self.state / "queue.json").read_text())
        self.assertIn("B1", raw["batches"])
        queue = BatchQueue.load_json(self.state / "queue.json")
        mission = queue.get_mission("B1", "M1")
        self.assertIn(mission.verification_lease["owner"],
                      ("w-claude1", "w-claude10"))

    def test_tools_registered(self):
        names = {t["name"] for t in TOOLS}
        self.assertIn("workflow_verification_claim", names)
        self.assertIn("workflow_verification_sweep", names)
        server = McpServer(self.companion)
        resp = server.handle({"jsonrpc": "2.0", "id": 1,
                              "method": "tools/list", "params": {}})
        listed = {t["name"] for t in resp["result"]["tools"]}
        self.assertIn("workflow_verification_claim", listed)
        self.assertIn("workflow_verification_sweep", listed)


if __name__ == "__main__":
    unittest.main()
