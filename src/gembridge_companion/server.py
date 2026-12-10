"""Standalone stdio MCP server: mission queue + blocker inbox + context tools.

Zero third-party dependencies (Python 3.11+ stdlib only). Speaks MCP over
stdio with newline-delimited JSON-RPC 2.0, so it can be attached to
GemBridge's Local MCP Hub (or any other MCP client) as an independent
companion server. It does not modify or depend on GemBridge itself.

State: the mission queue is persisted as JSON under a state directory
(--state-dir, $GEMBRIDGE_COMPANION_HOME, default ~/.gembridge-companion).
Context/checkpoint/CSV tools are confined to a workspace root
(--workspace, $GEMBRIDGE_COMPANION_WORKSPACE, default: current directory).
No secrets are read, stored, or required.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from . import __version__
from .blocker_inbox import build_blocker_inbox, render_blocker_inbox_markdown
from .context_tools import (build_resume_cards, create_checkpoint,
                            diff_checkpoint, opening_brief_text, profile_csv,
                            render_selection_markdown, rollback,
                            select_context)
from .mission_queue import BatchQueue, MissionItem, MissionStatus
from .batch_tools import claims_validate, evidence_pack, prompt_render
from .quality_tools import claim_ledger_audit, csv_schema_validate, privacy_guard
from .inspector_tools import decimal_locale_guard, doi_syntax_check, link_integrity_check
from .delegate_tools import (build_delegation, compact_status, review_prompt,
                             validate_delegate_report)
from .mission_queue.templates_generic import get_generic_templates, list_templates

# English status names exposed over MCP <-> internal state-machine values.
STATUS_EN_TO_INTERNAL = {
    "preparing": MissionStatus.EN_PREPARACION,
    "ready": MissionStatus.LISTA,
    "in-progress": MissionStatus.EN_CURSO,
    "blocked": MissionStatus.BLOQUEADA,
    "in-verification": MissionStatus.EN_VERIFICACION,
    "done": MissionStatus.TERMINADA,
}
STATUS_INTERNAL_TO_EN = {v.value: k for k, v in STATUS_EN_TO_INTERNAL.items()}
# Accept internal values too, for snapshots produced by other tooling.
for _st in MissionStatus:
    STATUS_EN_TO_INTERNAL.setdefault(_st.value, _st)


def _mission_dict(mission: MissionItem) -> Dict[str, Any]:
    data = mission.to_dict()
    data["status"] = STATUS_INTERNAL_TO_EN.get(data["status"], data["status"])
    return data


class Companion:
    """Tool implementations, transport-independent (unit-testable)."""

    def __init__(self, state_dir: str | Path, workspace: str | Path):
        self.state_dir = Path(state_dir).expanduser()
        self.workspace = Path(workspace).expanduser().resolve()
        self.queue_path = self.state_dir / "queue.json"

    # -- persistence -----------------------------------------------------
    def _load_queue(self) -> BatchQueue:
        if self.queue_path.is_file():
            return BatchQueue.load_json(self.queue_path)
        return BatchQueue(queue_id="companion", domain="generic")

    def _save_queue(self, queue: BatchQueue) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        queue.save_json(self.queue_path)

    def _workspace_path(self, raw: Optional[str]) -> Path:
        """Resolve a caller-supplied path inside the workspace root."""
        candidate = Path(raw).expanduser() if raw else self.workspace
        if not candidate.is_absolute():
            candidate = self.workspace / candidate
        candidate = candidate.resolve()
        if candidate != self.workspace and self.workspace not in candidate.parents:
            raise ValueError(f"path escapes workspace: {raw!r}")
        return candidate

    # -- mission queue ---------------------------------------------------
    def workflow_mission_templates(self, args: Dict[str, Any]) -> Dict[str, Any]:
        templates = get_generic_templates()
        return {"templates": [
            {"name": name, "template_id": t.template_id, "title": t.title,
             "objective_template": t.objective_template,
             "required_params": t.required_params,
             "verification_checks": t.verification_checks,
             "default_owner": t.default_owner}
            for name, t in sorted(templates.items())]}

    def workflow_mission_create(self, args: Dict[str, Any]) -> Dict[str, Any]:
        queue = self._load_queue()
        batch_id = str(args.get("batch_id") or "default")
        mission_id = str(args["mission_id"])
        owner = args.get("owner")
        template_name = args.get("template")
        if template_name:
            templates = get_generic_templates()
            if template_name not in templates:
                raise ValueError(
                    f"unknown template {template_name!r}; "
                    f"available: {list_templates()}")
            mission = templates[template_name].instantiate(
                mission_id=mission_id, batch_id=batch_id,
                parameters=dict(args.get("parameters") or {}),
                owner=owner, status=MissionStatus.LISTA)
        else:
            mission = MissionItem(
                mission_id=mission_id, batch_id=batch_id,
                template_id=str(args.get("template_id") or "manual"),
                title=str(args["title"]), objective=str(args["objective"]),
                parameters=dict(args.get("parameters") or {}),
                status=MissionStatus.LISTA,
                owner=str(owner or "producer"),
                verification_checks=list(args.get("verification_checks") or []))
        queue.add_mission(mission)
        self._save_queue(queue)
        return {"mission": _mission_dict(mission)}

    def workflow_mission_list(self, args: Dict[str, Any]) -> Dict[str, Any]:
        queue = self._load_queue()
        batch_id = args.get("batch_id")
        status = args.get("status")
        wanted = None
        if status:
            if status not in STATUS_EN_TO_INTERNAL:
                raise ValueError(f"unknown status {status!r}")
            wanted = STATUS_EN_TO_INTERNAL[status]
        missions = []
        for b_id, items in sorted(queue.batches.items()):
            if batch_id and b_id != batch_id:
                continue
            for m in items:
                if wanted is None or m.status == wanted:
                    missions.append(_mission_dict(m))
        summaries = {b: queue.batch_summary(b) for b in sorted(queue.batches)
                     if not batch_id or b == batch_id}
        for summary in summaries.values():
            summary["status_counts"] = {
                STATUS_INTERNAL_TO_EN.get(k, k): v
                for k, v in summary["status_counts"].items()}
        return {"missions": missions, "batches": summaries}

    def workflow_mission_next(self, args: Dict[str, Any]) -> Dict[str, Any]:
        queue = self._load_queue()
        batch_id = args.get("batch_id")
        for b_id in sorted(queue.batches):
            if batch_id and b_id != batch_id:
                continue
            for m in queue.batches[b_id]:
                if m.status == MissionStatus.LISTA:
                    if args.get("claim"):
                        queue.transition(b_id, m.mission_id,
                                         MissionStatus.EN_CURSO)
                        self._save_queue(queue)
                    return {"mission": _mission_dict(m)}
        return {"mission": None,
                "note": "No ready mission. Create one or unblock a blocked one."}

    def _transition(self, args: Dict[str, Any],
                    target: MissionStatus) -> Dict[str, Any]:
        queue = self._load_queue()
        batch_id = str(args.get("batch_id") or "default")
        mission_id = str(args["mission_id"])
        mission = queue.get_mission(batch_id, mission_id)
        if target == MissionStatus.TERMINADA:
            verifier = str(args.get("verifier") or args.get("actor") or "").strip()
            if not verifier:
                raise ValueError(
                    "Completing a mission requires 'verifier': the producer "
                    "cannot approve their own work.")
            if verifier == mission.owner:
                raise ValueError(
                    f"Producer '{mission.owner}' cannot verify their own "
                    "mission; a different verifier is required.")
            ok, errors = queue.verify_mission(batch_id, mission_id)
            if not ok:
                raise ValueError(f"Mechanical verification failed: {errors}")
        queue.transition(batch_id, mission_id, target,
                         blocker_data=args.get("blocker"),
                         result_data=args.get("result"))
        self._save_queue(queue)
        return {"mission": _mission_dict(mission)}

    def workflow_mission_transition(self, args: Dict[str, Any]) -> Dict[str, Any]:
        target_name = str(args["target_status"])
        if target_name not in STATUS_EN_TO_INTERNAL:
            raise ValueError(
                f"unknown target_status {target_name!r}; use one of "
                f"{sorted(set(STATUS_INTERNAL_TO_EN.values()))}")
        return self._transition(args, STATUS_EN_TO_INTERNAL[target_name])

    def workflow_mission_submit_verification(
            self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Move in-progress -> in-verification; structured evidence required."""
        if not args.get("result"):
            raise ValueError(
                "Submitting for verification requires 'result' with diff, "
                "tests, risks and next_step (evidence is mandatory).")
        return self._transition(args, MissionStatus.EN_VERIFICACION)

    def workflow_mission_complete(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Move in-verification -> done; verifier must differ from producer."""
        return self._transition(args, MissionStatus.TERMINADA)

    # -- blocker inbox / session resume ----------------------------------
    def workflow_blocker_inbox(self, args: Dict[str, Any]) -> Dict[str, Any]:
        inbox = build_blocker_inbox(self._load_queue())
        if args.get("format") == "markdown":
            return {"markdown": render_blocker_inbox_markdown(inbox),
                    "blocked_total": inbox["blocked_total"]}
        return inbox

    def workflow_session_resume(self, args: Dict[str, Any]) -> Dict[str, Any]:
        memory = args.get("memory_json")
        memory_path = str(self._workspace_path(memory)) if memory else None
        queue_path = str(self.queue_path) if self.queue_path.is_file() else None
        resume = build_resume_cards(queue_path, memory_path)
        resume["opening_brief"] = opening_brief_text(resume)
        # Present statuses in English.
        resume["by_status"] = {STATUS_INTERNAL_TO_EN.get(k, k): v
                               for k, v in resume["by_status"].items()}
        return resume

    # -- context tools ----------------------------------------------------
    def workflow_context_select(self, args: Dict[str, Any]) -> Dict[str, Any]:
        root = self._workspace_path(args.get("root"))
        selection = select_context(
            root, query=str(args.get("query") or ""),
            token_budget=int(args.get("token_budget") or 8000),
            pinned=list(args.get("pinned") or []))
        if args.get("format") == "markdown":
            selection["markdown"] = render_selection_markdown(selection)
        return selection

    def workflow_checkpoint_create(self, args: Dict[str, Any]) -> Dict[str, Any]:
        root = self._workspace_path(args.get("root"))
        return create_checkpoint(root, list(args["paths"]),
                                 label=str(args.get("label") or ""))

    def workflow_checkpoint_diff(self, args: Dict[str, Any]) -> Dict[str, Any]:
        root = self._workspace_path(args.get("root"))
        return {"diff": diff_checkpoint(root, str(args["checkpoint_id"]))}

    def workflow_checkpoint_rollback(self, args: Dict[str, Any]) -> Dict[str, Any]:
        root = self._workspace_path(args.get("root"))
        return rollback(root, str(args["checkpoint_id"]),
                        list(args["paths"]) if args.get("paths") else None)

    def workflow_csv_profile(self, args: Dict[str, Any]) -> Dict[str, Any]:
        path = self._workspace_path(str(args["path"]))
        return profile_csv(path, sample_rows=int(args.get("sample_rows") or 3))

    # -- read-only quality gates (tanda 1) --------------------------------
    def workflow_privacy_guard(self, args: Dict[str, Any]) -> Dict[str, Any]:
        paths = [self._workspace_path(str(p)) for p in (args.get("paths") or ["."])]
        return privacy_guard(paths, list(args.get("denylist") or []))

    def workflow_csv_schema_validate(self, args: Dict[str, Any]) -> Dict[str, Any]:
        path = self._workspace_path(str(args["path"]))
        return csv_schema_validate(
            path, list(args.get("required_columns") or []),
            list(args.get("numeric_columns") or []),
            args.get("status_column"), args.get("source_column"))

    def workflow_claim_ledger_audit(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return claim_ledger_audit(self._workspace_path(str(args["path"])),
                                  self._workspace_path(str(args["ledger_path"])))

    # -- batch tools: claims, evidence, prompt (tanda 2) ------------------
    def workflow_claims_validate(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return claims_validate(self._workspace_path(str(args["path"])))

    def workflow_evidence_pack(self, args: Dict[str, Any]) -> Dict[str, Any]:
        paths = [self._workspace_path(str(x)) for x in (args.get("paths") or [])]
        return evidence_pack(paths, str(args.get("mission_id") or ""))

    def workflow_prompt_render(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return prompt_render(
            [t["name"] for t in TOOLS], str(args["chapter_path"]),
            str(args.get("book_title") or ""), str(args.get("chapter_title") or ""),
            str(args.get("verifier") or "verifier"),
            str(args.get("output_dir") or "mision-tanda"),
            str(args.get("author") or ""),
            str(args.get("tool_prefix") or "workflow__"))

    # -- inspector tools (tanda 3, read-only) ----------------------------
    def workflow_link_integrity_check(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return link_integrity_check(
            [self._workspace_path(str(x)) for x in (args.get("paths") or [])])

    def workflow_doi_syntax_check(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return doi_syntax_check(
            [self._workspace_path(str(x)) for x in (args.get("paths") or [])])

    def workflow_decimal_locale_guard(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return decimal_locale_guard(
            [self._workspace_path(str(x)) for x in (args.get("paths") or [])])

    # -- zero-wait delegation (tanda 4, clean-room) -----------------------
    def _find_mission(self, queue: BatchQueue, mission_id: str,
                      batch_id: Optional[str]) -> tuple[str, MissionItem]:
        batches = [batch_id] if batch_id else sorted(queue.batches)
        for b_id in batches:
            for m in queue.batches.get(b_id, []):
                if m.mission_id == mission_id:
                    return b_id, m
        raise KeyError(f"mission {mission_id!r} not found"
                       + (f" in batch {batch_id!r}" if batch_id else ""))

    def workflow_delegate_prepare(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Create a delegated mission + compact dispatch prompt.

        The host then stops: a watcher polls workflow_delegate_status
        outside any model session, so waiting costs the host zero tokens.
        """
        batch_id = str(args.get("batch_id") or "delegated")
        mission_id = str(args["mission_id"])
        built = build_delegation(
            mission_id=mission_id, batch_id=batch_id,
            title=str(args.get("title") or ""),
            objective=str(args.get("objective") or ""),
            worker=str(args.get("worker") or ""),
            verifier=str(args.get("verifier") or ""),
            host=str(args.get("host") or "host"),
            context_refs=list(args.get("context_refs") or []),
            constraints=list(args.get("constraints") or []),
            acceptance_checks=list(args.get("acceptance_checks") or []),
            max_report_bytes=args.get("max_report_bytes"),
            tool_prefix=str(args.get("tool_prefix") or "workflow__"))
        queue = self._load_queue()
        mission = MissionItem(
            mission_id=mission_id, batch_id=batch_id,
            template_id="delegate-zero-wait",
            title=str(args["title"]), objective=str(args["objective"]),
            parameters={"delegation": built["meta"]},
            status=MissionStatus.LISTA, owner=built["meta"]["worker"],
            verification_checks=built["meta"]["acceptance_checks"])
        queue.add_mission(mission)
        self._save_queue(queue)
        return {"mission_id": mission_id, "batch_id": batch_id,
                "status": "ready", "worker": built["meta"]["worker"],
                "verifier": built["meta"]["verifier"],
                "dispatch_prompt": built["dispatch_prompt"],
                "wait_policy": built["wait_policy"]}

    def workflow_delegate_status(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Tiny poll reply for a watcher; never dumps mission/history."""
        queue = self._load_queue()
        _, mission = self._find_mission(
            queue, str(args["mission_id"]),
            str(args["batch_id"]) if args.get("batch_id") else None)
        return compact_status(_mission_dict(mission))

    def workflow_delegate_report(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Accept the worker's compact report; move to verification/blocked."""
        queue = self._load_queue()
        batch_id, mission = self._find_mission(
            queue, str(args["mission_id"]),
            str(args["batch_id"]) if args.get("batch_id") else None)
        meta = (mission.parameters or {}).get("delegation")
        if not meta:
            raise ValueError(
                "mission was not created by workflow_delegate_prepare; "
                "use workflow_mission_submit_verification instead")
        report = validate_delegate_report(
            args.get("report"), int(meta["max_report_bytes"]))
        if mission.status == MissionStatus.LISTA:
            queue.transition(batch_id, mission.mission_id,
                             MissionStatus.EN_CURSO)
        if mission.status != MissionStatus.EN_CURSO:
            raise ValueError(
                f"delegate report requires ready/in-progress mission; "
                f"current status is {_mission_dict(mission)['status']}")
        mission.parameters["delegate_report"] = {
            "bytes": report["_bytes"], "sha256": report["_sha256"],
            "summary": report["summary"],
            "files_changed": report["files_changed"]}
        if report["outcome"] == "blocked":
            queue.transition(batch_id, mission.mission_id,
                             MissionStatus.BLOQUEADA,
                             blocker_data=report["blocker"])
            self._save_queue(queue)
            return {**compact_status(_mission_dict(mission)),
                    "accepted": True}
        queue.transition(
            batch_id, mission.mission_id, MissionStatus.EN_VERIFICACION,
            result_data={"diff": report["diff"], "tests": report["tests"],
                         "risks": report["risks"],
                         "next_step": report["next_step"]})
        self._save_queue(queue)
        return {**compact_status(_mission_dict(mission)), "accepted": True,
                "review_prompt": review_prompt(
                    mission.mission_id, batch_id, meta, report)}


def _schema(properties: Dict[str, Any], required: Optional[list] = None) -> Dict[str, Any]:
    return {"type": "object", "properties": properties,
            "required": required or [], "additionalProperties": False}


_STR = {"type": "string"}
_STR_LIST = {"type": "array", "items": {"type": "string"}}
_RESULT = {"type": "object", "description":
           "Structured evidence: diff[], tests[], risks[], next_step",
           "properties": {"diff": _STR_LIST, "tests": _STR_LIST,
                          "risks": _STR_LIST, "next_step": _STR},
           "required": ["diff", "tests", "risks", "next_step"]}
_BLOCKER = {"type": "object", "description":
            "Coded blocker: reason, unblocked_by, advances_while_blocked[]",
            "properties": {"reason": _STR, "unblocked_by": _STR,
                           "advances_while_blocked": _STR_LIST},
            "required": ["reason", "unblocked_by", "advances_while_blocked"]}

TOOLS: list[Dict[str, Any]] = [
    {"name": "workflow_mission_templates", "readOnly": True,
     "description": "List generic mission templates (refactor, review, bugfix, migration, onboarding, release) with required parameters and verification checks.",
     "inputSchema": _schema({})},
    {"name": "workflow_mission_create", "readOnly": False,
     "description": "Create a mission in 'ready' status, either from a generic template (template + parameters) or manually (title + objective). Owner is the producer.",
     "inputSchema": _schema({
         "mission_id": _STR, "batch_id": _STR, "template": _STR,
         "parameters": {"type": "object"}, "title": _STR, "objective": _STR,
         "owner": _STR, "verification_checks": _STR_LIST}, ["mission_id"])},
    {"name": "workflow_mission_list", "readOnly": True,
     "description": "List missions (optionally filtered by batch_id/status) with per-batch status counts and mechanical-verification issues.",
     "inputSchema": _schema({"batch_id": _STR, "status": _STR})},
    {"name": "workflow_mission_next", "readOnly": False,
     "description": "Return the next 'ready' mission; with claim=true also move it to 'in-progress'.",
     "inputSchema": _schema({"batch_id": _STR,
                             "claim": {"type": "boolean"}})},
    {"name": "workflow_mission_transition", "readOnly": False,
     "description": "Apply a state-machine transition (preparing/ready/in-progress/blocked/in-verification/done). Illegal transitions are rejected. 'blocked' requires a coded blocker; 'in-verification' requires structured evidence; 'done' requires a verifier different from the producer.",
     "inputSchema": _schema({
         "mission_id": _STR, "batch_id": _STR, "target_status": _STR,
         "blocker": _BLOCKER, "result": _RESULT, "verifier": _STR},
         ["mission_id", "target_status"])},
    {"name": "workflow_mission_submit_verification", "readOnly": False,
     "description": "Submit an in-progress mission for verification. Structured evidence (result.diff/tests/risks/next_step) is mandatory.",
     "inputSchema": _schema({"mission_id": _STR, "batch_id": _STR,
                             "result": _RESULT}, ["mission_id", "result"])},
    {"name": "workflow_mission_complete", "readOnly": False,
     "description": "Mark an in-verification mission done. Requires 'verifier' different from the mission owner (producer cannot self-approve) and passing mechanical verification.",
     "inputSchema": _schema({"mission_id": _STR, "batch_id": _STR,
                             "verifier": _STR}, ["mission_id", "verifier"])},
    {"name": "workflow_blocker_inbox", "readOnly": True,
     "description": "All blocked missions in one inbox, oldest first, with owner, who unblocks, and what still advances. format='markdown' for a readable brief.",
     "inputSchema": _schema({"format": _STR})},
    {"name": "workflow_session_resume", "readOnly": True,
     "description": "Session-resume cards + opening brief from the persisted queue (and an optional memory JSON inside the workspace).",
     "inputSchema": _schema({"memory_json": _STR})},
    {"name": "workflow_context_select", "readOnly": True,
     "description": "Select workspace files relevant to a query within an estimated token budget; secret-looking files are skipped.",
     "inputSchema": _schema({"root": _STR, "query": _STR,
                             "token_budget": {"type": "integer"},
                             "pinned": _STR_LIST, "format": _STR})},
    {"name": "workflow_checkpoint_create", "readOnly": False,
     "description": "Snapshot workspace files (sha256 manifest) before editing, for later diff/rollback.",
     "inputSchema": _schema({"root": _STR, "paths": _STR_LIST,
                             "label": _STR}, ["paths"])},
    {"name": "workflow_checkpoint_diff", "readOnly": True,
     "description": "Unified diff between a checkpoint and the current workspace files.",
     "inputSchema": _schema({"root": _STR, "checkpoint_id": _STR},
                            ["checkpoint_id"])},
    {"name": "workflow_checkpoint_rollback", "readOnly": False,
     "description": "Restore files from a checkpoint; current state is snapshotted first, so rollback is itself reversible.",
     "inputSchema": _schema({"root": _STR, "checkpoint_id": _STR,
                             "paths": _STR_LIST}, ["checkpoint_id"])},
    {"name": "workflow_csv_profile", "readOnly": True,
     "description": "Profile a CSV inside the workspace: row count, columns, per-column empty/numeric stats and sample rows.",
     "inputSchema": _schema({"path": _STR,
                             "sample_rows": {"type": "integer"}}, ["path"])},
    {"name": "workflow_privacy_guard", "readOnly": True,
     "description": "Scan workspace files for secret-looking patterns and denylist terms. Reports file/line/rule only, never the secret value.",
     "inputSchema": _schema({"paths": _STR_LIST, "denylist": _STR_LIST})},
    {"name": "workflow_csv_schema_validate", "readOnly": True,
     "description": "Validate a CSV against required/numeric columns; a verified row without source is an error; unquoted extra fields are flagged.",
     "inputSchema": _schema({"path": _STR, "required_columns": _STR_LIST,
                             "numeric_columns": _STR_LIST,
                             "status_column": _STR, "source_column": _STR}, ["path"])},
    {"name": "workflow_claim_ledger_audit", "readOnly": True,
     "description": "Find numbers with units in a text that have no matching value in the claims ledger CSV.",
     "inputSchema": _schema({"path": _STR, "ledger_path": _STR}, ["path", "ledger_path"])},
    {"name": "workflow_claims_validate", "readOnly": True,
     "description": "Validate a claims CSV (afirmacion,valor,unidad,base,condicion,fuente_en_workspace,estado,observacion): counts verified/unverified, flags corrupt rows, verified-without-source and numeric claims missing unit/base/condition.",
     "inputSchema": _schema({"path": _STR}, ["path"])},
    {"name": "workflow_evidence_pack", "readOnly": True,
     "description": "Hash (sha256) and sanity-check the exact evidence files a verifier must audit: JSON validity/status, CSV rows/columns, word counts, missing files.",
     "inputSchema": _schema({"paths": _STR_LIST, "mission_id": _STR}, ["paths"])},
    {"name": "workflow_prompt_render", "readOnly": True,
     "description": "Render the next chapter-batch prompt with the live tool names from this registry, so prompts never go stale.",
     "inputSchema": _schema({"chapter_path": _STR, "book_title": _STR,
                             "chapter_title": _STR, "verifier": _STR,
                             "output_dir": _STR, "author": _STR,
                             "tool_prefix": _STR}, ["chapter_path"])},
    {"name": "workflow_link_integrity_check", "readOnly": True,
     "description": "Flag plain-text domains that are not clickable and broken relative markdown links. No network.",
     "inputSchema": _schema({"paths": _STR_LIST}, ["paths"])},
    {"name": "workflow_doi_syntax_check", "readOnly": True,
     "description": "Validate DOI syntax found in text files; reports malformed DOIs. Never resolves over network.",
     "inputSchema": _schema({"paths": _STR_LIST}, ["paths"])},
    {"name": "workflow_decimal_locale_guard", "readOnly": True,
     "description": "Flag documents mixing decimal comma and decimal point, a silent dose hazard. Reports, never rewrites.",
     "inputSchema": _schema({"paths": _STR_LIST}, ["paths"])},
    {"name": "workflow_delegate_prepare", "readOnly": False,
     "description": "Zero-wait delegation: create a mission for a remote worker with acceptance checks, a hard report byte cap and a compact dispatch prompt. The host then stops; a watcher polls status outside any model session, so waiting costs the host zero tokens.",
     "inputSchema": _schema({
         "mission_id": _STR, "batch_id": _STR, "title": _STR,
         "objective": _STR, "worker": _STR, "verifier": _STR, "host": _STR,
         "context_refs": _STR_LIST, "constraints": _STR_LIST,
         "acceptance_checks": _STR_LIST,
         "max_report_bytes": {"type": "integer"}, "tool_prefix": _STR},
         ["mission_id", "title", "objective", "worker", "verifier",
          "acceptance_checks"])},
    {"name": "workflow_delegate_status", "readOnly": True,
     "description": "Tiny poll reply for a delegated mission (status, wake_host, report digest/summary). Designed for a deterministic watcher/cron so the host model spends zero tokens waiting.",
     "inputSchema": _schema({"mission_id": _STR, "batch_id": _STR},
                            ["mission_id"])},
    {"name": "workflow_delegate_report", "readOnly": False,
     "description": "Worker submits the compact structured report (hard byte cap enforced); mission moves to in-verification with a cold-review prompt for the verifier, or to blocked with a coded blocker. Worker can never complete its own mission.",
     "inputSchema": _schema({
         "mission_id": _STR, "batch_id": _STR,
         "report": {"type": "object",
                    "description": "Compact report: outcome, summary, diff[], tests[], risks[], next_step, files_changed[], blocker{}",
                    "properties": {"outcome": _STR, "summary": _STR,
                                   "diff": _STR_LIST, "tests": _STR_LIST,
                                   "risks": _STR_LIST, "next_step": _STR,
                                   "files_changed": _STR_LIST,
                                   "blocker": _BLOCKER},
                    "required": ["summary"]}},
         ["mission_id", "report"])},
]


class McpServer:
    """Newline-delimited JSON-RPC 2.0 MCP server over stdio."""

    def __init__(self, companion: Companion):
        self.companion = companion

    def handle(self, message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        method = message.get("method", "")
        msg_id = message.get("id")
        if msg_id is None:  # notification: never respond
            return None
        params = message.get("params") or {}
        try:
            if method == "initialize":
                result = {
                    "protocolVersion": params.get("protocolVersion")
                                       or "2024-11-05",
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "gembridge-companion",
                                   "version": __version__},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [
                    {"name": t["name"], "description": t["description"],
                     "inputSchema": t["inputSchema"],
                     "annotations": {"readOnlyHint": t["readOnly"]}}
                    for t in TOOLS]}
            elif method == "tools/call":
                result = self._call_tool(params)
            else:
                return {"jsonrpc": "2.0", "id": msg_id,
                        "error": {"code": -32601,
                                  "message": f"method not found: {method}"}}
        except Exception as exc:  # noqa: BLE001 - report, never crash stdio
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32603, "message": str(exc)}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _call_tool(self, params: Dict[str, Any]) -> Dict[str, Any]:
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        handler: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = \
            getattr(self.companion, name, None)
        if handler is None or name not in {t["name"] for t in TOOLS}:
            return {"content": [{"type": "text",
                                 "text": f"unknown tool: {name}"}],
                    "isError": True}
        try:
            payload = handler(arguments)
        except Exception as exc:  # noqa: BLE001 - tool errors are results
            return {"content": [{"type": "text", "text": f"error: {exc}"}],
                    "isError": True}
        return {"content": [{"type": "text",
                             "text": json.dumps(payload, ensure_ascii=False,
                                                indent=2)}],
                "structuredContent": payload, "isError": False}

    def serve(self, stdin=None, stdout=None) -> int:
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except ValueError:
                response = {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32700, "message": "parse error"}}
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()
                continue
            response = self.handle(message)
            if response is not None:
                stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                stdout.flush()
        return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="gembridge-companion",
        description="Standalone stdio MCP companion: mission queue, "
                    "blocker inbox, context tools.")
    parser.add_argument("--state-dir",
                        default=os.environ.get("GEMBRIDGE_COMPANION_HOME")
                        or str(Path.home() / ".gembridge-companion"),
                        help="Directory for persisted queue state "
                             "(default: $GEMBRIDGE_COMPANION_HOME or "
                             "~/.gembridge-companion)")
    parser.add_argument("--workspace",
                        default=os.environ.get("GEMBRIDGE_COMPANION_WORKSPACE")
                        or os.getcwd(),
                        help="Workspace root confining context/checkpoint/"
                             "CSV tools (default: "
                             "$GEMBRIDGE_COMPANION_WORKSPACE or cwd)")
    parser.add_argument("--version", action="version",
                        version=f"gembridge-companion {__version__}")
    args = parser.parse_args(argv)
    companion = Companion(state_dir=args.state_dir, workspace=args.workspace)
    return McpServer(companion).serve()


if __name__ == "__main__":
    raise SystemExit(main())
