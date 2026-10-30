"""Download every World Bank project from the Projects API into data/raw/projects/projects.jsonl.

# Plan
1. Page with rows=500 and os=<offset>; stop when a page's `projects` dict is empty (probed on
   2026-10-30: 22,729 projects, 46 pages; past the end the API returns `projects: {}`).
2. Ask for an explicit field list (`fl`). Fields that are empty for a project are simply absent
   from its dict, so downstream code must use .get().
3. Flatten the `projects` dict into one JSON line per project, then write the source manifest.

Run:  .venv/bin/python scripts/download_projects.py [--limit N]   (N pages, for a quick test)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, so scripts.* and src.* import when run as a file

import argparse
import logging

from scripts.wb_client import (PROJECTS_API, RAW_DIR, configure_logging, fetch_json, flatten_projects,
                               relative, write_jsonl, write_source_manifest)

OUT_DIR = RAW_DIR / "projects"
PAGE_SIZE = 500

# Confirmed in preflight A1 (id= + fl=) plus the "useful fields" list in docs/DATA_SOURCES.md.
# `projectdocs` is left out: it duplicates WDS and bloats every row.
FIELDS = ",".join([
    "id", "project_name", "pdo", "project_abstract", "status", "regionname", "countryname", "countrycode",
    "countryshortname", "lendinginstr", "prodline", "totalamt", "totalcommamt", "ibrdcommamt", "idacommamt",
    "boardapprovaldate", "closingdate", "approvalfy", "borrower", "impagency", "sector", "sector1",
    "mjsector_namecode", "theme1", "mjtheme_namecode", "theme_list", "teamleadname",
    "envassesmentcategorycode", "url",
])

log = logging.getLogger("download_projects")


def iter_projects(max_pages: int | None = None):
    offset, pages = 0, 0
    while max_pages is None or pages < max_pages:
        page = fetch_json(PROJECTS_API, {"format": "json", "rows": PAGE_SIZE, "os": offset, "fl": FIELDS})
        projects = flatten_projects(page)
        if not projects:
            break
        if pages == 0:
            log.info("API reports %s projects in total", page.get("total"))
        yield from projects
        offset += len(projects)
        pages += 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, help="stop after this many pages (test run)")
    args = parser.parse_args()
    configure_logging()

    out_path = OUT_DIR / "projects.jsonl"
    seen: set[str] = set()
    duplicates = 0

    def unique(rows):
        # Paging a live index can repeat a project at a page boundary; keep the first copy.
        nonlocal duplicates
        for row in rows:
            if row["id"] in seen:
                duplicates += 1
                continue
            seen.add(row["id"])
            yield row

    count = write_jsonl(out_path, unique(iter_projects(args.limit)))
    log.info("wrote %s projects to %s (%s duplicate rows across pages dropped)", f"{count:,}", relative(out_path), duplicates)
    write_source_manifest(OUT_DIR, source="Projects API v2", url=PROJECTS_API, rows=count,
                          files=[relative(out_path)], fields=FIELDS.split(","), page_size=PAGE_SIZE,
                          limited_to_pages=args.limit, duplicates_dropped=duplicates, failures=0)


if __name__ == "__main__":
    main()
