"""Download completion-document text (ICR and ICR Review) for the in-scope projects.

# Plan
1. Scope (D11, D26): project IDs from data/raw/ratings/ieg_ratings.jsonl whose global_practice is
   one of the three scope GPs (DS00053's current names) and evaluation_fy >= 2015.
2. List documents: WDS accepts several project IDs joined with '^', so one call covers 40 projects
   (16 calls for ~620 projects instead of 620). Keep the newest ICR and the newest ICR Review per
   project (D29: newest by docdt, ties broken by the larger document id).
3. Fetch each txturl, save to data/raw/documents/text/<project_id>__<doc_id>.txt, append metadata
   to documents.jsonl. A text file that already exists is not fetched again (the file is the cache).
4. Failures (no document, no txturl, HTTP error) go into failures.jsonl and the manifest; one
   failure never stops the run.

Run:  .venv/bin/python scripts/download_documents.py --limit 10     (test run, 10 projects)
      .venv/bin/python scripts/download_documents.py                (full run)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, so scripts.* and src.* import when run as a file

import argparse
import logging
from collections import Counter
from pathlib import Path

import requests

from scripts.wb_client import (DOCTY_ICR, DOCTY_ICR_REVIEW, RAW_DIR, WDS_API, configure_logging, fetch_json,
                               fetch_text, read_jsonl, relative, utc_now, wds_documents, write_jsonl,
                               write_source_manifest)

OUT_DIR = RAW_DIR / "documents"
TEXT_DIR = OUT_DIR / "text"
RATINGS_PATH = RAW_DIR / "ratings" / "ieg_ratings.jsonl"

# DS00053 uses the Bank's current GP names (docs/DATA_SOURCES.md "Global Practice names").
SCOPE_GPS = ("Water", "Farming and Agribusiness", "Digital & AI")
MIN_EVALUATION_FY = 2015
DOCTYPES = (DOCTY_ICR, DOCTY_ICR_REVIEW)
BATCH_SIZE = 40      # project IDs per WDS call; 40 x 2 doc types stays well under rows=500
WDS_FIELDS = "id,display_title,docdt,docty,projectid,pdfurl,txturl,lang"

log = logging.getLogger("download_documents")


def in_scope_project_ids(ratings: list[dict]) -> list[str]:
    ids = set()
    for row in ratings:
        # evaluation_fy is a string in DS00053 (preflight A5); "" or None means unknown -> out of scope
        fiscal_year = int(row.get("evaluation_fy") or 0)
        if fiscal_year >= MIN_EVALUATION_FY and row.get("global_practice") in SCOPE_GPS:
            ids.add(row["project_id"])
    return sorted(ids)


def doc_project_ids(doc: dict) -> list[str]:
    value = doc.get("projectid") or []
    return value if isinstance(value, list) else [value]


def newest_per_type(docs: list[dict]) -> dict[str, dict]:
    """{docty: newest document}. Newest by docdt; a tie goes to the larger id (later upload)."""
    best: dict[str, dict] = {}
    for doc in docs:
        key = (doc.get("docdt") or "", doc.get("id") or "")
        current = best.get(doc["docty"])
        if current is None or key > ((current.get("docdt") or ""), (current.get("id") or "")):
            best[doc["docty"]] = doc
    return best


def list_documents(project_ids: list[str]) -> dict[str, list[dict]]:
    """{project_id: [ICR / ICR Review documents]} for all projects, batched."""
    by_project: dict[str, list[dict]] = {pid: [] for pid in project_ids}
    for start in range(0, len(project_ids), BATCH_SIZE):
        batch = project_ids[start:start + BATCH_SIZE]
        page = fetch_json(WDS_API, {"format": "json", "rows": 500, "proid": "^".join(batch),
                                    "docty_exact": "^".join(DOCTYPES), "fl": WDS_FIELDS})
        if int(page.get("total", 0)) > 500:
            log.warning("batch starting %s returned %s documents (> one page); some may be missed", batch[0], page["total"])
        for doc in wds_documents(page):
            # A document can be tagged with several projects; file it under the ones in this batch.
            for pid in doc_project_ids(doc):
                if pid in by_project:
                    by_project[pid].append(doc)
    return by_project


def text_path(project_id: str, doc_id: str) -> Path:
    return TEXT_DIR / f"{project_id}__{doc_id}.txt"


def download_text(project_id: str, doc: dict) -> dict:
    """Save one document's text; return its metadata row. Raises on HTTP error / missing txturl."""
    path = text_path(project_id, doc["id"])
    if not doc.get("txturl"):
        raise ValueError("no txturl")
    if path.exists():
        text = path.read_text(encoding="utf-8")
        log.info("EXISTS %s (%s chars)", relative(path), f"{len(text):,}")
    else:
        text = fetch_text(doc["txturl"], cache=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return {"id": doc["id"], "project_id": project_id, "docty": doc["docty"], "docdt": doc.get("docdt"),
            "display_title": doc.get("display_title"), "lang": doc.get("lang"), "pdfurl": doc.get("pdfurl"),
            "txturl": doc["txturl"], "chars": len(text), "text_path": relative(path), "downloaded_at": utc_now()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, help="only the first N in-scope projects (test run)")
    args = parser.parse_args()
    configure_logging()

    ratings = read_jsonl(RATINGS_PATH)
    project_ids = in_scope_project_ids(ratings)
    log.info("%s in-scope projects (GPs %s, evaluation FY >= %s)", len(project_ids), SCOPE_GPS, MIN_EVALUATION_FY)
    if args.limit:
        project_ids = project_ids[:args.limit]
        log.info("--limit %s: using %s", args.limit, project_ids)

    by_project = list_documents(project_ids)
    rows, failures = [], []
    for project_id in project_ids:
        chosen = newest_per_type(by_project[project_id])
        for docty in DOCTYPES:
            doc = chosen.get(docty)
            if doc is None:
                failures.append({"project_id": project_id, "docty": docty, "reason": "no document"})
                continue
            try:
                rows.append(download_text(project_id, doc))
            except (requests.RequestException, ValueError, OSError) as error:
                log.warning("%s %s %s: %s", project_id, docty, doc.get("id"), error)
                failures.append({"project_id": project_id, "docty": docty, "doc_id": doc.get("id"),
                                 "txturl": doc.get("txturl"), "reason": f"{type(error).__name__}: {error}"})

    docs_path, failures_path = OUT_DIR / "documents.jsonl", OUT_DIR / "failures.jsonl"
    write_jsonl(docs_path, rows)
    write_jsonl(failures_path, failures)
    by_type = Counter(row["docty"] for row in rows)
    failure_reasons = Counter(f["reason"].split(":")[0] for f in failures)
    log.info("documents saved: %s (%s); failures: %s (%s)", len(rows), dict(by_type), len(failures), dict(failure_reasons))
    write_source_manifest(OUT_DIR, source="WDS v3 ICR + ICR Review text", url=WDS_API, scope_gps=list(SCOPE_GPS),
                          min_evaluation_fy=MIN_EVALUATION_FY, projects_in_scope=len(project_ids),
                          limited_to_projects=args.limit, rows=len(rows), documents_by_type=dict(by_type),
                          total_chars=sum(row["chars"] for row in rows),
                          files=[relative(docs_path), relative(failures_path), relative(TEXT_DIR) + "/"],
                          failures=len(failures), failure_reasons=dict(failure_reasons))


if __name__ == "__main__":
    main()
