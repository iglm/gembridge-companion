"""Zero-wait delegation protocol (clean-room, tanda 4).

Idea, implemented from scratch for this companion: a host agent hands a
heavy job to a remote worker reached through an authorized channel (an
official provider API, or an MCP client the human connected; never a
consumer web UI operated by automation — see
docs/provider-policy-boundary.md)
through the mission queue and then *stops thinking about it*. While the
worker runs, the host spends no model tokens waiting: a deterministic
watcher (cron, script, human) polls ``workflow_delegate_status``, whose
reply is a few hundred bytes, and only wakes the host when the mission
reaches ``in-verification`` or ``blocked``. The worker must answer with
a compact structured report under a hard byte cap, so the host reads a
small JSON verdict instead of a transcript.

Honesty note: polling *from inside a model session* still costs that
model a tool call. The zero-token property holds when the waiting is
done outside the model (watcher/cron), which is exactly the pattern
this protocol is shaped for. No third-party code is used here; the
companion stays MIT and zero-dependency.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List

DEFAULT_MAX_REPORT_BYTES = 4096
MIN_MAX_REPORT_BYTES = 1024
MAX_MAX_REPORT_BYTES = 16384
MAX_SUMMARY_CHARS = 600
MAX_LIST_ITEMS = 12
MAX_ITEM_CHARS = 300

REPORT_FIELDS = {"outcome", "summary", "diff", "tests", "risks",
                 "next_step", "files_changed", "blocker"}


def _clean_list(value: Any, field: str) -> List[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"report.{field} must be a list of short strings")
    items = [str(x).strip() for x in value if str(x).strip()]
    if len(items) > MAX_LIST_ITEMS:
        raise ValueError(
            f"report.{field} has {len(items)} items; cap is "
            f"{MAX_LIST_ITEMS}. Summarize, do not dump logs.")
    for item in items:
        if len(item) > MAX_ITEM_CHARS:
            raise ValueError(
                f"report.{field} item exceeds {MAX_ITEM_CHARS} chars; "
                "keep each line a headline, evidence lives in files.")
    return items


def clamp_report_cap(value: Any) -> int:
    try:
        cap = int(value) if value is not None else DEFAULT_MAX_REPORT_BYTES
    except (TypeError, ValueError):
        raise ValueError("max_report_bytes must be an integer")
    if not MIN_MAX_REPORT_BYTES <= cap <= MAX_MAX_REPORT_BYTES:
        raise ValueError(
            f"max_report_bytes must be between {MIN_MAX_REPORT_BYTES} and "
            f"{MAX_MAX_REPORT_BYTES}; got {cap}. The cap is the point: "
            "the host reads a verdict, not a transcript.")
    return cap


def build_delegation(*, mission_id: str, batch_id: str, title: str,
                     objective: str, worker: str, verifier: str,
                     host: str = "host", context_refs: List[str] | None = None,
                     constraints: List[str] | None = None,
                     acceptance_checks: List[str] | None = None,
                     max_report_bytes: Any = None,
                     tool_prefix: str = "workflow__",
                     report_path: str = "") -> Dict[str, Any]:
    """Validate a delegation and render the compact dispatch prompt."""
    title, objective = title.strip(), objective.strip()
    worker, verifier, host = worker.strip(), verifier.strip(), host.strip()
    if not title or not objective:
        raise ValueError("delegation requires non-empty title and objective")
    if not worker or not verifier:
        raise ValueError("delegation requires worker and verifier")
    if worker == verifier:
        raise ValueError(
            "worker cannot verify their own delegation; verifier must differ")
    checks = _clean_list(acceptance_checks, "acceptance_checks")
    if not checks:
        raise ValueError(
            "delegation requires acceptance_checks: the verifier needs a "
            "mechanical bar, not the worker's opinion")
    refs = _clean_list(context_refs, "context_refs")
    limits = _clean_list(constraints, "constraints")
    cap = clamp_report_cap(max_report_bytes)
    meta = {"host": host, "worker": worker, "verifier": verifier,
            "context_refs": refs, "constraints": limits,
            "acceptance_checks": checks, "max_report_bytes": cap,
            "report_path": report_path,
            "protocol": "delegate-zero-wait/1"}
    refs_line = "\n".join(f"- {r}" for r in refs) or "- (none; ask, do not invent)"
    limits_line = "\n".join(f"- {c}" for c in limits) or "- none beyond house rules"
    checks_line = "\n".join(f"- {c}" for c in checks)
    prompt = f"""DELEGATED MISSION {mission_id} (batch {batch_id}) — zero-wait protocol.
You are the worker ({worker}). The host ({host}) is not watching this chat and spends no tokens while you work. Verifier is {verifier}, never you.

OBJECTIVE: {objective}
CONTEXT (read these exact refs first; if missing, report blocked, never invent):
{refs_line}
CONSTRAINTS:
{limits_line}
ACCEPTANCE CHECKS (all must pass; evidence, not opinion):
{checks_line}

HOW TO WORK:
1. Claim it: {tool_prefix}workflow_mission_transition mission_id={mission_id} batch_id={batch_id} target_status=in-progress.
2. Do the heavy work in the workspace. Checkpoint before editing. No publishing, sending, spending, deleting or credential work unless the objective says so in writing. Use only access the provider authorized for you: no automating or scraping a consumer web UI, no shared sessions/cookies/keys, no rotating accounts or keys to dodge limits, no evading provider filters. On a provider restriction or HTTP 429, stop and report blocked; never switch identity to keep going.
3. Before reporting, save the FULL report (verdict, evidence, risks, next step) in the workspace at {report_path or "the declared report deliverable path"}; chat-only delivery is rejected by the delivery gate. Then report through {tool_prefix}workflow_delegate_report with mission_id={mission_id}, batch_id={batch_id} and a compact report under {cap} bytes total: outcome (in-verification|blocked), summary (<={MAX_SUMMARY_CHARS} chars), diff[], tests[], risks[], next_step, files_changed[] including the full report path. Headlines only; logs and long evidence stay in workspace files named in files_changed.
4. If blocked, outcome=blocked plus blocker{{reason, unblocked_by, advances_while_blocked[]}}.
5. Never call workflow_mission_complete and never mark done. {verifier} reviews cold against the acceptance checks."""
    return {"meta": meta, "dispatch_prompt": prompt,
            "wait_policy": {
                "host_tokens_while_waiting": 0,
                "how": "Host stops. A deterministic watcher/cron/human polls "
                       "workflow_delegate_status (tiny reply) and wakes the "
                       "host only on in-verification or blocked. Polling "
                       "from inside a model session still costs that model "
                       "a tool call; zero-wait means waiting outside it.",
                "poll_tool": "workflow_delegate_status",
                "wake_on": ["in-verification", "blocked"],
                "max_report_bytes": cap}}


def validate_delegate_report(report: Any, max_report_bytes: int) -> Dict[str, Any]:
    """Enforce the compact-report contract; return normalized report."""
    if not isinstance(report, dict):
        raise ValueError("report must be an object")
    unknown = sorted(set(report) - REPORT_FIELDS)
    if unknown:
        raise ValueError(
            f"unknown report fields {unknown}; allowed: {sorted(REPORT_FIELDS)}")
    raw = json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw) > max_report_bytes:
        raise ValueError(
            f"report is {len(raw)} bytes; cap is {max_report_bytes}. "
            "Summarize harder; evidence lives in workspace files.")
    outcome = str(report.get("outcome") or "in-verification").strip()
    if outcome not in ("in-verification", "blocked"):
        raise ValueError("report.outcome must be in-verification or blocked")
    summary = str(report.get("summary") or "").strip()
    if not summary:
        raise ValueError("report.summary is required")
    if len(summary) > MAX_SUMMARY_CHARS:
        raise ValueError(f"report.summary exceeds {MAX_SUMMARY_CHARS} chars")
    normalized: Dict[str, Any] = {
        "outcome": outcome, "summary": summary,
        "diff": _clean_list(report.get("diff"), "diff"),
        "tests": _clean_list(report.get("tests"), "tests"),
        "risks": _clean_list(report.get("risks"), "risks"),
        "next_step": str(report.get("next_step") or "").strip(),
        "files_changed": _clean_list(report.get("files_changed"),
                                     "files_changed"),
    }
    if outcome == "in-verification":
        for field in ("diff", "tests", "risks"):
            if not normalized[field]:
                raise ValueError(
                    f"report.{field} needs at least one headline entry")
        if not normalized["next_step"]:
            raise ValueError("report.next_step is required")
    else:
        blocker = report.get("blocker")
        if not isinstance(blocker, dict):
            raise ValueError("blocked outcome requires report.blocker object")
        normalized["blocker"] = {
            "reason": str(blocker.get("reason") or "").strip(),
            "unblocked_by": str(blocker.get("unblocked_by") or "").strip(),
            "advances_while_blocked": _clean_list(
                blocker.get("advances_while_blocked"),
                "blocker.advances_while_blocked")}
        if not normalized["blocker"]["reason"] \
                or not normalized["blocker"]["unblocked_by"] \
                or not normalized["blocker"]["advances_while_blocked"]:
            raise ValueError(
                "blocker requires reason, unblocked_by and "
                "advances_while_blocked")
        normalized["next_step"] = normalized["next_step"] or \
            f"Unblock via {normalized['blocker']['unblocked_by']}"
    canonical = json.dumps(normalized, ensure_ascii=False,
                           separators=(",", ":"), sort_keys=True).encode()
    normalized["_bytes"] = len(canonical)
    normalized["_sha256"] = hashlib.sha256(canonical).hexdigest()
    return normalized


def compact_status(mission: Dict[str, Any]) -> Dict[str, Any]:
    """The tiny poll reply: state only, never the full mission/history."""
    params = mission.get("parameters") or {}
    meta = params.get("delegation") or {}
    report = params.get("delegate_report") or {}
    blocker = mission.get("blocker") or {}
    history = mission.get("history") or []
    status = mission.get("status")
    return {
        "mission_id": mission.get("mission_id"),
        "batch_id": mission.get("batch_id"),
        "status": status,
        "worker": meta.get("worker") or mission.get("owner"),
        "verifier": meta.get("verifier"),
        "wake_host": status in ("in-verification", "blocked", "done"),
        "blocked_reason": (str(blocker.get("reason"))[:200]
                           if blocker.get("reason") else None),
        "unblocked_by": blocker.get("unblocked_by"),
        "report_bytes": report.get("bytes"),
        "report_sha256": report.get("sha256"),
        "summary": (str(report.get("summary"))[:MAX_SUMMARY_CHARS]
                    if report.get("summary") else None),
        "updated_at": history[-1].get("timestamp") if history else None,
    }


def review_prompt(mission_id: str, batch_id: str, meta: Dict[str, Any],
                  report: Dict[str, Any]) -> str:
    """Cold-review (goldfish) prompt for the verifier, compact by design."""
    checks = "\n".join(f"- {c}" for c in meta.get("acceptance_checks") or [])
    return f"""COLD REVIEW of delegated mission {mission_id} (batch {batch_id}).
You are {meta.get('verifier')}; the worker was {meta.get('worker')}. You did not produce this and must not trust its summary.
Worker summary: {report.get('summary')}
Files changed: {', '.join(report.get('files_changed') or []) or '(none declared)'}
Acceptance checks to verify against the actual files/evidence:
{checks}
Check each one mechanically, look for missing evidence, invented figures and scope drift. If all pass, complete with workflow_mission_complete and your verifier name; if not, send it back to in-progress or blocked with the exact failing check. Never approve on the summary alone."""
