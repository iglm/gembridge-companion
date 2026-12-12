"""Regression: a legacy blocker without reason must not poison queue load.

Real friction 2026-12-11/12: one malformed blocker record made every
workflow tool fail with "El bloqueo requiere 'reason' no vacio" while
files_* kept responding. Write path stays strict; load path is tolerant
with explicit placeholders.
"""
import json
import tempfile
import unittest
from pathlib import Path

from gembridge_companion.mission_queue import BatchQueue, BlockerInfo


def _queue_with_legacy_blocker():
    return {
        "queue_id": "repro", "domain": "test", "schema_version": 1,
        "revision": 1,
        "batches": {"tanda-1": [
            {"mission_id": "M-sana", "batch_id": "tanda-1",
             "template_id": "t", "title": "Sana", "objective": "ok",
             "status": "lista", "owner": "w-x"},
            {"mission_id": "M-legacy", "batch_id": "tanda-1",
             "template_id": "t", "title": "Legacy", "objective": "ok",
             "status": "bloqueada", "owner": "w-y",
             "blocker": {"reason": "", "unblocked_by": "",
                         "advances_while_blocked": []}},
        ]},
    }


class TestBlockerLegacyLoad(unittest.TestCase):
    def test_legacy_blocker_does_not_poison_queue_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "queue.json"
            p.write_text(json.dumps(_queue_with_legacy_blocker()),
                         encoding="utf-8")
            queue = BatchQueue.load_json(p)
        ids = [m.mission_id for ms in queue.batches.values() for m in ms]
        self.assertEqual(sorted(ids), ["M-legacy", "M-sana"])
        legacy = queue.get_mission("tanda-1", "M-legacy")
        self.assertIn("sin reason registrado", legacy.blocker.reason)
        self.assertIn("sin unblocked_by registrado",
                      legacy.blocker.unblocked_by)
        self.assertTrue(legacy.blocker.advances_while_blocked)

    def test_write_path_stays_strict(self):
        with self.assertRaises(ValueError):
            BlockerInfo.from_dict({"reason": "", "unblocked_by": "x",
                                   "advances_while_blocked": ["y"]})
        with self.assertRaises(ValueError):
            BlockerInfo.from_dict({"reason": "x", "unblocked_by": "",
                                   "advances_while_blocked": ["y"]})
        with self.assertRaises(ValueError):
            BlockerInfo.from_dict({"reason": "x", "unblocked_by": "y",
                                   "advances_while_blocked": []})

    def test_valid_blocker_round_trips_unchanged(self):
        data = {"reason": "falta fuente", "unblocked_by": "Lucas",
                "advances_while_blocked": ["otra tanda"]}
        blocker = BlockerInfo.from_dict(data, strict=False)
        self.assertEqual(blocker.reason, "falta fuente")
        self.assertEqual(blocker.unblocked_by, "Lucas")
        self.assertEqual(blocker.advances_while_blocked, ["otra tanda"])


if __name__ == "__main__":
    unittest.main()
