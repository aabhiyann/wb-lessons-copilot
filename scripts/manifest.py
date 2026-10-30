"""Gather every source's _manifest.json into data/raw/MANIFEST.json, and spot-check that a few
project IDs appear across sources (definition of done, phase 01).

Run:  .venv/bin/python scripts/manifest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, so scripts.* and src.* import when run as a file

import json
import logging

from scripts.wb_client import RAW_DIR, configure_logging, read_jsonl, relative, utc_now

SOURCES = ("projects", "ratings", "lessons", "documents", "contracts", "history")
log = logging.getLogger("manifest")


def spot_check(project_ids: list[str]) -> dict:
    """For each ID: present in projects / ratings / lessons, and how many completion documents have text."""
    projects = {row["id"] for row in read_jsonl(RAW_DIR / "projects" / "projects.jsonl")} \
        if (RAW_DIR / "projects" / "projects.jsonl").exists() else set()
    ratings = {row["project_id"] for row in read_jsonl(RAW_DIR / "ratings" / "ieg_ratings.jsonl")} \
        if (RAW_DIR / "ratings" / "ieg_ratings.jsonl").exists() else set()
    lessons_path = RAW_DIR / "lessons" / "ieg_lessons.csv"
    lessons = set()
    if lessons_path.exists():
        import pandas as pd
        lessons = set(pd.read_csv(lessons_path, usecols=["project_id"])["project_id"])
    documents = read_jsonl(RAW_DIR / "documents" / "documents.jsonl") \
        if (RAW_DIR / "documents" / "documents.jsonl").exists() else []
    result = {}
    for pid in project_ids:
        texts = [d for d in documents if d["project_id"] == pid and d["chars"] > 0]
        result[pid] = {"in_projects": pid in projects, "in_ratings": pid in ratings, "in_lessons": pid in lessons,
                       "documents_with_text": len(texts)}
    return result


def main() -> None:
    configure_logging()
    manifest = {"written_at": utc_now(), "sources": {}}
    for source in SOURCES:
        path = RAW_DIR / source / "_manifest.json"
        if path.exists():
            manifest["sources"][source] = json.loads(path.read_text(encoding="utf-8"))
        else:
            manifest["sources"][source] = {"status": "not downloaded yet"}
    sample_ids = sys.argv[1:]
    if not sample_ids:
        # Default spot-check: first three projects that have a completion document downloaded.
        docs_path = RAW_DIR / "documents" / "documents.jsonl"
        if docs_path.exists():
            sample_ids = sorted({row["project_id"] for row in read_jsonl(docs_path)})[:3]
    if sample_ids:
        manifest["spot_check"] = spot_check(sample_ids)
    out_path = RAW_DIR / "MANIFEST.json"
    out_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    log.info("wrote %s", relative(out_path))
    for source, facts in manifest["sources"].items():
        log.info("%-10s rows=%s failures=%s %s", source, facts.get("rows", "-"), facts.get("failures", "-"),
                 facts.get("status", ""))
    for pid, facts in manifest.get("spot_check", {}).items():
        log.info("spot-check %s: %s", pid, facts)


if __name__ == "__main__":
    main()
