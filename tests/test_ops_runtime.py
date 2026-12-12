"""Wired ops runtime: sensor, stall detection, persistence, dry-run."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from gembridge_companion.ops_patterns import delivery_receipt
from gembridge_companion.ops_runtime import (
    append_record, list_delivery_receipts, live_quota_readiness,
    observe_missions, parse_clock, persist_delivery_receipt,
    read_records, trailing_unhealthy, watchdog_dry_run)
from gembridge_companion.server import Companion, McpServer

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
HASH_A = "a" * 64


def mission(mid="M1", status="in-progress", age_seconds=60, **extra):
    stamp = (NOW - timedelta(seconds=age_seconds)).isoformat()
    return {"mission_id": mid, "batch_id": "B1", "owner": "w1",
            "status": status, "created_at": stamp, "updated_at": stamp,
            **extra}


class ClockTests(unittest.TestCase):
    def test_injected_clock_is_labelled(self):
        out = parse_clock("2026-12-11T12:00:00Z")
        self.assertEqual(out["clock_source"], "injected")
        self.assertEqual(out["now"], NOW)

    def test_naive_or_bad_clock_fails_closed(self):
        for bad in ("2026-12-11T12:00:00", "not-a-date"):
            with self.assertRaises(ValueError):
                parse_clock(bad)


class StallSensorTests(unittest.TestCase):
    def test_fresh_mission_is_healthy(self):
        out = observe_missions([mission(age_seconds=60)], NOW, 3600)
        self.assertTrue(out["healthy"])
        self.assertEqual(out["stalled"], [])

    def test_stale_mission_is_flagged(self):
        out = observe_missions([mission(age_seconds=7200)], NOW, 3600)
        self.assertFalse(out["healthy"])
        self.assertEqual(out["stalled"], ["M1"])
        self.assertIn("no update", out["missions"][0]["reasons"][0])

    def test_done_never_stalls_by_age(self):
        out = observe_missions(
            [mission(status="done", age_seconds=999999)], NOW, 60)
        self.assertTrue(out["healthy"])

    def test_expired_lease_stalls_immediately(self):
        m = mission(age_seconds=10, claim_lease={
            "expires_at": (NOW - timedelta(seconds=1)).isoformat()})
        out = observe_missions([m], NOW, 3600)
        self.assertEqual(out["stalled"], ["M1"])
        self.assertIn("lease expired", out["missions"][0]["reasons"][0])

    def test_unknown_status_and_bad_timestamp_fail_closed(self):
        out = observe_missions([
            mission("M1", status="mystery"),
            {"mission_id": "M2", "batch_id": "B1", "status": "ready",
             "updated_at": "garbage"},
        ], NOW, 3600)
        self.assertFalse(out["healthy"])
        self.assertEqual(sorted(out["stalled"]), ["M1", "M2"])

    def test_bad_threshold_fails_closed(self):
        for bad in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                observe_missions([], NOW, bad)


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.path = Path(self._td.name) / "records.jsonl"

    def tearDown(self):
        self._td.cleanup()

    def test_hash_chain_roundtrip(self):
        append_record(self.path, "observation", {"healthy": False},
                      NOW.isoformat())
        append_record(self.path, "observation", {"healthy": False},
                      NOW.isoformat())
        records = read_records(self.path)
        self.assertEqual([r["seq"] for r in records], [1, 2])
        self.assertEqual(records[1]["prev_sha256"],
                         records[0]["record_sha256"])
        self.assertEqual(trailing_unhealthy(records), 2)

    def test_trailing_unhealthy_resets_on_healthy(self):
        for healthy in (False, True, False):
            append_record(self.path, "observation",
                          {"healthy": healthy}, NOW.isoformat())
        self.assertEqual(trailing_unhealthy(read_records(self.path)), 1)

    def test_tampered_chain_is_refused(self):
        append_record(self.path, "observation", {"healthy": True},
                      NOW.isoformat())
        text = self.path.read_text().replace('"healthy":true',
                                             '"healthy":false')
        self.path.write_text(text)
        with self.assertRaises(ValueError):
            read_records(self.path)
        with self.assertRaises(ValueError):  # never extend a broken chain
            append_record(self.path, "observation", {"healthy": True},
                          NOW.isoformat())

    def test_corrupt_line_fails_closed(self):
        self.path.write_text("{not json}\n")
        with self.assertRaises(ValueError):
            read_records(self.path)

    def test_persistent_delivery_receipts(self):
        receipt = delivery_receipt("M1", "producer-a", "verifier-b",
                                   "approved", [HASH_A])
        out = persist_delivery_receipt(self.path, receipt, NOW.isoformat())
        self.assertTrue(out["persisted"])
        listed = list_delivery_receipts(self.path, "M1")
        self.assertEqual(listed["count"], 1)
        self.assertTrue(listed["all_valid"])
        self.assertEqual(list_delivery_receipts(self.path, "ZZ")["count"], 0)

    def test_invalid_receipt_is_not_persisted(self):
        receipt = delivery_receipt("M1", "producer-a", "verifier-b",
                                   "approved", [HASH_A])
        receipt["verdict"] = "rejected"  # tamper after hashing
        with self.assertRaises(ValueError):
            persist_delivery_receipt(self.path, receipt, NOW.isoformat())
        self.assertFalse(self.path.exists())


class WatchdogDryRunTests(unittest.TestCase):
    def test_dry_run_never_executes(self):
        out = watchdog_dry_run(healthy=False, prior_unhealthy=2,
                               failure_threshold=3)
        self.assertEqual(out["action"], "restart")
        self.assertTrue(out["would_restart"])
        self.assertFalse(out["executed"])
        self.assertFalse(out["systemd_touched"])
        self.assertEqual(out["mode"], "dry-run")

    def test_healthy_resets_failures(self):
        out = watchdog_dry_run(healthy=True, prior_unhealthy=9)
        self.assertEqual(out["action"], "watch")
        self.assertEqual(out["consecutive_unhealthy_observations"], 0)


class LiveReadinessTests(unittest.TestCase):
    def entries(self, tokens=900, age=60):
        return [{"mission_id": "M1", "tokens": tokens,
                 "timestamp": (NOW - timedelta(seconds=age)).isoformat()}]

    def test_live_usage_is_summed_from_ledger(self):
        out = live_quota_readiness(self.entries() + self.entries(50),
                                   {"M1": 1000}, 100, NOW)
        self.assertEqual(out["source"], "quota-ledger")
        self.assertEqual(out["workers"][0]["used"], 950)
        self.assertEqual(out["degraded"], ["M1"])
        self.assertEqual(out["data_age_seconds"], 60)

    def test_missing_budget_or_empty_ledger_fails_closed(self):
        with self.assertRaises(ValueError):
            live_quota_readiness(self.entries(), {"OTHER": 10}, 0, NOW)
        with self.assertRaises(ValueError):
            live_quota_readiness([], {"M1": 10}, 0, NOW)
        with self.assertRaises(ValueError):
            live_quota_readiness(self.entries(), {}, 0, NOW)

    def test_stale_or_future_data_fails_closed(self):
        with self.assertRaises(ValueError):
            live_quota_readiness(self.entries(age=7200), {"M1": 1000}, 0,
                                 NOW, max_data_age_seconds=3600)
        with self.assertRaises(ValueError):
            live_quota_readiness(self.entries(age=-60), {"M1": 1000}, 0, NOW)

    def test_corrupt_entry_fails_closed(self):
        bad = [{"mission_id": "M1", "tokens": "lots",
                "timestamp": NOW.isoformat()}]
        with self.assertRaises(ValueError):
            live_quota_readiness(bad, {"M1": 1000}, 0, NOW)


class CompanionWiringTests(unittest.TestCase):
    """End-to-end through the MCP tool layer, isolated state dir."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        root = Path(self._td.name)
        self.state = root / "state"
        workspace = root / "ws"
        workspace.mkdir()
        self.server = McpServer(Companion(state_dir=self.state,
                                          workspace=workspace))

    def tearDown(self):
        self._td.cleanup()

    def call(self, name, arguments=None):
        resp = self.server.handle({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}}})
        return resp["result"]

    def payload(self, name, arguments=None):
        result = self.call(name, arguments)
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def test_observe_detects_stall_and_accumulates_dry_run(self):
        self.payload("workflow_mission_create", {
            "mission_id": "M1", "batch_id": "B1", "template": "fix-bug",
            "parameters": {"bug_ref": "#1", "area": "x"},
            "owner": "producer-a"})
        future = (datetime.now(timezone.utc)
                  + timedelta(hours=2)).isoformat()
        args = {"stale_after_seconds": 60, "now_iso": future,
                "persist": True, "failure_threshold": 3}
        first = self.payload("workflow_ops_observe", args)
        self.assertFalse(first["healthy"])
        self.assertEqual(first["stalled"], ["M1"])
        self.assertEqual(first["clock_source"], "injected")
        self.assertTrue(first["persisted"])
        self.assertEqual(first["watchdog"]["action"], "watch")
        self.assertFalse(first["watchdog"]["executed"])
        second = self.payload("workflow_ops_observe", args)
        third = self.payload("workflow_ops_observe", args)
        self.assertEqual(second["watchdog"]
                         ["consecutive_unhealthy_observations"], 2)
        # Third consecutive unhealthy observation: would restart,
        # but dry-run means nothing is executed.
        self.assertEqual(third["watchdog"]["action"], "restart")
        self.assertTrue(third["watchdog"]["would_restart"])
        self.assertFalse(third["watchdog"]["executed"])
        self.assertFalse(third["watchdog"]["systemd_touched"])
        records = read_records(self.state / "ops-observations.jsonl")
        self.assertEqual(len(records), 3)

    def test_observe_without_persist_writes_nothing(self):
        out = self.payload("workflow_ops_observe", {})
        self.assertTrue(out["healthy"])  # empty queue
        self.assertFalse(out["persisted"])
        self.assertFalse((self.state / "ops-observations.jsonl").exists())

    def test_observe_rejects_non_boolean_persist(self):
        result = self.call("workflow_ops_observe", {"persist": "yes"})
        self.assertTrue(result["isError"])

    def test_delivery_receipt_persist_and_list(self):
        built = self.payload("workflow_delivery_receipt", {
            "mission_id": "M1", "producer": "producer-a",
            "verifier": "verifier-b", "verdict": "approved",
            "evidence_sha256": [HASH_A], "persist": True})
        self.assertTrue(built["persisted"])
        listed = self.payload("workflow_delivery_receipt",
                              {"action": "list", "mission_id": "M1"})
        self.assertEqual(listed["count"], 1)
        self.assertTrue(listed["chain_valid"])
        self.assertTrue(listed["all_valid"])

    def test_live_readiness_from_recorded_quota(self):
        self.payload("workflow_quota_invoice", {
            "mission_id": "M1",
            "record": [{"phase": "production", "category": "tool",
                        "tokens": 950, "measured": True}]})
        out = self.payload("workflow_quota_readiness", {
            "budgets": {"M1": 1000}, "reserve_tokens": 100})
        self.assertEqual(out["source"], "quota-ledger")
        # The invoice call itself also records tool quota for M1, so
        # used is at least the 950 recorded explicitly.
        self.assertGreaterEqual(out["workers"][0]["used"], 950)
        self.assertIn(out["workers"][0]["status"],
                      ("degraded", "exhausted"))

    def test_live_readiness_without_ledger_fails_closed(self):
        result = self.call("workflow_quota_readiness",
                           {"budgets": {"M1": 1000}})
        self.assertTrue(result["isError"])

    def test_live_readiness_corrupt_ledger_fails_closed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / "quota-ledger.json").write_text("{corrupt")
        result = self.call("workflow_quota_readiness",
                           {"budgets": {"M1": 1000}})
        self.assertTrue(result["isError"])
        self.assertIn("corrupt", result["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
