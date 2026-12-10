"""Quota-saving P0: invoice, phase tool profiles, receipts, dossier, preflight.

Deterministic, zero dependencies. Token counts are estimates (chars/4)
unless the caller records measured tokens; the invoice labels which.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List

PHASE_PROFILES: Dict[str, List[str]] = {
    "claim": ["workflow_mission_next", "workflow_mission_list",
              "workflow_mission_dossier", "workflow_mission_preflight",
              "workflow_tool_profile", "workflow_session_disposable"],
    "production": ["workflow_mission_dossier", "workflow_mission_heartbeat",
                   "workflow_context_select", "workflow_csv_profile",
                   "workflow_claims_validate", "workflow_privacy_guard",
                   "workflow_attachment_manifest",
                   "workflow_mission_submit_verification",
                   "workflow_quota_invoice", "workflow_receipt",
                   "workflow_delta_read", "workflow_retrieval_index"],
    "verification": ["workflow_verification_pack", "workflow_mission_dossier",
                     "workflow_verification_claim",
                     "workflow_verification_sweep",
                     "workflow_evidence_pack", "workflow_claims_validate",
                     "workflow_mission_transition",
                     "workflow_mission_complete", "workflow_receipt",
                     "workflow_quota_invoice",
                     "workflow_verify_incremental", "workflow_delta_read"],
    "delegate": ["workflow_delegate_status", "workflow_delegate_report",
                 "workflow_receipt", "workflow_route_phase"],
    "admin": [],  # empty = all tools
}

STATUS_TO_PHASE = {
    "ready": "claim", "preparing": "claim", "in-progress": "production",
    "blocked": "production", "in-verification": "verification",
    "done": "admin",
}


def estimate_tokens(value: Any) -> int:
    text = value if isinstance(value, str) else json.dumps(
        value, ensure_ascii=False, sort_keys=True, default=str)
    return max(1, (len(text) + 3) // 4)


def schema_tokens(tool: Dict[str, Any]) -> int:
    return estimate_tokens({"name": tool["name"],
                            "description": tool["description"],
                            "inputSchema": tool["inputSchema"]})


def tool_profile(tools: List[Dict[str, Any]], phase: str) -> Dict[str, Any]:
    phase = (phase or "admin").strip().lower()
    if phase not in PHASE_PROFILES:
        raise ValueError(
            f"unknown phase {phase!r}; phases: {sorted(PHASE_PROFILES)}")
    names = PHASE_PROFILES[phase]
    selected = tools if not names else [t for t in tools if t["name"] in names]
    missing = [n for n in names if n not in {t["name"] for t in tools}]
    total = sum(schema_tokens(t) for t in tools)
    phase_total = sum(schema_tokens(t) for t in selected)
    return {
        "phase": phase,
        "tools": [{"name": t["name"], "schema_tokens_est": schema_tokens(t)}
                  for t in selected],
        "tool_count": len(selected),
        "schema_tokens_est": phase_total,
        "all_tools_schema_tokens_est": total,
        "saved_tokens_est_per_round": total - phase_total,
        "saved_percent_est": round(100 * (total - phase_total) / total, 1)
        if total else 0,
        "missing_from_registry": missing,
        "note": "estimates are chars/4; measure real savings on the invoice",
    }


def receipt(payload: Any, max_items: int = 5,
            detail_path: str = "") -> Dict[str, Any]:
    """Compact receipt: verdict, counts, first failures, hash, detail path."""
    max_items = min(max(int(max_items or 5), 1), 50)
    failures: List[Any] = []
    counts: Dict[str, int] = {}
    verdict = "ok"
    if isinstance(payload, dict):
        for key in ("errors", "issues", "findings", "failures"):
            value = payload.get(key)
            if isinstance(value, list):
                counts[key] = len(value)
                failures.extend(value[:max_items])
        for key, value in payload.items():
            if isinstance(value, list):
                counts.setdefault(key, len(value))
        if payload.get("ok") is False or payload.get("valid") is False \
                or payload.get("clean") is False or failures:
            verdict = "attention"
        if payload.get("verdict"):
            verdict = str(payload["verdict"])
    elif isinstance(payload, list):
        counts["items"] = len(payload)
    digest = hashlib.sha256(json.dumps(
        payload, ensure_ascii=False, sort_keys=True,
        default=str).encode()).hexdigest()
    return {"verdict": verdict, "counts": counts,
            "first_failures": failures[:max_items],
            "sha256": digest, "detail_path": detail_path or None,
            "receipt_tokens_est": estimate_tokens(
                {"verdict": verdict, "counts": counts,
                 "first_failures": failures[:max_items]}),
            "payload_tokens_est": estimate_tokens(payload)}


def invoice_summary(entries: Iterable[Dict[str, Any]],
                    budget_tokens: int = 0,
                    verified_deliverables: int = 0) -> Dict[str, Any]:
    by_phase: Dict[str, int] = {}
    by_category: Dict[str, int] = {}
    total = measured = 0
    rows = list(entries)
    for entry in rows:
        tokens = int(entry.get("tokens") or 0)
        total += tokens
        if entry.get("measured"):
            measured += tokens
        by_phase[str(entry.get("phase") or "unknown")] = \
            by_phase.get(str(entry.get("phase") or "unknown"), 0) + tokens
        by_category[str(entry.get("category") or "unknown")] = \
            by_category.get(str(entry.get("category") or "unknown"), 0) + tokens
    budget = int(budget_tokens or 0)
    return {
        "entries": len(rows), "total_tokens": total,
        "measured_tokens": measured,
        "estimated_tokens": total - measured,
        "by_phase": by_phase, "by_category": by_category,
        "budget_tokens": budget or None,
        "budget_used_percent": round(100 * total / budget, 1) if budget else None,
        "alert_80_percent": bool(budget and total >= 0.8 * budget),
        "over_budget": bool(budget and total > budget),
        "cost_per_verified_deliverable": (
            round(total / verified_deliverables, 1)
            if verified_deliverables else None),
    }
