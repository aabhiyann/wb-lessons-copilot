"""Download implementation-history documents (ISRs, restructuring papers, cancellation notes) for
the few projects in scripts/history_projects.txt (docs/DATA_SOURCES.md section 4b).

# Plan
1. One WDS call per project listing the three document types. Restructuring papers are filed under
   docty "Project Paper" with "Restructuring" in the title (checked on P176543, 2026-10-30).
2. Save text for every document and, for ISRs, the PDF too: ratings tables and page numbers are
   easier to verify by hand in the PDF. Existing files are not fetched again.
3. Write data/raw/history/history_documents.jsonl with the sequence number parsed from the title.

Run:  .venv/bin/python scripts/download_history.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, so scripts.* and src.* import when run as a file

import logging
from collections import Counter
from pathlib import Path

import requests

from scripts.wb_client import (DOCTY_CANCELLED, DOCTY_ISR, DOCTY_PROJECT_PAPER, RAW_DIR, REPO_ROOT, WDS_API,
                               configure_logging, fetch_bytes, fetch_json, fetch_text, relative, utc_now,
                               wds_documents, write_jsonl, write_source_manifest)
from src.etl.parsers import parse_isr_sequence

OUT_DIR = RAW_DIR / "history"
PROJECT_LIST = REPO_ROOT / "scripts" / "history_projects.txt"
DOCTYPES = (DOCTY_ISR, DOCTY_PROJECT_PAPER, DOCTY_CANCELLED)
WDS_FIELDS = "id,display_title,docdt,docty,projectid,pdfurl,txturl,lang"
log = logging.getLogger("download_history")


def read_project_list(path: Path = PROJECT_LIST) -> list[str]:
    """One project ID per line; '#' starts a comment."""
    ids = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            ids.append(line)
    return ids


def is_wanted(doc: dict) -> bool:
    # "Project Paper" also covers additional-financing papers; keep only restructuring ones.
    if doc.get("docty") == DOCTY_PROJECT_PAPER:
        return "restructuring" in (doc.get("display_title") or "").lower()
    return doc.get("docty") in DOCTYPES


def save(path: Path, fetch, *, log_label: str) -> int:
    """Download to `path` unless it already exists. Returns the size in bytes."""
    if path.exists():
        log.info("EXISTS %s", relative(path))
        return path.stat().st_size
    body = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(body, str):
        path.write_text(body, encoding="utf-8")
    else:
        path.write_bytes(body)
    log.info("saved %s %s", log_label, relative(path))
    return path.stat().st_size


def download_project(project_id: str) -> tuple[list[dict], list[dict]]:
    page = fetch_json(WDS_API, {"format": "json", "rows": 200, "proid": project_id,
                                "docty_exact": "^".join(DOCTYPES), "fl": WDS_FIELDS})
    rows, failures = [], []
    seen: set[tuple] = set()
    for doc in sorted(wds_documents(page), key=lambda d: (d.get("docdt") or "", d.get("id") or "")):
        if not is_wanted(doc):
            continue
        # WDS sometimes holds the same ISR twice (P181456, 2025-02-20: two ids, identical text, same-size
        # PDFs). Keep the first (smallest id) per (type, date, sequence number).
        fingerprint = (doc["docty"], (doc.get("docdt") or "")[:10], parse_isr_sequence(doc.get("display_title")))
        if fingerprint in seen:
            log.info("duplicate skipped: %s %s %s", project_id, doc["id"], fingerprint)
            continue
        seen.add(fingerprint)
        stem = f"{project_id}__{doc['id']}"
        row = {"doc_id": doc["id"], "project_id": project_id, "docty": doc["docty"], "docdt": doc.get("docdt"),
               "title": doc.get("display_title"), "sequence_number": parse_isr_sequence(doc.get("display_title")),
               "pdfurl": doc.get("pdfurl"), "txturl": doc.get("txturl"), "text_path": None, "pdf_path": None,
               "downloaded_at": utc_now()}
        try:
            if doc.get("txturl"):
                text_path = OUT_DIR / "text" / f"{stem}.txt"
                save(text_path, lambda: fetch_text(doc["txturl"], cache=False), log_label="text")
                row["text_path"] = relative(text_path)
            if doc["docty"] == DOCTY_ISR and doc.get("pdfurl"):
                pdf_path = OUT_DIR / "pdf" / f"{stem}.pdf"
                save(pdf_path, lambda: fetch_bytes(doc["pdfurl"], suffix=".pdf", cache=False), log_label="pdf")
                row["pdf_path"] = relative(pdf_path)
            if row["text_path"] is None:
                raise ValueError("no txturl")
            rows.append(row)
        except (requests.RequestException, ValueError, OSError) as error:
            log.warning("%s %s %s: %s", project_id, doc["docty"], doc["id"], error)
            failures.append({"project_id": project_id, "docty": doc["docty"], "doc_id": doc["id"],
                             "reason": f"{type(error).__name__}: {error}"})
    return rows, failures


def main() -> None:
    configure_logging()
    project_ids = read_project_list()
    log.info("history projects: %s", project_ids)
    rows, failures = [], []
    for project_id in project_ids:
        project_rows, project_failures = download_project(project_id)
        log.info("%s: %s documents (%s)", project_id, len(project_rows), dict(Counter(r["docty"] for r in project_rows)))
        rows.extend(project_rows)
        failures.extend(project_failures)

    docs_path, failures_path = OUT_DIR / "history_documents.jsonl", OUT_DIR / "failures.jsonl"
    write_jsonl(docs_path, rows)
    write_jsonl(failures_path, failures)
    per_project = {pid: dict(Counter(r["docty"] for r in rows if r["project_id"] == pid)) for pid in project_ids}
    write_source_manifest(OUT_DIR, source="WDS v3 ISR / restructuring paper / cancellation note text and ISR PDFs",
                          url=WDS_API, projects=project_ids, rows=len(rows), documents_by_project=per_project,
                          files=[relative(docs_path), relative(failures_path), relative(OUT_DIR / "text") + "/",
                                 relative(OUT_DIR / "pdf") + "/"],
                          failures=len(failures))


if __name__ == "__main__":
    main()
