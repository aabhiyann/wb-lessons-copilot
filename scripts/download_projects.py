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

# Sector shares (D41). The v2 API lists major sectors without their percentages and not in share order;
# v3 returns `major_sectors` with a percent per sector. One extra pass over the same index, merged by id.
PROJECTS_API_V3 = PROJECTS_API.replace("/api/v2/", "/api/v3/")
SECTOR_FIELDS = "id,major_sectors"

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


def sector_shares(max_pages: int | None = None) -> dict[str, list]:
    """project id -> `major_sectors` (v3), for the projects that have any."""
    shares: dict[str, list] = {}
    offset, pages = 0, 0
    while max_pages is None or pages < max_pages:
        page = fetch_json(PROJECTS_API_V3, {"format": "json", "rows": PAGE_SIZE, "os": offset, "fl": SECTOR_FIELDS})
        projects = flatten_projects(page)
        if not projects:
            break
        for p in projects:
            if p.get("major_sectors"):
                shares[p["id"]] = p["major_sectors"]
        offset += len(projects)
        pages += 1
    log.info("sector shares for %s projects (v3 major_sectors)", f"{len(shares):,}")
    return shares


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

    shares = sector_shares(args.limit)
    with_shares = 0

    def merged(rows):
        nonlocal with_shares
        for row in rows:
            if row["id"] in shares:
                row["major_sectors"] = shares[row["id"]]
                with_shares += 1
            yield row

    count = write_jsonl(out_path, merged(unique(iter_projects(args.limit))))
    log.info("wrote %s projects to %s (%s duplicate rows across pages dropped; %s with sector shares)",
             f"{count:,}", relative(out_path), duplicates, f"{with_shares:,}")
    write_source_manifest(OUT_DIR, source="Projects API v2 (+ v3 major_sectors)", url=PROJECTS_API, rows=count,
                          files=[relative(out_path)], fields=FIELDS.split(",") + ["major_sectors"], page_size=PAGE_SIZE,
                          limited_to_pages=args.limit, duplicates_dropped=duplicates, failures=0,
                          sector_shares_url=PROJECTS_API_V3, sector_shares_fields=SECTOR_FIELDS, rows_with_sector_shares=with_shares)


if __name__ == "__main__":
    main()
