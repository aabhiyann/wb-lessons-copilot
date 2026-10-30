"""Download IEG project performance ratings (Finances One DS00053 / RS00055) into
data/raw/ratings/ieg_ratings.jsonl. About 13 calls of 1,000 rows.

Run:  .venv/bin/python scripts/download_ratings.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, so scripts.* and src.* import when run as a file

import logging
from collections import Counter

from scripts.wb_client import (FINANCES_ONE_API, RAW_DIR, configure_logging, iter_finances_one, relative,
                               write_jsonl, write_source_manifest)

OUT_DIR = RAW_DIR / "ratings"
DATASET, RESOURCE = "DS00053", "RS00055"
log = logging.getLogger("download_ratings")


def main() -> None:
    configure_logging()
    out_path = OUT_DIR / "ieg_ratings.jsonl"
    rows = list(iter_finances_one(DATASET, RESOURCE))
    count = write_jsonl(out_path, rows)
    as_of = Counter(row.get("as_of_date") for row in rows)
    log.info("wrote %s ratings rows to %s; as_of_date values: %s", f"{count:,}", relative(out_path), dict(as_of))
    write_source_manifest(OUT_DIR, source="Finances One DS00053/RS00055 (IEG ratings)", url=FINANCES_ONE_API,
                          dataset_id=DATASET, resource_id=RESOURCE, rows=count, files=[relative(out_path)],
                          distinct_project_ids=len({row.get("project_id") for row in rows}),
                          as_of_date=dict(as_of), failures=0)


if __name__ == "__main__":
    main()
