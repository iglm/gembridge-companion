"""Tandas B-E helpers: findings, criteria, attachments, health.

Pure stdlib, no network. Everything here is deterministic and fail-closed:
unknown types, escaped paths, secret-looking names and oversize files are
rejected instead of guessed at.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024
_SECRET_NAME = re.compile(
    r"(^\.env($|\.)|\.(pem|key|p12|pfx)$|id_rsa|id_ed25519|credentials|secret)",
    re.IGNORECASE)
_MAGIC = [
    ("png", b"\x89PNG\r\n\x1a\n"),
    ("jpeg", b"\xff\xd8\xff"),
    ("gif", b"GIF8"),
    ("pdf", b"%PDF-"),
]


def sha256_stream(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def detect_media_type(path: Path, head: bytes) -> Optional[str]:
    for name, magic in _MAGIC:
        if head.startswith(magic):
            return name
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if path.suffix.lower() in (".md", ".txt", ".csv", ".json"):
        try:
            head.decode("utf-8")
            return "text"
        except UnicodeDecodeError:
            return None
    return None


def attachment_entry(path: Path, rel: str, preview_status: str = "pending",
                     mission_id: str = "") -> Dict[str, Any]:
    """Validate one attachment fail-closed and return its manifest entry."""
    if _SECRET_NAME.search(path.name):
        raise ValueError(f"attachment rejected (secret-looking name): {rel}")
    if preview_status not in ("pending", "confirmed", "failed"):
        raise ValueError(f"invalid preview_status: {preview_status!r}")
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"attachment missing or symlink: {rel}")
    size = path.stat().st_size
    if size == 0 or size > MAX_ATTACHMENT_BYTES:
        raise ValueError(f"attachment size out of range (1..20MiB): {rel}")
    with path.open("rb") as fh:
        head = fh.read(512)
    media = detect_media_type(path, head)
    if media is None:
        raise ValueError(
            f"attachment type not allowed (png/jpeg/webp/gif/pdf/text "
            f"by magic bytes): {rel}")
    return {"path": rel, "media_type": media, "bytes": size,
            "sha256": sha256_stream(path), "preview_status": preview_status,
            "mission_id": mission_id or None,
            "registered_at": datetime.now(timezone.utc).isoformat()}


SEVERITIES = {"blocker", "major", "minor", "nit"}
CRITERION_TYPES = {
    "file_exists", "report_sections_present", "csv_schema_ok",
    "claims_unverified_max", "privacy_clean", "links_ok",
    "evidence_hashes_match", "manual",
}


def normalize_findings(raw: Any, round_no: int) -> List[Dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("rejection requires findings[] with at least one "
                         "structured finding")
    out = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"finding {i} must be an object")
        severity = str(item.get("severity") or "major").lower()
        if severity not in SEVERITIES:
            raise ValueError(f"finding {i}: severity must be one of "
                             f"{sorted(SEVERITIES)}")
        for field_name in ("location", "expected", "found", "correction"):
            if not str(item.get(field_name) or "").strip():
                raise ValueError(f"finding {i} missing '{field_name}'")
        out.append({
            "id": str(item.get("id") or f"R{round_no}-F{i}"),
            "round": round_no, "severity": severity,
            "location": str(item["location"]).strip(),
            "expected": str(item["expected"]).strip(),
            "found": str(item["found"]).strip(),
            "correction": str(item["correction"]).strip(),
            "status": "open",
        })
    return out


def normalize_criteria(raw: Any) -> List[Dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("acceptance_criteria must be a list")
    out = []
    for i, item in enumerate(raw, start=1):
        if isinstance(item, str):
            item = {"type": "manual", "description": item}
        if not isinstance(item, dict):
            raise ValueError(f"criterion {i} must be an object")
        ctype = str(item.get("type") or "manual")
        if ctype not in CRITERION_TYPES:
            raise ValueError(f"criterion {i}: unknown type {ctype!r}; "
                             f"use one of {sorted(CRITERION_TYPES)}")
        entry = {"id": str(item.get("id") or f"C{i}"), "type": ctype,
                 "description": str(item.get("description") or ctype)}
        for key in ("path", "max"):
            if item.get(key) is not None:
                entry[key] = item[key]
        out.append(entry)
    return out


def normalize_dependencies(raw: Any, default_batch: str) -> List[Dict[str, str]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("dependencies must be a list")
    out = []
    for item in raw:
        if isinstance(item, str):
            item = {"mission_id": item}
        if not isinstance(item, dict) or not str(item.get("mission_id") or ""):
            raise ValueError(f"invalid dependency: {item!r}")
        out.append({"batch_id": str(item.get("batch_id") or default_batch),
                    "mission_id": str(item["mission_id"])})
    return out


def age_seconds(iso: Optional[str], now: Optional[datetime] = None) -> Optional[float]:
    if not iso:
        return None
    try:
        then = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return max(0.0, ((now or datetime.now(timezone.utc)) - then).total_seconds())
