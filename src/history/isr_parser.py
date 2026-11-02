"""Deterministic parser for the ratings printed in an ISR's plain text (phase 03b, method C).

# Plan
The WDS text of a modern ISR (2022 onwards, both templates seen on P176543 and P181456) prints the
ratings as table rows: a label, then one cell per column, each cell starting with the bullet glyph
U+F06C or printed as "--" when empty. The overall ratings have [Previous, Current] columns; the risk
categories have [At Approval, Previous, Current]. The LAST cell on the row is always "Current" and the
one before it "Previous". Pages are separated by form feeds, which gives the page number for free.

This is method C next to ai_extract (A) and an LLM call (B): where it finds the row, it cannot
hallucinate. Where the layout differs (older templates), it returns None and the LLM path takes over.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

from src.history.schema import IsrExtraction, RatingValue

# Row labels as printed, per schema field. Labels are matched case-insensitively at the start of a line.
ROW_LABELS = {
    "pdo_progress": r"Progress towards achievement of PDO",
    "implementation_progress": r"Overall Implementation Progress \(IP\)",
    "overall_risk": r"Overall Risk Rating",
    "political_governance_risk": r"Political and Governance",
    "sector_strategy_risk": r"Sector Strategies and Policies",
}
BULLET = ""
_CELL = re.compile(rf"{BULLET}\s*([A-Za-z][A-Za-z ]*?)(?=\s{{2,}}|\s*{BULLET}|\s*--|\s*$)|(--)")
# "Seq No: 2 | ARCHIVED on 24-Apr-2023 | ISR55701"; the newest template wraps the date across a line
# and uses em dashes instead of pipes, so separators and line breaks are both tolerated.
_HEADER = re.compile(r"Seq\s*No:?\s*(\d+)\s*[|—-]+\s*Archived\s+on\s+(\d{1,2})-\s*([A-Za-z]{3})-\s*(\d{4})\s*[|—-]+\s*(ISR\d{4,6})", re.I)


@dataclass
class ParsedRow:
    cells: list[str | None]     # None for "--"
    page: int


def _cells(rest: str) -> list[str | None]:
    cells: list[str | None] = []
    for match in _CELL.finditer(rest):
        if match.group(2) == "--":
            cells.append(None)
        else:
            cells.append(re.sub(r"\s+", " ", match.group(1)).strip())
    return cells


_FOOTER = re.compile(r"Page\s+\d+\s+of\s+\d+")


def split_pages(text: str) -> list[str]:
    """Pages by form feed; when the text has none, by the "Page k of n" footers.

    WDS text for some newer ISRs (P181456 seq 3, Oct 2026) arrives without form feeds, so every row would be
    "page 1". The footer each page ends with gives the same boundaries.
    """
    pages = text.split("\f")
    if len(pages) > 1:
        return pages
    marks = list(_FOOTER.finditer(text))
    if len(marks) < 2:
        return pages
    # Some extractions print the marker at the top of each page, some at the bottom. When the text before the
    # first marker is shorter than the text after the last one, the markers open pages (content follows each);
    # otherwise they close pages (content precedes each).
    lead, tail = text[: marks[0].start()], text[marks[-1].end():]
    if len(lead.strip()) <= len(tail.strip()):
        cuts = [m.start() for m in marks[1:]]
        bounds = list(zip([0] + cuts, cuts + [len(text)]))
        return [text[a:b] for a, b in bounds]
    ends = [m.end() for m in marks]
    starts = [0] + ends[:-1]
    return [text[a:b] for a, b in zip(starts, ends)] + ([text[ends[-1]:]] if text[ends[-1]:].strip() else [])


def find_row(text: str, label_pattern: str) -> ParsedRow | None:
    """First line starting with the label; cells are what follows it on that line."""
    pages = split_pages(text)
    for page_number, page in enumerate(pages, start=1):
        for line in page.split("\n"):
            match = re.match(rf"\s*{label_pattern}\s*(.*)$", line, re.I)
            if match:
                cells = _cells(match.group(1))
                if cells:
                    return ParsedRow(cells, page_number)
    return None


def parse_header(text: str) -> tuple[int | None, date | None, str | None]:
    """(sequence_number, archive_date, report_number) from the header line, or Nones."""
    match = _HEADER.search(text)
    if not match:
        return None, None, None
    sequence = int(match.group(1))
    try:
        archived = datetime.strptime(f"{match.group(2)}-{match.group(3)}-{match.group(4)}", "%d-%b-%Y").date()
    except ValueError:
        archived = None
    return sequence, archived, match.group(5)


def parse_isr(text: str) -> IsrExtraction:
    """Ratings from the text, with 'previous' = the cell before the last and page numbers from form feeds.
    Fields whose row is not found stay None (the LLM path can fill them; never guessed here)."""
    sequence, archived, _ = parse_header(text)
    values = {}
    for field, label in ROW_LABELS.items():
        row = find_row(text, label)
        if row is None:
            values[field] = RatingValue()
            continue
        current = row.cells[-1]
        previous = row.cells[-2] if len(row.cells) >= 2 else None
        values[field] = RatingValue(current=current, previous=previous, page=row.page)
    return IsrExtraction(report_date=archived, sequence_number=sequence, **values)


def report_number(text: str) -> str | None:
    return parse_header(text)[2]
