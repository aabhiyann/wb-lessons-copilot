"""Download Contract Awards in IPF (Finances One DS00005 / RS00005) into
data/raw/contracts/contract_awards.jsonl. About 296 calls of 1,000 rows at a polite pace, so
expect roughly 5 to 10 minutes; every page is cached, so a crash resumes where it stopped.

Run:  .venv/bin/python scripts/download_contracts.py [--limit N]   (N pages, for a quick test)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, so scripts.* and src.* import when run as a file

import argparse
import itertools
import logging
from collections import Counter

from scripts.wb_client import (FINANCES_ONE_API, RAW_DIR, configure_logging, iter_finances_one, relative,
                               write_jsonl, write_source_manifest)

OUT_DIR = RAW_DIR / "contracts"
DATASET, RESOURCE = "DS00005", "RS00005"
PAGE_SIZE = 1000
log = logging.getLogger("download_contracts")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, help="stop after this many pages (test run)")
    args = parser.parse_args()
    configure_logging()

    out_path = OUT_DIR / "contract_awards.jsonl"
    rows = iter_finances_one(DATASET, RESOURCE, page_size=PAGE_SIZE)
    if args.limit:
        rows = itertools.islice(rows, args.limit * PAGE_SIZE)
    as_of: Counter = Counter()
    projects: set[str] = set()

    def observe(stream):
        for row in stream:
            as_of[row.get("as_of_date")] += 1
            projects.add(row.get("project_id"))
            yield row

    count = write_jsonl(out_path, observe(rows))
    log.info("wrote %s contract rows to %s; as_of_date values: %s", f"{count:,}", relative(out_path), dict(as_of))
    write_source_manifest(OUT_DIR, source="Finances One DS00005/RS00005 (contract awards in IPF)",
                          url=FINANCES_ONE_API, dataset_id=DATASET, resource_id=RESOURCE, rows=count,
                          files=[relative(out_path)], distinct_project_ids=len(projects), as_of_date=dict(as_of),
                          limited_to_pages=args.limit, failures=0)


if __name__ == "__main__":
    main()
