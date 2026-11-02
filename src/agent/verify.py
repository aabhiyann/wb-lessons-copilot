"""Deterministic verification of a synthesized draft (phase 05, D15, D19).

Checks, in order: every finding has at least one citation; every citation exists among the evidence
chunks, change events or benchmark rows the model was given; nothing cited is dated after the as-of date;
no outcome rating word appears for a project whose outcome is not in the data (or is masked); every
`observed` finding quotes values that exist in the data (a rating, a share, a count or a change event).
Pure functions: the node wraps them, tests hit them directly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

RATING_WORDS = ("Highly Satisfactory", "Satisfactory", "Moderately Satisfactory", "Moderately Unsatisfactory",
                "Unsatisfactory", "Highly Unsatisfactory")
_PROJECT_ID = re.compile(r"\bP\d{6}\b")
_RATING = re.compile("|".join(re.escape(w) for w in sorted(RATING_WORDS, key=len, reverse=True)))
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
# Dates are checked as whole dates, not as the digits they are made of: without this, "2023-08-28" in a
# finding failed as "values not in the data: ['08', '28']" (seen in the first live 05_agent run, Oct 31).
_ISO_DATE = re.compile(r"\b(?:19|20)\d{2}-\d{2}-\d{2}\b")
_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
_MONTH_DATE = re.compile(rf"\b(?:\d{{1,2}}(?:st|nd|rd|th)?\s+)?{_MONTH}\s*(?:\d{{1,2}}(?:st|nd|rd|th)?,?\s*)?(?:19|20)\d{{2}}\b")
# "2023/08/28", "28/08/2023", "28.08.2023", "2023-08" and "08/2023": date-shaped, so their digits are not values.
_OTHER_DATE = re.compile(r"\b(?:19|20)\d{2}[/.]\d{1,2}[/.]\d{1,2}\b|\b\d{1,2}[/.]\d{1,2}[/.](?:19|20)\d{2}\b|\b(?:19|20)\d{2}-\d{2}\b|\b\d{1,2}/(?:19|20)\d{2}\b")
# "event:P176543:2", "proc:P155235", "bench:time_to_first_contract", "icrr:34127305:2": a citation id written in the text.
_CITATION_TOKEN = re.compile(r"\b(?:event|proc|bench|icrr|icr|lesson|nco|restructuring|isr):[A-Za-z0-9_:-]+")


@dataclass
class Context:
    """Everything verify may check a draft against."""
    evidence: dict[str, dict]                 # chunk_id -> chunk (text, project_id, doc_date, outcome ...)
    change_events: dict[str, dict] = field(default_factory=dict)   # event_id -> event
    benchmark_rows: dict[str, dict] = field(default_factory=dict)  # row_id -> row (procurement / benchmark)
    project_outcomes: dict[str, str | None] = field(default_factory=dict)   # project_id -> outcome as known at as-of
    history_ratings: dict[str, set[str]] = field(default_factory=dict)      # related project -> ISR rating values seen
    history_dates: set[str] = field(default_factory=set)                    # ISR report dates of related projects
    base_rates: dict = field(default_factory=dict)
    as_of_date: date | None = None


def _dated_after(item: dict, as_of: date) -> bool:
    for key in ("doc_date", "current_date", "report_date", "last_signing_date"):
        value = item.get(key)
        if value:
            try:
                if date.fromisoformat(str(value)[:10]) > as_of:
                    return True
            except ValueError:
                continue
    return False


def _observed_values(context: Context) -> set[str]:
    """Strings an `observed` finding may quote: rating words, change values, base-rate numbers, benchmark numbers."""
    values: set[str] = set()
    for outcome in context.project_outcomes.values():
        if outcome:
            values.add(outcome)
    for event in context.change_events.values():
        for key in ("previous_value", "current_value"):
            if event.get(key):
                values.add(str(event[key]))
    for row in list(context.benchmark_rows.values()) + [context.base_rates]:
        for value in (row or {}).values():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                values.update(_number_forms(value))
            elif isinstance(value, str) and _numeric_string(value) is not None:
                # SQL rows arrive with every value as a string ("43", "27390.88", "1.1644717320000004E7"), so a
                # number quoted from a procurement precedent was never observable before Nov 1 (D43).
                values.add(value)
                values.update(_number_forms(_numeric_string(value)))
            elif isinstance(value, dict):
                for key, inner in value.items():
                    values.update(re.findall(r"\d+", str(key)))     # horizon labels like "6m", "12m"
                    if isinstance(inner, (int, float)) and not isinstance(inner, bool):
                        values.update(_number_forms(inner))
    return values


def _number_forms(value) -> set[str]:
    """The ways a model may legitimately write a number from the data: as is, and for a share in [0, 1] as a
    percentage rounded to the unit or to one decimal (0.576 -> "58" and "57.6"; the one-decimal form was
    wrongly rejected in the Oct 31 live run)."""
    forms = {_fmt(value), _fmt(round(value)), _fmt(round(value, 1)), _fmt(round(value, 2))}
    if 0 <= value <= 1:
        forms.add(_fmt(round(value * 100)))
        forms.add(_fmt(round(value * 100, 1)))
    # Amounts: 197,820,000 may be written "197.82 million", "198 million" or "197,820 thousand". The first eval
    # run (Oct 31) rejected 13 of 21 first drafts over such forms taken straight from the procurement rows.
    if abs(value) >= 1_000:
        for divisor in (1_000, 1_000_000, 1_000_000_000):
            scaled = value / divisor
            if abs(scaled) >= 0.1:
                forms.update({_fmt(round(scaled)), _fmt(round(scaled, 1)), _fmt(round(scaled, 2))})
    return forms


_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")


def _normalize_text(text: str) -> str:
    """Models write "2019‑07‑01" with a non-breaking hyphen (U+2011) and "1,500,000" with separators; both
    broke the whole-date and whole-number checks in the first eval run (Oct 31). Dashes become '-', and the
    separators inside numbers are removed."""
    return _THOUSANDS.sub("", text.translate(_DASHES))


BENCHMARK_ID = "bench:time_to_first_contract"


_BARE_PROJECT_ID = re.compile(r"^P\d{6}$")


def normalize_citations(findings: list[dict], known_ids: set[str], by_project: dict[str, list[str]] | None = None) -> list[dict]:
    """Repair the two citation shorthands seen in practice, both unambiguous:
    - a bare "bench" for the benchmark row (eval run 1);
    - a bare project id where exactly one citable item of that project was in the input, for example "P144140"
      for the procurement row "proc:P144140" (9 of the 13 failing first drafts in eval run 4 cited a project id;
      live on Nov 2 the same slip cost a retry). With two or more items for that project the id stays as written
      and fails verification, because guessing which one the model meant is not a repair.
    Anything else is left alone for verify to judge. Returns new dicts; the input is not changed."""
    repaired = []
    for finding in findings:
        citations = []
        for c in finding.get("citations") or []:
            if c == "bench" and BENCHMARK_ID in known_ids:
                c = BENCHMARK_ID
            elif by_project and _BARE_PROJECT_ID.match(c) and c not in known_ids and len(by_project.get(c) or []) == 1:
                c = by_project[c][0]
            citations.append(c)
        repaired.append({**finding, "citations": citations})
    return repaired


def _observed_dates(context: Context) -> set[str]:
    """ISO dates an `observed` finding may quote: any date-shaped string in the events, benchmark rows,
    base rates or cited evidence (report dates, change dates, document dates, the as-of date)."""
    dates: set[str] = set()
    rows = list(context.change_events.values()) + list(context.benchmark_rows.values()) + list(context.evidence.values()) + [context.base_rates]
    for row in rows:
        for value in (row or {}).values():
            if isinstance(value, str):
                # a date field, or a date written inside a text field such as the benchmark's coverage note
                # ("Projects approved on or after 2019-07-01 only"; flagged in eval run 4, bt_P117449)
                dates.update(_ISO_DATE.findall(value))
            elif isinstance(value, date):
                dates.add(value.isoformat())
    if context.as_of_date:
        dates.add(context.as_of_date.isoformat())
    dates.update(context.history_dates)   # an ISR's report date is a fact even when no rating changed in it
    return dates


def _numeric_string(value: str) -> float | None:
    """The number a SQL string value holds, or None (dates and labels are not numbers)."""
    text = value.strip()
    if not text or _ISO_DATE.fullmatch(text[:10]) or len(text) > 32:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if number == number and abs(number) != float("inf") else None


def _fmt(value) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def verify_draft(findings: list[dict], context: Context) -> tuple[list[str], list[int]]:
    """Return (problems, indexes of findings that fail). A finding fails on a missing/unknown/late citation,
    an unsupported rating claim, or (for `observed`) a number/rating that is not in the data."""
    problems: list[str] = []
    failing: set[int] = set()
    known_ids = set(context.evidence) | set(context.change_events) | set(context.benchmark_rows)
    observable = _observed_values(context)
    observable_dates = _observed_dates(context)

    for index, finding in enumerate(findings):
        label = f"finding {index + 1} ({finding.get('type')})"
        citations = finding.get("citations") or []
        if not citations:
            problems.append(f"{label}: no citations")
            failing.add(index)
            continue
        for cid in citations:
            if cid not in known_ids:
                problems.append(f"{label}: citation {cid!r} is not in the evidence given")
                failing.add(index)
            else:
                item = context.evidence.get(cid) or context.change_events.get(cid) or context.benchmark_rows.get(cid)
                if context.as_of_date and _dated_after(item, context.as_of_date):
                    problems.append(f"{label}: citation {cid!r} is dated after the as-of date {context.as_of_date}")
                    failing.add(index)
        text = _normalize_text(finding.get("text") or "")
        # A rating word is read as a claim about the nearest project ID, and must match what the data says about
        # that project. ISR ratings of a related project (its timeline) are facts in the data too, not outcome claims.
        for match in _RATING.finditer(text):
            word, pid = match.group(0), _rating_subject(text, match)
            if pid is None or pid not in context.project_outcomes or word in context.history_ratings.get(pid, ()):
                continue
            known = context.project_outcomes[pid]
            if known in (None, "unknown"):
                problems.append(f"{label}: claims a rating ({word}) for {pid}, whose outcome is unknown as of the as-of date")
                failing.add(index)
            elif word != known:
                problems.append(f"{label}: says {pid} was rated {word}, data says {known}")
                failing.add(index)
        if finding.get("basis") == "observed":
            ratings = set(_RATING.findall(text))
            # Whole dates first: an ISO date must be one the data holds; month-name dates ("28 August 2023",
            # "Sept. 2022") are removed so their day numbers are not mistaken for quoted values.
            iso_dates = set(_ISO_DATE.findall(text))
            bad_dates = iso_dates - observable_dates
            if bad_dates:
                problems.append(f"{label}: observed finding quotes dates not in the data: {sorted(bad_dates)}")
                failing.add(index)
            # Citation ids ("event:P176543:2"), project IDs and dates in any common written form are removed
            # before numbers are read: their digits are not quoted values. The old rule skipped any six-digit
            # number as a possible ID, which let a derived "270,807 USD" pass (Nov 1).
            stripped = _CITATION_TOKEN.sub(" ", text)
            stripped = _PROJECT_ID.sub(" ", stripped)
            without_dates = _MONTH_DATE.sub(" ", _OTHER_DATE.sub(" ", _ISO_DATE.sub(" ", stripped)))
            numbers = set(_NUMBER.findall(without_dates.replace("%", "")))
            quoted = ratings | numbers
            unsupported = {q for q in quoted if q not in observable}
            unsupported = {q for q in unsupported if not re.fullmatch(r"(19|20)\d{2}", q)}   # years are fine
            if quoted and unsupported:
                problems.append(f"{label}: observed finding quotes values not in the data: {sorted(unsupported)}")
                failing.add(index)
    return problems, sorted(failing)


_RATING_WINDOW = 120


def _rating_subject(text: str, rating: re.Match) -> str | None:
    """The project ID a rating word is about: the nearest ID within ~120 characters (the one before it on a tie).
    Before D43 every ID in the window was treated as the subject, so "P1 failed while P2 was rated Satisfactory"
    was read as a claim about P1 as well."""
    best, best_distance = None, _RATING_WINDOW + 1
    for match in _PROJECT_ID.finditer(text):
        distance = max(match.start() - rating.end(), rating.start() - match.end(), 0)
        if distance < best_distance:
            best, best_distance = match.group(0), distance
    return best
