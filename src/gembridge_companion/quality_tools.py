"""Read-only quality gates: privacy guard, CSV schema, claim audit.

Zero dependencies, no network, no writes. Findings never echo secret values:
only file, line and rule name are reported.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any, Dict, List

_SECRET_PATTERNS = [
    ("openai-style-key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("google-api-key", re.compile(r"\bAIza[A-Za-z0-9_-]{20,}\b")),
    ("bearer-token", re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("colombian-mobile", re.compile(r"(?<!\d)3\d{9}(?!\d)")),
]
_TEXT_SUFFIXES = {".md", ".txt", ".csv", ".json", ".py", ".yml", ".yaml", ".toml"}


def privacy_guard(paths: List[Path], denylist: List[str] | None = None) -> Dict[str, Any]:
    findings = []
    scanned = 0
    deny = [d for d in (denylist or []) if d.strip()]
    for path in paths:
        files = [path] if path.is_file() else sorted(
            p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in _TEXT_SUFFIXES)
        for f in files:
            scanned += 1
            try:
                lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for i, line in enumerate(lines, 1):
                for rule, rx in _SECRET_PATTERNS:
                    if rx.search(line):
                        findings.append({"file": str(f), "line": i, "rule": rule})
                for term in deny:
                    if term.lower() in line.lower():
                        findings.append({"file": str(f), "line": i, "rule": "denylist"})
    return {"clean": not findings, "scanned_files": scanned, "findings": findings}


def csv_schema_validate(path: Path, required_columns: List[str],
                        numeric_columns: List[str] | None = None,
                        status_column: str | None = None,
                        source_column: str | None = None) -> Dict[str, Any]:
    errors: List[Dict[str, Any]] = []
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames or []
        for col in required_columns:
            if col not in fields:
                errors.append({"row": 0, "column": col, "error": "missing_column"})
        rows = list(reader)
    for idx, row in enumerate(rows, start=2):  # header is row 1
        if None in row or (row.get(None)):
            errors.append({"row": idx, "column": None, "error": "extra_fields_unquoted_commas"})
        for col in numeric_columns or []:
            val = (row.get(col) or "").strip()
            if val:
                try:
                    float(val.replace(",", "."))
                except ValueError:
                    errors.append({"row": idx, "column": col, "error": "not_numeric"})
        if status_column and source_column:
            status = (row.get(status_column) or "").strip().lower()
            if status in {"verificada", "verified"} and not (row.get(source_column) or "").strip():
                errors.append({"row": idx, "column": source_column,
                               "error": "verified_without_source"})
    return {"valid": not errors, "rows": len(rows), "columns": fields, "errors": errors}


_UNIT_RX = re.compile(
    r"(?P<value>\d+(?:[.,]\d+)?)\s*(?P<unit>kg/ha|g/planta|g/árbol|g/arbol|L/ha|mL/L|ml/L|ppm|%|US\$|°C|dS/m|meq/100g)(?![A-Za-z])")


def claim_ledger_audit(text_path: Path, ledger_path: Path) -> Dict[str, Any]:
    text = text_path.read_text(encoding="utf-8", errors="ignore")
    with ledger_path.open(newline="", encoding="utf-8-sig") as fh:
        ledger_rows = list(csv.DictReader(fh))
    ledger_values = set()
    for r in ledger_rows:
        for v in r.values():
            if v:
                ledger_values.add(str(v).strip().replace(",", "."))
    untracked = []
    total = 0
    for i, line in enumerate(text.splitlines(), 1):
        for m in _UNIT_RX.finditer(line):
            total += 1
            value = m.group("value").replace(",", ".")
            if value not in ledger_values and m.group(0).replace(",", ".") not in ledger_values:
                untracked.append({"line": i, "match": m.group(0)})
    return {"pass": not untracked, "total_claims": total,
            "untracked": untracked,
            "coverage_pct": round(100.0 * (total - len(untracked)) / total, 1) if total else 100.0}
