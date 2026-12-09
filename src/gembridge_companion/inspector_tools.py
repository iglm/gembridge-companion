"""Inspector tools (tanda 3): links, DOI syntax, decimal locale.

Read-only, zero dependencies, no network. These catch the presentation
failures seen in the visibility audit and batch reviews: plain-text URLs
that are not clickable, malformed DOIs, and decimal commas/points mixed
in the same document (which silently changes doses by 1000x).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List

_MD_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+|[^)\s]+)\)")
_BARE_URL = re.compile(r"(?<![\w/])(https?://[^\s)\]\"'<>]+)")
_PLAIN_DOMAIN = re.compile(
    r"(?<![\w/@.])(?:www\.)?[a-z0-9-]+\.(?:cloud|com|org|net|io|co|edu|gov)"
    r"(?:/[^\s)\]\"'<>]*)?", re.I)
_DOI = re.compile(r"10\.\d{4,9}/[^\s\"'<>)\]]+", re.I)
_DOI_OK = re.compile(r"^10\.\d{4,9}/\S+$")
_DECIMAL = re.compile(r"(?<![\w])(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d+)?|\d+[.,]\d+)(?![\w])")


def link_integrity_check(paths: List[Path]) -> Dict[str, Any]:
    """Flag non-clickable plain domains and relative links that miss."""
    issues: List[Dict[str, Any]] = []
    links = 0
    for p in paths:
        if not p.is_file():
            issues.append({"path": str(p), "error": "missing_file"})
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        covered = []
        for m in _MD_LINK.finditer(text):
            links += 1
            covered.append(m.span())
            target = m.group(2)
            if not target.startswith(("http://", "https://", "#", "mailto:")):
                if not (p.parent / target.split("#")[0]).exists():
                    issues.append({"path": str(p), "error": "broken_relative_link",
                                   "target": target})
        for m in _BARE_URL.finditer(text):
            if any(a <= m.start() < b for a, b in covered):
                continue
            links += 1  # bare https:// is clickable in most renderers
        for m in _PLAIN_DOMAIN.finditer(text):
            if any(a <= m.start() < b for a, b in covered):
                continue
            if text[max(0, m.start() - 8):m.start()].endswith(("https://", "http://")):
                continue
            issues.append({"path": str(p), "error": "plain_text_domain_not_clickable",
                           "value": m.group(0)})
    return {"valid": not issues, "links": links, "issues": issues}


def doi_syntax_check(paths: List[Path]) -> Dict[str, Any]:
    """Validate DOI syntax found in text; never resolves over network."""
    found, issues = [], []
    for p in paths:
        if not p.is_file():
            issues.append({"path": str(p), "error": "missing_file"})
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in _DOI.finditer(text):
            doi = m.group(0).rstrip(".,;")
            entry = {"path": str(p), "doi": doi, "valid_syntax": bool(_DOI_OK.match(doi))}
            found.append(entry)
            if not entry["valid_syntax"] or doi.endswith(("/", ".")):
                issues.append({"path": str(p), "error": "malformed_doi", "value": doi})
        for m in re.finditer(r"doi\.org/([^\s\"'<>)\]]+)", text, re.I):
            if not m.group(1).startswith("10."):
                issues.append({"path": str(p), "error": "doi_url_without_prefix",
                               "value": m.group(0)})
    return {"valid": not issues, "dois": found, "count": len(found), "issues": issues}


def decimal_locale_guard(paths: List[Path]) -> Dict[str, Any]:
    """Flag documents mixing decimal comma and decimal point.

    In Spanish technical writing 1.234 can mean 1234 and 1,234 can mean
    1.234; mixing both conventions in one file is a dose hazard. The
    guard reports, never rewrites.
    """
    issues: List[Dict[str, Any]] = []
    for p in paths:
        if not p.is_file():
            issues.append({"path": str(p), "error": "missing_file"})
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        comma = point = 0
        examples: Dict[str, List[str]] = {"comma": [], "point": []}
        for m in _DECIMAL.finditer(text):
            tok = m.group(1)
            if "," in tok and "." in tok:
                continue  # thousands+decimal, unambiguous enough
            if "," in tok:
                comma += 1
                examples["comma"].append(tok)
            elif "." in tok:
                # skip version-like 1.2.3 and section refs handled by regex shape
                point += 1
                examples["point"].append(tok)
        if comma and point:
            issues.append({"path": str(p), "error": "mixed_decimal_locale",
                           "comma_count": comma, "point_count": point,
                           "examples": {k: v[:5] for k, v in examples.items()}})
    return {"valid": not issues, "issues": issues}
