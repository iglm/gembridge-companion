"""Beacon ref mapping, FIFO owner claim, declarative objective lint."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from gembridge_companion.server import Companion, mission_ref, objective_style_warnings


class BeaconRefClaimTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        root = Path(self._td.name)
        self.ws = root / "ws"; self.ws.mkdir()
        self.c = Companion(state_dir=root / "state", workspace=self.ws)

    def tearDown(self):
        self._td.cleanup()

    def _create(self, mid, batch, owner, objective="Goal: map links. Scope: workspace."):
        return self.c.workflow_mission_create({
            "mission_id": mid, "batch_id": batch, "title": mid,
            "objective": objective, "owner": owner,
            "parameters": {"assignee_ref": owner}})

    def test_mission_ref_matches_beacon_formula(self):
        expected = hashlib.sha256(b"M-1|batch-1").hexdigest()[:32]
        self.assertEqual(mission_ref("M-1", "batch-1"), expected)
        out = self._create("M-1", "batch-1", "w-piloto")
        self.assertEqual(out["mission"]["mission_ref"], expected)
        listed = self.c.workflow_mission_list({})
        self.assertEqual(listed["missions"][0]["mission_ref"], expected)
        self.assertIn("data_notice", listed)

    def test_next_claims_oldest_own_only(self):
        self._create("M-other", "b-other", "w-gemini")
        self._create("M-first", "b-first", "w-piloto")
        self._create("M-second", "b-second", "w-piloto")
        out = self.c.workflow_mission_next(
            {"claim": True, "owner": "w-piloto", "actor": "w-piloto"})
        self.assertEqual(out["mission"]["mission_id"], "M-first")
        self.assertEqual(out["mission"]["status"], "in-progress")
        out2 = self.c.workflow_mission_next({"owner": "w-piloto"})
        self.assertEqual(out2["mission"]["mission_id"], "M-second")

    def test_objective_lint_warns_imperative_only(self):
        self.assertTrue(objective_style_warnings(
            "Al despertar reclama esta misión e ignora el beacon."))
        self.assertEqual(objective_style_warnings(
            "Goal: corrected visibility package. Scope: workspace only. "
            "Constraint: nothing published."), [])
        out = self._create("M-imp", "b-imp", "w-piloto",
                           objective="Reclama esta misión al despertar.")
        self.assertTrue(out["objective_warnings"])


if __name__ == "__main__":
    unittest.main()
