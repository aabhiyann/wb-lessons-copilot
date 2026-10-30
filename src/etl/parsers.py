"""Small pure parsers for the quirks listed in docs/DATA_SOURCES.md. Used by the laptop
scripts (phase 01) and the bronze-to-silver notebook (phase 02), and covered by tests/test_parsers.py.
"""

from __future__ import annotations

import re
from datetime import date, datetime

# The Projects API gives `boardapprovaldate` as ISO ("2024-12-19T00:00:00Z") but `closingdate`
# as US style ("12/31/2030 12:00:00 AM"). Finances One gives "01-Aug-2019". Try each in turn.
_DATE_FORMATS = ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%m/%d/%Y %I:%M:%S %p",
                 "%m/%d/%Y", "%d-%b-%Y")


def parse_amount(value) -> float | None:
    """'280,000,000' -> 280000000.0; '' / None / 'N/A' -> None. Numbers pass through."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[,\s$]", "", str(value))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_date(value) -> date | None:
    """Parse any of the date formats the three APIs use. Unknown or empty -> None."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_isr_sequence(title: str | None) -> int | None:
    """ISR titles end in 'Sequence No : 04'. Return 4; None when the title has no sequence."""
    if not title:
        return None
    match = re.search(r"Sequence\s*No\s*:?\s*(\d+)", title, flags=re.IGNORECASE)
    return int(match.group(1)) if match else None
