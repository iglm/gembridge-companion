"""Operational patterns reimplemented cleanly for the companion.

Four small, pure, stdlib-only decision helpers inspired by patterns
seen in other agent tooling (tunnel watchdog, per-worker quota
readiness, delivery receipts, safe self-update). No third-party code
was copied: every function here is an original, deterministic,
fail-closed implementation written for this repository.

Design rules shared by all four patterns:

* Decision only, never side effects. Nothing here restarts a service,
  spends quota, rotates accounts, downloads code, or executes an
  update. Callers act on the returned decision and record it.
* Fail closed. Ambiguous or invalid input raises ``ValueError``
  instead of being guessed at.
* Every decision that matters carries a SHA-256 receipt over its
  canonical JSON, so it can be logged and re-verified later.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

__all__ = [
    "watchdog_decision",
    "quota_readiness",
    "delivery_receipt",
    "verify_delivery_receipt",
    "self_update_check",
]

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")
_VERDICTS = {"approved", "approved_with_observations", "rejected",
             "fix_before_apply"}


def _receipt(payload: Dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True,
                           separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _non_negative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


# ---------------------------------------------------------------- watchdog

def watchdog_decision(consecutive_failures: int,
                      restarts_used: int = 0,
                      max_restarts: int = 3,
                      base_backoff_seconds: int = 5,
                      max_backoff_seconds: int = 300,
                      failure_threshold: int = 3) -> Dict[str, Any]:
    """Decide what a tunnel/service watchdog should do next.

    Below ``failure_threshold`` consecutive health-check failures the
    service is only watched. At or above it, a restart is advised with
    exponential backoff (base * 2**restarts_used, capped). Once
    ``max_restarts`` restarts have been spent without recovery, the
    decision escalates to a human instead of restart-looping forever.
    The caller performs (or not) the restart; this only decides.
    """
    failures = _non_negative_int(consecutive_failures,
                                 "consecutive_failures")
    used = _non_negative_int(restarts_used, "restarts_used")
    cap_restarts = _non_negative_int(max_restarts, "max_restarts")
    base = _non_negative_int(base_backoff_seconds, "base_backoff_seconds")
    cap = _non_negative_int(max_backoff_seconds, "max_backoff_seconds")
    threshold = _non_negative_int(failure_threshold, "failure_threshold")
    if threshold == 0:
        raise ValueError("failure_threshold must be at least 1")
    if base == 0 or cap < base:
        raise ValueError("require 0 < base_backoff_seconds "
                         "<= max_backoff_seconds")

    if failures < threshold:
        action, backoff = "watch", 0
    elif used >= cap_restarts:
        action, backoff = "escalate", cap
    else:
        action = "restart"
        backoff = min(cap, base * (2 ** used))

    decision: Dict[str, Any] = {
        "action": action,
        "backoff_seconds": backoff,
        "consecutive_failures": failures,
        "restarts_used": used,
        "restarts_remaining": max(0, cap_restarts - used),
        "healthy": failures == 0,
    }
    decision["receipt_sha256"] = _receipt(decision)
    return decision


# ------------------------------------------------------------ quota readiness

def quota_readiness(workers: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-worker quota readiness without any account rotation.

    Each worker is ``{"name", "budget", "used", "reserve"}`` in the
    same unit (tokens, requests, credits). A worker is ``ready`` while
    usage stays below budget minus reserve, ``degraded`` once it eats
    into the reserve, and ``exhausted`` at or beyond budget. The
    summary never suggests rotating accounts or evading a limit: an
    exhausted worker simply stops being assigned work.
    """
    if not isinstance(workers, (list, tuple)) or not workers:
        raise ValueError("workers must be a non-empty list")
    rows: List[Dict[str, Any]] = []
    seen = set()
    for entry in workers:
        if not isinstance(entry, dict):
            raise ValueError("each worker must be an object")
        name = str(entry.get("name") or "").strip()
        if not name or name in seen:
            raise ValueError("worker names must be non-empty and unique")
        seen.add(name)
        budget = _non_negative_int(entry.get("budget"), "budget")
        used = _non_negative_int(entry.get("used"), "used")
        reserve = _non_negative_int(entry.get("reserve", 0), "reserve")
        if budget == 0:
            raise ValueError(f"budget must be positive for {name}")
        if reserve > budget:
            raise ValueError(f"reserve exceeds budget for {name}")
        remaining = budget - used
        if remaining <= 0:
            status = "exhausted"
        elif remaining <= reserve:
            status = "degraded"
        else:
            status = "ready"
        rows.append({
            "name": name, "budget": budget, "used": used,
            "reserve": reserve, "remaining": max(0, remaining),
            "usable_before_reserve": max(0, remaining - reserve),
            "status": status,
            "assignable": status != "exhausted",
        })
    summary: Dict[str, Any] = {
        "workers": rows,
        "ready": [r["name"] for r in rows if r["status"] == "ready"],
        "degraded": [r["name"] for r in rows if r["status"] == "degraded"],
        "exhausted": [r["name"] for r in rows
                      if r["status"] == "exhausted"],
        "assignable": [r["name"] for r in rows if r["assignable"]],
    }
    summary["receipt_sha256"] = _receipt(
        {k: v for k, v in summary.items()})
    return summary


# ------------------------------------------------------------ delivery receipts

def delivery_receipt(mission_id: str, producer: str, verifier: str,
                     verdict: str,
                     evidence_sha256: Sequence[str],
                     notes: str = "") -> Dict[str, Any]:
    """Build a verifiable delivery receipt; producer != verifier.

    The receipt binds mission, producer, verifier, verdict and the
    evidence hashes under one SHA-256 over canonical JSON, so any
    later edit to those fields is detectable with
    :func:`verify_delivery_receipt`.
    """
    mission = str(mission_id or "").strip()
    prod = str(producer or "").strip()
    ver = str(verifier or "").strip()
    if not mission or not prod or not ver:
        raise ValueError("mission_id, producer and verifier are required")
    if prod == ver:
        raise ValueError("producer and verifier must differ")
    verdict_norm = str(verdict or "").strip().lower()
    if verdict_norm not in _VERDICTS:
        raise ValueError(f"verdict must be one of {sorted(_VERDICTS)}")
    if not isinstance(evidence_sha256, (list, tuple)) \
            or not evidence_sha256:
        raise ValueError("evidence_sha256 must be a non-empty list")
    evidence = []
    for item in evidence_sha256:
        digest = str(item or "").strip().lower()
        if not _SHA256_RE.match(digest):
            raise ValueError("each evidence entry must be a SHA-256 hex")
        evidence.append(digest)
    receipt: Dict[str, Any] = {
        "mission_id": mission, "producer": prod, "verifier": ver,
        "verdict": verdict_norm, "evidence_sha256": evidence,
        "notes": str(notes or ""),
    }
    receipt["receipt_sha256"] = _receipt(receipt)
    return receipt


def verify_delivery_receipt(receipt: Dict[str, Any]) -> Dict[str, Any]:
    """Recompute a receipt's hash; report validity, never mutate it."""
    if not isinstance(receipt, dict):
        raise ValueError("receipt must be an object")
    claimed = str(receipt.get("receipt_sha256") or "").strip().lower()
    body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    # Rebuild through the constructor so structural rules (producer !=
    # verifier, verdict vocabulary, evidence format) are re-checked.
    rebuilt = delivery_receipt(
        str(body.get("mission_id") or ""), str(body.get("producer") or ""),
        str(body.get("verifier") or ""), str(body.get("verdict") or ""),
        body.get("evidence_sha256") or [], str(body.get("notes") or ""))
    return {
        "valid": bool(claimed) and claimed == rebuilt["receipt_sha256"],
        "claimed_sha256": claimed or None,
        "computed_sha256": rebuilt["receipt_sha256"],
        "mission_id": rebuilt["mission_id"],
        "verdict": rebuilt["verdict"],
    }


# --------------------------------------------------------------- self-update

def _parse_version(value: Any, name: str) -> Tuple[int, int, int]:
    match = _VERSION_RE.match(str(value or "").strip())
    if not match:
        raise ValueError(f"{name} must look like MAJOR.MINOR.PATCH")
    return (int(match.group(1)), int(match.group(2)),
            int(match.group(3)))


def self_update_check(current_version: str, candidate_version: str,
                      expected_sha256: str, actual_sha256: str,
                      signature_present: bool = False,
                      approved: bool = False) -> Dict[str, Any]:
    """Decide whether a candidate update may even be proposed.

    Safe by construction: this never downloads or executes anything.
    A candidate is only ``propose``d when it is strictly newer, its
    artifact hash matches the expected hash, and a signature is
    present. Even then ``may_apply`` stays false until a human
    approval flag is passed in by the caller. Downgrades, hash
    mismatches and unsigned artifacts are rejected outright.
    """
    current = _parse_version(current_version, "current_version")
    candidate = _parse_version(candidate_version, "candidate_version")
    expected = str(expected_sha256 or "").strip().lower()
    actual = str(actual_sha256 or "").strip().lower()
    if not _SHA256_RE.match(expected) or not _SHA256_RE.match(actual):
        raise ValueError("expected_sha256 and actual_sha256 must be "
                         "SHA-256 hex digests")
    reasons: List[str] = []
    if candidate <= current:
        reasons.append("candidate is not newer than current")
    if expected != actual:
        reasons.append("artifact hash does not match expected hash")
    if not signature_present:
        reasons.append("no signature present")
    propose = not reasons
    decision: Dict[str, Any] = {
        "current_version": ".".join(str(p) for p in current),
        "candidate_version": ".".join(str(p) for p in candidate),
        "action": "propose" if propose else "reject",
        "reasons": reasons,
        "may_apply": bool(propose and approved),
        "requires_human_approval": propose and not approved,
        "auto_execute": False,
    }
    decision["receipt_sha256"] = _receipt(decision)
    return decision
