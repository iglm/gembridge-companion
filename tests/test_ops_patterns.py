import unittest

from gembridge_companion.ops_patterns import (
    delivery_receipt, quota_readiness, self_update_check,
    verify_delivery_receipt, watchdog_decision)

HASH_A = "a" * 64
HASH_B = "b" * 64


class WatchdogTests(unittest.TestCase):
    def test_healthy_watches(self):
        d = watchdog_decision(0)
        self.assertEqual(d["action"], "watch")
        self.assertTrue(d["healthy"])
        self.assertEqual(d["backoff_seconds"], 0)

    def test_below_threshold_watches(self):
        self.assertEqual(watchdog_decision(2)["action"], "watch")

    def test_threshold_restarts_with_backoff(self):
        d = watchdog_decision(3, restarts_used=0)
        self.assertEqual(d["action"], "restart")
        self.assertEqual(d["backoff_seconds"], 5)
        d2 = watchdog_decision(5, restarts_used=2)
        self.assertEqual(d2["backoff_seconds"], 20)

    def test_backoff_is_capped(self):
        d = watchdog_decision(9, restarts_used=2, max_restarts=10,
                              base_backoff_seconds=100,
                              max_backoff_seconds=300)
        self.assertEqual(d["backoff_seconds"], 300)

    def test_restarts_exhausted_escalates(self):
        d = watchdog_decision(9, restarts_used=3, max_restarts=3)
        self.assertEqual(d["action"], "escalate")
        self.assertEqual(d["restarts_remaining"], 0)

    def test_receipt_is_deterministic(self):
        self.assertEqual(watchdog_decision(3)["receipt_sha256"],
                         watchdog_decision(3)["receipt_sha256"])

    def test_invalid_input_fails_closed(self):
        for kwargs in ({"consecutive_failures": -1},
                       {"consecutive_failures": 1.5},
                       {"consecutive_failures": True},
                       {"consecutive_failures": 3,
                        "failure_threshold": 0},
                       {"consecutive_failures": 3,
                        "base_backoff_seconds": 0}):
            with self.assertRaises(ValueError):
                watchdog_decision(**kwargs)


class QuotaReadinessTests(unittest.TestCase):
    def test_ready_degraded_exhausted(self):
        out = quota_readiness([
            {"name": "w1", "budget": 100, "used": 10, "reserve": 20},
            {"name": "w2", "budget": 100, "used": 85, "reserve": 20},
            {"name": "w3", "budget": 100, "used": 100, "reserve": 0},
        ])
        self.assertEqual(out["ready"], ["w1"])
        self.assertEqual(out["degraded"], ["w2"])
        self.assertEqual(out["exhausted"], ["w3"])
        self.assertEqual(out["assignable"], ["w1", "w2"])

    def test_usable_before_reserve(self):
        out = quota_readiness(
            [{"name": "w", "budget": 100, "used": 10, "reserve": 20}])
        self.assertEqual(out["workers"][0]["usable_before_reserve"], 70)

    def test_overuse_clamps_remaining(self):
        out = quota_readiness(
            [{"name": "w", "budget": 10, "used": 25}])
        self.assertEqual(out["workers"][0]["remaining"], 0)
        self.assertEqual(out["workers"][0]["status"], "exhausted")

    def test_invalid_input_fails_closed(self):
        bad = [[], [{"name": "", "budget": 1, "used": 0}],
               [{"name": "w", "budget": 0, "used": 0}],
               [{"name": "w", "budget": 10, "used": 0, "reserve": 11}],
               [{"name": "w", "budget": 10, "used": 0},
                {"name": "w", "budget": 10, "used": 0}]]
        for workers in bad:
            with self.assertRaises(ValueError):
                quota_readiness(workers)


class DeliveryReceiptTests(unittest.TestCase):
    def test_build_and_verify(self):
        r = delivery_receipt("M-1", "producer-a", "verifier-b",
                             "approved", [HASH_A, HASH_B])
        out = verify_delivery_receipt(r)
        self.assertTrue(out["valid"])
        self.assertEqual(out["verdict"], "approved")

    def test_tampering_is_detected(self):
        r = delivery_receipt("M-1", "producer-a", "verifier-b",
                             "rejected", [HASH_A])
        r["verdict"] = "approved"
        self.assertFalse(verify_delivery_receipt(r)["valid"])

    def test_producer_cannot_verify_own_work(self):
        with self.assertRaises(ValueError):
            delivery_receipt("M-1", "same", "same", "approved", [HASH_A])

    def test_bad_verdict_and_evidence_rejected(self):
        with self.assertRaises(ValueError):
            delivery_receipt("M-1", "a", "b", "looks-fine", [HASH_A])
        with self.assertRaises(ValueError):
            delivery_receipt("M-1", "a", "b", "approved", ["not-a-hash"])
        with self.assertRaises(ValueError):
            delivery_receipt("M-1", "a", "b", "approved", [])


class SelfUpdateTests(unittest.TestCase):
    def test_newer_signed_matching_is_proposed_not_applied(self):
        d = self_update_check("0.5.1", "0.6.0", HASH_A, HASH_A,
                              signature_present=True)
        self.assertEqual(d["action"], "propose")
        self.assertFalse(d["may_apply"])
        self.assertTrue(d["requires_human_approval"])
        self.assertFalse(d["auto_execute"])

    def test_approval_allows_apply(self):
        d = self_update_check("0.5.1", "0.6.0", HASH_A, HASH_A,
                              signature_present=True, approved=True)
        self.assertTrue(d["may_apply"])

    def test_downgrade_hash_mismatch_unsigned_rejected(self):
        for args in (("0.6.0", "0.5.1", HASH_A, HASH_A, True),
                     ("0.5.1", "0.6.0", HASH_A, HASH_B, True),
                     ("0.5.1", "0.6.0", HASH_A, HASH_A, False)):
            d = self_update_check(*args[:4], signature_present=args[4],
                                  approved=True)
            self.assertEqual(d["action"], "reject")
            self.assertFalse(d["may_apply"])
            self.assertTrue(d["reasons"])

    def test_bad_version_or_hash_fails_closed(self):
        with self.assertRaises(ValueError):
            self_update_check("v1", "0.6.0", HASH_A, HASH_A)
        with self.assertRaises(ValueError):
            self_update_check("0.5.1", "0.6.0", "xyz", HASH_A)


if __name__ == "__main__":
    unittest.main()
