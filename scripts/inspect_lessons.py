"""Normalize the hand-downloaded IEG lessons workbook to data/raw/lessons/ieg_lessons.csv.

What changes: the file format (xlsx -> UTF-8 CSV) and the column names (snake_case, so SQL and
pandas can use them without quoting). What doesn't: the cell contents. Fiscal-year columns that
Excel stored as floats (2017.0) are written as integers, which is the same value, not a new one.

Run:  .venv/bin/python scripts/inspect_lessons.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, so scripts.* and src.* import when run as a file

import hashlib
import logging
import re

import pandas as pd

from scripts.wb_client import RAW_DIR, configure_logging, relative, write_source_manifest

LESSONS_DIR = RAW_DIR / "lessons"
SHEET = "Data"   # the only sheet (preflight A6)
FY_COLUMNS = ("approval_fy", "closing_fy", "evaluation_fy")
log = logging.getLogger("inspect_lessons")


def snake_case(column: str) -> str:
    """'IEG Monitoring and Evaluation Quality Ratings' -> 'ieg_monitoring_and_evaluation_quality_ratings'."""
    cleaned = re.sub(r"[^0-9a-zA-Z]+", "_", str(column).strip())
    return cleaned.strip("_").lower()


def normalize(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.rename(columns=snake_case)
    for column in FY_COLUMNS:
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("Int64")
    return frame


def main() -> None:
    configure_logging()
    sources = sorted(LESSONS_DIR.glob("IEG_*.xlsx"))
    if not sources:
        raise SystemExit(f"No IEG_*.xlsx in {LESSONS_DIR}; download it by hand (docs/DATA_SOURCES.md section 1)")
    source = sources[-1]   # file names carry the data date, so the last one sorted is the newest
    frame = normalize(pd.read_excel(source, sheet_name=SHEET))
    out_path = LESSONS_DIR / "ieg_lessons.csv"
    frame.to_csv(out_path, index=False, encoding="utf-8")
    log.info("%s: %s rows x %s columns -> %s", source.name, f"{len(frame):,}", len(frame.columns), relative(out_path))
    log.info("columns: %s", list(frame.columns))
    write_source_manifest(LESSONS_DIR, source="IEG World Bank Project Lessons (hand download)",
                          url="https://ieg.worldbankgroup.org/page/ieg-data-world-bank-project-lessons",
                          source_file=relative(source), source_bytes=source.stat().st_size,
                          source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                          rows=len(frame), columns=list(frame.columns),
                          distinct_project_ids=int(frame["project_id"].nunique()),
                          empty_lessons=int(frame["lessons"].isna().sum()),
                          files=[relative(out_path)], failures=0)


if __name__ == "__main__":
    main()
