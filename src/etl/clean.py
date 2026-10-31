"""Cleaning rules for the silver layer (phase 02). Pure functions over plain Python values so they are
unit-tested on the laptop (tests/test_clean.py) and imported unchanged by notebooks/02_silver_gold.py.

Every rule here answers a gotcha listed in docs/DATA_SOURCES.md or a decision in docs/DECISIONS.md.
"""

from __future__ import annotations

import json
import re
from datetime import date

from src.etl.parsers import parse_amount, parse_date

# ---------------------------------------------------------------------------------------------
# IEG outcome ratings (D7, D31)
# ---------------------------------------------------------------------------------------------

OUTCOME_SCORES = {
    "Highly Satisfactory": 6,
    "Satisfactory": 5,
    "Moderately Satisfactory": 4,
    "Moderately Unsatisfactory": 3,
    "Unsatisfactory": 2,
    "Highly Unsatisfactory": 1,
}
SUCCESS_THRESHOLD = 4   # Moderately Satisfactory or better, IEG's own "satisfactory range"


def outcome_score(outcome: str | None) -> int | None:
    """'Moderately Satisfactory' -> 4. 'Not Rated', None or anything unknown -> None (kept visible)."""
    if outcome is None:
        return None
    return OUTCOME_SCORES.get(str(outcome).strip())


def is_successful(outcome: str | None) -> bool | None:
    score = outcome_score(outcome)
    return None if score is None else score >= SUCCESS_THRESHOLD


# ---------------------------------------------------------------------------------------------
# Projects API values
# ---------------------------------------------------------------------------------------------

def usd_millions(value) -> float | None:
    """'280,000,000' -> 280.0. Amounts are stored in USD millions, rounded to 3 decimals."""
    amount = parse_amount(value)
    return None if amount is None else round(amount / 1_000_000, 3)


def first_and_flag(values) -> tuple[str | None, bool]:
    """Projects API gives `countrycode` as a list. Return (first code, is_multi_country).
    A regional project ('Africa', code like '3A') has one code, so it is not multi-country."""
    if values is None:
        return None, False
    if isinstance(values, str):
        values = [values]
    values = [v for v in values if v]
    if not values:
        return None, False
    return values[0], len(values) > 1


def cdata_text(value) -> str | None:
    """`pdo` and `project_abstract` come back as {"cdata!": "text"}; older rows as plain strings."""
    if value is None:
        return None
    if isinstance(value, dict):
        value = value.get("cdata!") or next(iter(value.values()), None)
    text = str(value).strip()
    return text or None


def fiscal_year(day: date | None) -> int | None:
    """World Bank fiscal year runs July 1 to June 30: FY2024 = 2023-07-01 to 2024-06-30."""
    if day is None:
        return None
    return day.year + 1 if day.month >= 7 else day.year


def to_int(value) -> int | None:
    """'2010' / 2010.0 -> 2010; '' / None -> None (DS00053 sends evaluation_fy as a string)."""
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------
# Lessons (D30): one lesson row per enumerated item, otherwise the whole cell is one lesson
# ---------------------------------------------------------------------------------------------

# The lessons cell has no line breaks. Where IEG enumerated lessons, one of these markers appears
# in sequence: "(1) ... (2) ...", "(i) ... (ii) ...", "1. ... 2. ...", "Lesson 1 ... Lesson 2", or bullets.
_ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x")
_MARKER_PATTERNS = (
    ("paren_number", r"\((\d{1,2})\)\s*"),
    ("paren_roman", r"\(([ivx]{1,4})\)\s*"),
    ("lesson_word", r"Lesson\s+(\d{1,2})\s*[:.\-]?\s*"),
    ("number_dot", r"(?:(?<=^)|(?<=[.;:]\s)|(?<=[.;:]))(\d{1,2})\.\s+(?=[A-Z])"),
    ("bullet", r"(•)\s*"),
)
MIN_LESSON_CHARS = 40     # a split part shorter than this is a label, not a lesson
MIN_INTRO_CHARS = 200     # text before the first marker is kept only if it is long enough to be a lesson


def _marker_values_in_order(name: str, values: list[str]) -> bool:
    """True when the markers run 1, 2, 3 ... (or i, ii, iii ...), which is what a real list does."""
    if name == "bullet":
        return len(values) >= 2
    if name == "paren_roman":
        return [v.lower() for v in values] == list(_ROMAN[:len(values)])
    return [int(v) for v in values] == list(range(1, len(values) + 1))


def split_lessons(text: str | None) -> list[str]:
    """Split an evaluation's lessons cell into individual lessons.

    Rules: try each marker pattern; accept the first whose markers appear at least twice, in order,
    and whose parts are all at least MIN_LESSON_CHARS long. Text before the first marker (usually
    "The ICR Review selected the following lessons:") is dropped unless it is MIN_INTRO_CHARS or longer.
    If no pattern fits, the whole cell is one lesson. The text itself is never edited.
    """
    if text is None:
        return []
    text = str(text).strip()
    if not text:
        return []
    for name, pattern in _MARKER_PATTERNS:
        matches = list(re.finditer(pattern, text))
        if len(matches) < 2 or not _marker_values_in_order(name, [m.group(1) for m in matches]):
            continue
        parts = []
        intro = text[:matches[0].start()].strip()
        if len(intro) >= MIN_INTRO_CHARS:
            parts.append(intro)
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            parts.append(text[match.end():end].strip())
        if all(len(part) >= MIN_LESSON_CHARS for part in parts):
            return parts
    return [text]


# ---------------------------------------------------------------------------------------------
# Contracts and time to first contract (D21, D25)
# ---------------------------------------------------------------------------------------------

CONTRACTS_START = date(2019, 7, 1)   # DS00005 covers contracts signed since FY2020

EVENT_FIRST_CONTRACT = 1
EVENT_CLOSED_WITHOUT_CONTRACT = 2
EVENT_CENSORED = 0

CLOSED_STATUSES = {"Closed", "Dropped"}


def time_to_first_contract(approval_date: date | None, first_signing_date: date | None,
                           closing_date: date | None, status: str | None,
                           today: date) -> tuple[int | None, int | None]:
    """(days, event_type) for one project, or (None, None) when it is out of scope.

    Scope: approved on or after CONTRACTS_START (earlier projects would be left-truncated).
    event 1: a contract was signed -> days from approval to first signing.
    event 2: closed/dropped (or closing date passed) with no contract -> days to closing (competing risk).
    event 0: still active with no contract -> days to today (censored).
    A signing dated before approval counts as day 0 (advance contracting), not a negative number.
    """
    if approval_date is None or approval_date < CONTRACTS_START:
        return None, None
    if first_signing_date is not None:
        return max(0, (first_signing_date - approval_date).days), EVENT_FIRST_CONTRACT
    is_closed = (status in CLOSED_STATUSES) or (closing_date is not None and closing_date < today)
    if is_closed:
        end = closing_date if closing_date is not None else today
        return max(0, (end - approval_date).days), EVENT_CLOSED_WITHOUT_CONTRACT
    return max(0, (today - approval_date).days), EVENT_CENSORED


def normalize_label(value: str | None) -> str | None:
    """Trim and collapse whitespace in category/method strings; empty -> None."""
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


__all__ = [
    "OUTCOME_SCORES", "SUCCESS_THRESHOLD", "outcome_score", "is_successful", "usd_millions", "first_and_flag",
    "cdata_text", "fiscal_year", "to_int", "split_lessons", "CONTRACTS_START", "time_to_first_contract",
    "normalize_label", "parse_amount", "parse_date", "GP_RENAMES", "current_global_practice",
    "SECTOR_TO_GP", "global_practice_from_sectors", "dominant_major_sector",
]


# ---------------------------------------------------------------------------------------------
# Global Practice names (D26): DS00053 has the current names, the lessons file mostly the old ones
# ---------------------------------------------------------------------------------------------

GP_RENAMES = {
    "Agriculture and Food": "Farming and Agribusiness",
    "Digital Development": "Digital & AI",
    "Transport": "Transport and Logistics",
    "Energy & Extractives": "Energy",
    "Urban, Resilience and Land": "Urban, Subnational Finance, Tourism, and Disaster Management",
    "Urban, Subnational Finance, Disaster Management, Tourism": "Urban, Subnational Finance, Tourism, and Disaster Management",
    "Social Protection & Jobs": "Social Policy",
    "Health": "Health, Nutrition & Population",
    "Environment": "Environment, Natural Resources & the Blue Economy",
}


# Major sector -> Global Practice (D41). Only IEG-rated projects carry a GP in the ratings data, so projects
# approved since FY2020 (the contract benchmark cohort) need one from their sectors instead. Keys cover both
# spellings seen: the projects API ("Water, Sanitation and Waste Management") and the contracts dataset's
# `project_global_practice` field ("Water/Sanit/Waste", semicolon-separated). "Public Administration" is left
# unmapped on purpose: it goes to Governance, Urban or Social depending on the project, and a wrong GP is
# worse than none for a benchmark.
SECTOR_TO_GP = {
    "Agriculture, Fishing and Forestry": "Farming and Agribusiness", "Agriculture": "Farming and Agribusiness",
    "Water, Sanitation and Waste Management": "Water", "Water/Sanit/Waste": "Water",
    "Information and Communications Technologies": "Digital & AI", "Info & Communication": "Digital & AI",
    "Education": "Education",
    "Health": "Health, Nutrition & Population",
    "Energy and Extractives": "Energy", "Energy & Extractives": "Energy",
    "Transportation": "Transport and Logistics",
    "Social Protection": "Social Policy",
    "Financial Sector": "Finance, Competitiveness and Innovation",
    "Industry, Trade and Services": "Finance, Competitiveness and Innovation", "Industry & Trade/Ser": "Finance, Competitiveness and Innovation",
}


_FY_PREFIX = re.compile(r"^FY\d{2}\s*-\s*")


def _as_list(value) -> list:
    """Spark hands nested JSON to pandas as numpy arrays (and `arr or []` raises), so coerce to a list."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return list(value)
    if hasattr(value, "tolist"):
        return list(value.tolist())
    return [value]


def _as_dict(value) -> dict:
    """A plain dict, a Spark Row (has asDict) or anything else (-> empty)."""
    if isinstance(value, dict):
        return value
    if hasattr(value, "asDict"):
        return value.asDict()
    return {}


def dominant_major_sector(major_sectors) -> tuple[str | None, float | None]:
    """The major sector with the largest summed share, from the v3 API's `major_sectors` field
    ([{"major_sector": {"major_sector_name": "FY17 - Agriculture...", "sectors": [{"sector_percent": "60.0"}, ...]}}]).
    Returns (name without the "FY17 - " prefix, percent). The v2 field `mjsector_namecode` is NOT ordered by
    share (P158364 lists Transportation first for a 19% roads component), which is why this exists (D41)."""
    if major_sectors is None or isinstance(major_sectors, float):
        return None, None
    if isinstance(major_sectors, str):
        try:
            major_sectors = json.loads(major_sectors)
        except ValueError:
            return None, None
    totals: dict[str, float] = {}
    for item in _as_list(major_sectors):
        item = _as_dict(item)
        block = _as_dict(item.get("major_sector", item))
        name = _FY_PREFIX.sub("", str(block.get("major_sector_name") or "")).strip()
        if not name:
            continue
        share = 0.0
        for sector in _as_list(block.get("sectors")):
            try:
                share += float(_as_dict(sector).get("sector_percent") or 0)
            except (TypeError, ValueError):
                continue
        totals[name] = totals.get(name, 0.0) + share
    if not totals:
        return None, None
    name = max(totals, key=lambda n: (totals[n], n))
    return name, round(totals[name], 1)


def global_practice_from_sectors(sectors) -> str | None:
    """First mapped major sector wins (the lists are ordered by share). Accepts a list, a JSON-encoded list
    or a semicolon-separated string; None when nothing maps."""
    if sectors is None or (isinstance(sectors, float) and sectors != sectors):   # NaN from pandas
        return None
    if isinstance(sectors, str):
        text = sectors.strip()
        if text.startswith("["):
            try:
                sectors = json.loads(text)
            except ValueError:
                sectors = [text]
        else:
            sectors = text.split(";")
    for sector in sectors:
        gp = SECTOR_TO_GP.get(str(sector).strip())
        if gp:
            return gp
    return None


def current_global_practice(name: str | None) -> str | None:
    """Map an old GP name to the current one; names not in the table (Water, Education, ...) pass through."""
    if name is None:
        return None
    text = str(name).strip()
    if not text:
        return None
    return GP_RENAMES.get(text, text)
