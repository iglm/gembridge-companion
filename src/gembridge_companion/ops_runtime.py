"""Wired observation runtime for the ops patterns (observation phase).

This module adds the sensor, clock and persistence that the pure
decision helpers in :mod:`ops_patterns` deliberately lacked, while
keeping the actuator out: the watchdog here is dry-run only. Nothing
in this module restarts a service, touches systemd, reads credentials,
or executes downloaded code. It only

* observes live companion state (mission queue, quota ledger),
* detects stalled missions against an explicit clock,
* appends hash-chained records (observations, delivery receipts) to
  JSONL files under the companion state directory, and
* reports what a watchdog *would* do, with ``executed: False``.

Fail-closed rules: corrupt or tampered persisted state raises
``ValueError`` instead of being silently treated as empty; timestamps
must be timezone-aware; unknown mission statuses and unparsable
timestamps are reported as stalled-unknown, never as healthy.
Original code, stdlib only, no third-party code copied.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .mission_queue import file_lock
from .ops_patterns import quota_readiness, verify_delivery_receipt, watchdog_decision

__all__ = [
    "parse_clock",
    "append_record",
    "read_records",
    "observe_missions",
    "trailing_unhealthy",
    "watchdog_dry_run",
    "live_quota_readiness",
    "persist_delivery_receipt",
    "list_delivery_receipts",
]

# Statuses (English MCP names) that can stall. "done" never stalls.
_ACTIVE_STATUSES = {"preparing", "ready", "in-progress", "blocked",
                    "in-verification"}
_KNOWN_STATUSES = _ACTIVE_STATUSES | {"done"}
_GENESIS = "0" * 64


def _canonical(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _sha(payload: Dict[str, Any]) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def parse_clock(now_iso: Optional[str] = None,
                clock: Optional[Callable[[], datetime]] = None) -> Dict[str, Any]:
    """Resolve the observation clock; injected clocks are labelled.

    An explicit ``now_iso`` (replay/tests) or ``clock`` callable wins
    over the system clock so stall detection is reproducible. Naive
    or unparsable timestamps fail closed.
    """
    if now_iso:
        try:
            now = datetime.fromisoformat(str(now_iso).replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"now_iso is not ISO-8601: {now_iso!r}") from None
        source = "injected"
    elif clock is not None:
        now = clock()
        source = "injected"
    else:
        now = datetime.now(timezone.utc)
        source = "system"
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("clock must return a timezone-aware datetime")
    now = now.astimezone(timezone.utc)
    return {"now": now, "now_iso": now.isoformat(), "clock_source": source}


def _parse_ts(value: Any) -> Optional[datetime]:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


# ------------------------------------------------------- hash-chained JSONL

def read_records(path: str | Path) -> List[Dict[str, Any]]:
    """Read and verify a hash-chained JSONL file; tampering raises."""
    target = Path(path)
    if not target.is_file():
        return []
    records: List[Dict[str, Any]] = []
    prev = _GENESIS
    for lineno, line in enumerate(
            target.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            raise ValueError(f"{target.name}:{lineno}: blank record line")
        try:
            record = json.loads(line)
        except ValueError:
            raise ValueError(
                f"{target.name}:{lineno}: corrupt JSON record") from None
        if not isinstance(record, dict):
            raise ValueError(f"{target.name}:{lineno}: record not an object")
        body = {k: v for k, v in record.items() if k != "record_sha256"}
        if record.get("seq") != lineno:
            raise ValueError(f"{target.name}:{lineno}: sequence gap")
        if record.get("prev_sha256") != prev:
            raise ValueError(f"{target.name}:{lineno}: chain break")
        if record.get("record_sha256") != _sha(body):
            raise ValueError(f"{target.name}:{lineno}: record hash mismatch")
        prev = record["record_sha256"]
        records.append(record)
    return records


def append_record(path: str | Path, kind: str, payload: Dict[str, Any],
                  now_iso: str) -> Dict[str, Any]:
    """Append one hash-chained record under lock, fsync before return."""
    if not str(kind or "").strip():
        raise ValueError("record kind is required")
    if not isinstance(payload, dict):
        raise ValueError("record payload must be an object")
    if _parse_ts(now_iso) is None:
        raise ValueError("now_iso must be timezone-aware ISO-8601")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with file_lock(target.parent / f".{target.name}.lock"):
        existing = read_records(target)  # refuse to extend a broken chain
        record: Dict[str, Any] = {
            "seq": len(existing) + 1,
            "kind": str(kind).strip(),
            "recorded_at": now_iso,
            "prev_sha256": (existing[-1]["record_sha256"]
                            if existing else _GENESIS),
            "payload": payload,
        }
        record["record_sha256"] = _sha(record)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(_canonical(record) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    return record


# ------------------------------------------------------------ stall sensor

def observe_missions(missions: Sequence[Dict[str, Any]], now: datetime,
                     stale_after_seconds: int) -> Dict[str, Any]:
    """Classify live missions as fresh/stalled against ``now``.

    Age is measured from the mission's ``updated_at`` (falling back to
    ``created_at``). An expired claim lease stalls an in-progress
    mission immediately. Unparsable timestamps or unknown statuses
    are stalled-unknown: absence of evidence is never health.
    """
    if isinstance(stale_after_seconds, bool) \
            or not isinstance(stale_after_seconds, int) \
            or stale_after_seconds <= 0:
        raise ValueError("stale_after_seconds must be a positive integer")
    rows: List[Dict[str, Any]] = []
    for mission in missions:
        if not isinstance(mission, dict):
            raise ValueError("each mission must be an object")
        status = str(mission.get("status") or "").strip()
        stamp = _parse_ts(mission.get("updated_at")
                          or mission.get("created_at"))
        age = None if stamp is None else int((now - stamp).total_seconds())
        reasons: List[str] = []
        if status not in _KNOWN_STATUSES:
            reasons.append(f"unknown status {status!r}")
        if stamp is None:
            reasons.append("unparsable updated_at/created_at")
        elif age is not None and age < 0:
            reasons.append("timestamp in the future")
        lease = mission.get("claim_lease")
        if status == "in-progress" and isinstance(lease, dict) \
                and lease.get("expires_at"):
            expiry = _parse_ts(lease.get("expires_at"))
            if expiry is None:
                reasons.append("unparsable claim lease expiry")
            elif expiry <= now:
                reasons.append("claim lease expired")
        stalled = bool(reasons) or (
            status in _ACTIVE_STATUSES and age is not None
            and age > stale_after_seconds)
        if stalled and not reasons:
            reasons.append(
                f"no update for {age}s (> {stale_after_seconds}s)")
        rows.append({
            "mission_id": str(mission.get("mission_id") or ""),
            "batch_id": str(mission.get("batch_id") or ""),
            "owner": str(mission.get("owner") or ""),
            "status": status,
            "age_seconds": age,
            "stalled": stalled if status != "done" else bool(reasons),
            "reasons": reasons,
        })
    stalled_rows = [r for r in rows if r["stalled"]]
    summary: Dict[str, Any] = {
        "missions_total": len(rows),
        "active": sum(1 for r in rows if r["status"] in _ACTIVE_STATUSES),
        "stalled": [r["mission_id"] for r in stalled_rows],
        "stalled_count": len(stalled_rows),
        "healthy": not stalled_rows,
        "missions": rows,
    }
    summary["receipt_sha256"] = _sha(
        {k: v for k, v in summary.items()})
    return summary


def trailing_unhealthy(records: Sequence[Dict[str, Any]]) -> int:
    """Consecutive unhealthy observations at the tail of the chain."""
    count = 0
    for record in reversed(list(records)):
        payload = record.get("payload") or {}
        if record.get("kind") == "observation" \
                and payload.get("healthy") is False:
            count += 1
        else:
            break
    return count


def watchdog_dry_run(healthy: bool, prior_unhealthy: int,
                     restarts_used: int = 0, max_restarts: int = 3,
                     base_backoff_seconds: int = 5,
                     max_backoff_seconds: int = 300,
                     failure_threshold: int = 3) -> Dict[str, Any]:
    """Watchdog decision with the actuator deliberately disconnected.

    ``would_restart`` reports intent only; ``executed`` is always
    False and no service manager is contacted. Wiring a real actuator
    is a separate, human-approved step outside this phase.
    """
    failures = 0 if healthy else prior_unhealthy + 1
    decision = watchdog_decision(
        failures, restarts_used=restarts_used, max_restarts=max_restarts,
        base_backoff_seconds=base_backoff_seconds,
        max_backoff_seconds=max_backoff_seconds,
        failure_threshold=failure_threshold)
    return {
        **decision,
        "mode": "dry-run",
        "executed": False,
        "would_restart": decision["action"] == "restart",
        "actuator": "none-dry-run",
        "systemd_touched": False,
        "consecutive_unhealthy_observations": failures,
    }


# ------------------------------------------------------- live quota readiness

def live_quota_readiness(entries: Sequence[Dict[str, Any]],
                         budgets: Dict[str, Any], reserve: int,
                         now: datetime,
                         max_data_age_seconds: Optional[int] = None
                         ) -> Dict[str, Any]:
    """Readiness from persisted quota-ledger entries, not caller claims.

    Usage is summed per ``mission_id`` from the ledger; budgets come
    from the operator-supplied ``budgets`` map. A mission with usage
    but no budget, corrupt entries, future timestamps, or data older
    than ``max_data_age_seconds`` all fail closed.
    """
    if not entries:
        raise ValueError("quota ledger is empty; no live data to classify")
    if not isinstance(budgets, dict) or not budgets:
        raise ValueError("budgets map {mission_id: budget} is required "
                         "for live readiness")
    used: Dict[str, int] = {}
    latest: Optional[datetime] = None
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("quota ledger entry is not an object")
        mission_id = str(entry.get("mission_id") or "").strip()
        tokens = entry.get("tokens")
        if not mission_id or isinstance(tokens, bool) \
                or not isinstance(tokens, int) or tokens < 0:
            raise ValueError("quota ledger entry lacks mission_id/tokens")
        stamp = _parse_ts(entry.get("timestamp"))
        if stamp is None:
            raise ValueError("quota ledger entry has unparsable timestamp")
        if stamp > now:
            raise ValueError("quota ledger entry timestamp in the future")
        latest = stamp if latest is None or stamp > latest else latest
        used[mission_id] = used.get(mission_id, 0) + tokens
    missing = sorted(set(used) - set(budgets))
    if missing:
        raise ValueError(f"no budget configured for missions: {missing}")
    workers = [{"name": name, "budget": budgets[name],
                "used": used.get(name, 0), "reserve": reserve}
               for name in sorted(budgets)]
    result = quota_readiness(workers)
    data_age = int((now - latest).total_seconds()) if latest else None
    if max_data_age_seconds is not None:
        if isinstance(max_data_age_seconds, bool) \
                or not isinstance(max_data_age_seconds, int) \
                or max_data_age_seconds <= 0:
            raise ValueError("max_data_age_seconds must be positive")
        if data_age is not None and data_age > max_data_age_seconds:
            raise ValueError(
                f"quota data is {data_age}s old "
                f"(> {max_data_age_seconds}s); refusing stale readiness")
    result.update({
        "source": "quota-ledger",
        "entries": len(entries),
        "data_age_seconds": data_age,
        "latest_entry_at": latest.isoformat() if latest else None,
    })
    return result


# ------------------------------------------------------ persistent receipts

def persist_delivery_receipt(path: str | Path, receipt: Dict[str, Any],
                             now_iso: str) -> Dict[str, Any]:
    """Verify then append a delivery receipt to the hash chain."""
    check = verify_delivery_receipt(receipt)
    if not check["valid"]:
        raise ValueError("refusing to persist an invalid delivery receipt")
    record = append_record(path, "delivery_receipt", receipt, now_iso)
    return {"persisted": True, "seq": record["seq"],
            "record_sha256": record["record_sha256"],
            "receipt_sha256": receipt["receipt_sha256"]}


def list_delivery_receipts(path: str | Path,
                           mission_id: str = "") -> Dict[str, Any]:
    """List persisted receipts, re-verifying chain and each receipt."""
    records = [r for r in read_records(path)
               if r.get("kind") == "delivery_receipt"]
    rows = []
    for record in records:
        receipt = record.get("payload") or {}
        if mission_id and receipt.get("mission_id") != mission_id:
            continue
        rows.append({
            "seq": record["seq"],
            "recorded_at": record["recorded_at"],
            "record_sha256": record["record_sha256"],
            "receipt": receipt,
            "valid": verify_delivery_receipt(receipt)["valid"],
        })
    return {"receipts": rows, "count": len(rows),
            "chain_valid": True,
            "all_valid": all(r["valid"] for r in rows)}
