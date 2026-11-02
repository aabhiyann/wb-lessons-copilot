"""Deterministic change detection over ISR rating observations.

# Plan
# 1. Normalize raw rating strings to fixed scales (progress and risk). Unknown values are kept
#    but marked invalid, never guessed.
# 2. Group reports by project and sort by (report_date, sequence_number).
# 3. Compare consecutive reports over the UNION of fields, so a rating that appears or disappears
#    is reported as such (not ignored, and not shown as "None -> High").
# 4. Classify each change as improved / worsened / appeared / disappeared. For progress ratings,
#    higher is better; for risk ratings, higher is worse.
# 5. Attach evidence: the document URL and the page where that field lives (ratings block for the
#    three overall ratings, risk table for risk categories).

Adapted from a prototype by another research agent (see docs/DECISIONS.md D18 for what was fixed).
No LLM is involved here: whether a rating changed has an exact answer, so it's plain code.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Iterable

# Ordered scales, worst to best for progress, lowest to highest for risk.
PROGRESS_SCALE = [
    "Highly Unsatisfactory",
    "Unsatisfactory",
    "Moderately Unsatisfactory",
    "Moderately Satisfactory",
    "Satisfactory",
    "Highly Satisfactory",
]
RISK_SCALE = ["Low", "Moderate", "Substantial", "High"]

# Which scale each field uses. Fields not listed here are compared as plain normalized text.
PROGRESS_FIELDS = {"pdo_progress", "implementation_progress"}
RISK_FIELDS = {"overall_risk", "political_governance_risk", "sector_strategy_risk"}

# Where each field is printed in the report. The three overall ratings sit in the ratings block;
# risk categories sit in the risk table. VERIFY per template when adding new reference ISRs.
RATINGS_BLOCK_FIELDS = {"pdo_progress", "implementation_progress", "overall_risk"}

# Accepted spellings and abbreviations, all compared in lowercase with single spaces.
_PROGRESS_ALIASES = {
    "hs": "Highly Satisfactory",
    "s": "Satisfactory",
    "ms": "Moderately Satisfactory",
    "mu": "Moderately Unsatisfactory",
    "u": "Unsatisfactory",
    "hu": "Highly Unsatisfactory",
    **{name.lower(): name for name in PROGRESS_SCALE},
}
_RISK_ALIASES = {
    "l": "Low",
    "m": "Moderate",
    "s": "Substantial",
    "h": "High",
    **{name.lower(): name for name in RISK_SCALE},
}


def _clean(value: str) -> str:
    """Lowercase and collapse whitespace so 'Moderately  satisfactory ' matches."""
    return re.sub(r"\s+", " ", value).strip().lower()


def normalize(field: str, value: str | None) -> tuple[str | None, bool]:
    """Return (normalized_value, is_valid).

    None stays None (the report didn't state it). A value that doesn't map to the field's
    scale is returned cleaned but marked invalid, so it can be reviewed instead of guessed.
    """
    if value is None:
        return None, True
    cleaned = _clean(str(value))
    if field in PROGRESS_FIELDS:
        mapped = _PROGRESS_ALIASES.get(cleaned)
    elif field in RISK_FIELDS:
        mapped = _RISK_ALIASES.get(cleaned)
    else:
        return cleaned, True  # free-text field: compare cleaned text
    return (mapped, True) if mapped else (cleaned, False)


def _direction(field: str, previous: str, current: str) -> str:
    """'improved' or 'worsened' for a value change on a known scale; 'changed' otherwise."""
    if field in PROGRESS_FIELDS:
        scale, higher_is_better = PROGRESS_SCALE, True
    elif field in RISK_FIELDS:
        scale, higher_is_better = RISK_SCALE, False
    else:
        return "changed"
    went_up = scale.index(current) > scale.index(previous)
    return "improved" if went_up == higher_is_better else "worsened"


def _page_for(field: str, record: dict) -> int | None:
    key = "source_page_rating" if field in RATINGS_BLOCK_FIELDS else "source_page_risk_category"
    return record.get(key)


@dataclass
class ChangeEvent:
    project_id: str
    field: str
    change_type: str  # improved | worsened | changed | appeared | disappeared
    previous_value: str | None
    current_value: str | None
    previous_report_date: str
    current_report_date: str
    previous_evidence: dict
    current_evidence: dict
    note: str = "Observed rating change, not a predictive risk score."


@dataclass
class InvalidValue:
    project_id: str
    report_date: str
    field: str
    raw_value: str


def drop_duplicate_filings(records: Iterable[dict]) -> list[dict]:
    """One record per (project, sequence number, report date), first one kept.

    WDS can hold the same ISR twice (P158364 seq 5, ISR41516, is filed as doc ids 32035479 and 32038189, the
    second dated a day later in the catalogue). Compared with itself, a duplicate makes the self-consistency
    check report the report's own 'previous' column against its own 'current' column, which produced two of
    the three flags in the Oct 30 run. Dropping it here keeps both change detection and the check honest.
    """
    seen: set[tuple] = set()
    kept: list[dict] = []
    for record in sorted(records, key=lambda r: (r["project_id"], r["report_date"] or "", r["sequence_number"])):
        key = (record["project_id"], record["sequence_number"], record["report_date"])
        if key in seen:
            continue
        seen.add(key)
        kept.append(record)
    return kept


def detect_changes(records: Iterable[dict]) -> tuple[list[ChangeEvent], list[InvalidValue]]:
    """Compare consecutive reports per project.

    Each record needs: project_id, report_date (YYYY-MM-DD), sequence_number, source_url,
    observations {field: value}, and optionally source_page_rating / source_page_risk_category.
    Returns (change events, values that couldn't be normalized). Invalid values are excluded
    from comparison so they can't create fake changes.
    """
    by_project: dict[str, list[dict]] = defaultdict(list)
    invalid: list[InvalidValue] = []

    for record in drop_duplicate_filings(records):
        normalized = {}
        for field, raw in record["observations"].items():
            value, ok = normalize(field, raw)
            if ok:
                normalized[field] = value
            else:
                invalid.append(InvalidValue(record["project_id"], record["report_date"], field, str(raw)))
        by_project[record["project_id"]].append({**record, "_norm": normalized})

    events: list[ChangeEvent] = []
    for project_id, reports in by_project.items():
        reports.sort(key=lambda r: (r["report_date"], r["sequence_number"]))
        for older, newer in zip(reports, reports[1:]):
            # Union of fields, sorted for stable output order.
            for field in sorted(set(older["_norm"]) | set(newer["_norm"])):
                prev, cur = older["_norm"].get(field), newer["_norm"].get(field)
                if prev == cur:
                    continue
                if prev is None:
                    change_type = "appeared"
                elif cur is None:
                    change_type = "disappeared"
                else:
                    change_type = _direction(field, prev, cur)
                events.append(ChangeEvent(
                    project_id=project_id,
                    field=field,
                    change_type=change_type,
                    previous_value=prev,
                    current_value=cur,
                    previous_report_date=older["report_date"],
                    current_report_date=newer["report_date"],
                    previous_evidence={"url": older.get("source_url"), "page": _page_for(field, older)},
                    current_evidence={"url": newer.get("source_url"), "page": _page_for(field, newer)},
                ))
    return events, invalid


def self_consistency(records: Iterable[dict]) -> list[dict]:
    """Check each report's printed 'previous' rating against the prior report's 'current' rating.

    Records may carry `reported_previous` {field: value} (what the ISR prints in its Previous
    column). Returns one dict per disagreement. An empty list means everything that could be
    checked agreed. This needs no hand labels, so it works on every extracted ISR.
    """
    by_project: dict[str, list[dict]] = defaultdict(list)
    for r in drop_duplicate_filings(records):
        by_project[r["project_id"]].append(r)

    disagreements = []
    for project_id, reports in by_project.items():
        reports.sort(key=lambda r: (r["report_date"], r["sequence_number"]))
        for older, newer in zip(reports, reports[1:]):
            for field, printed_prev in (newer.get("reported_previous") or {}).items():
                expected, _ = normalize(field, older["observations"].get(field))
                got, _ = normalize(field, printed_prev)
                if expected is not None and got is not None and expected != got:
                    disagreements.append({
                        "project_id": project_id,
                        "field": field,
                        "report_date": newer["report_date"],
                        "printed_previous": got,
                        "prior_report_current": expected,
                    })
    return disagreements


def to_dicts(events: list[ChangeEvent]) -> list[dict]:
    return [asdict(e) for e in events]
