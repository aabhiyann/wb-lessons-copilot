"""Chunking for the knowledge index (phase 03). Pure Python, unit-tested in tests/test_chunking.py.

# Plan
1. Clean a document's text: collapse whitespace, drop page numbers and lines that repeat like
   headers/footers, drop "FOR OFFICIAL USE ONLY".
2. Split into sections on heading lines. Two ICR templates exist (pre-2018 "ASSESSMENT OF OUTCOMES",
   2018+ "OUTCOME"; patterns below were written from 462 real ICRs and 509 ICR Reviews downloaded on
   Oct 30 2026), plus the numbered ICR Review template ("13. Lessons"). Table-of-contents lines (dots or
   a trailing page number) are ignored.
3. Keep only the narrative sections worth retrieving (D34), then cut each into chunks of about 300 to
   500 tokens on paragraph boundaries with a one-sentence overlap, never across a section.
4. Dedupe: an ICR Review's "Lessons" section repeats the IEG lesson rows; drop review chunks whose text
   is mostly contained in the project's lesson texts (character shingles, so run-together words in the
   lessons file still match).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

# ---------------------------------------------------------------------------------------------
# Section patterns. Each heading regex matches a whole (stripped, upper-cased) heading line after the
# numbering prefix is removed. Order matters only for readability; the first match wins.
# ---------------------------------------------------------------------------------------------

ICR_SECTIONS = (
    ("context", r"PROJECT CONTEXT,? (AND )?DEVELOPMENT OBJECTIVES.*|CONTEXT AT APPRAISAL"),
    ("key_factors", r"KEY FACTORS (AFFECTING|THAT AFFECTED) IMPLEMENTATION.*"),
    ("outcome", r"ASSESSMENT OF OUTCOMES?|OUTCOME"),
    ("risk_to_do", r"(ASSESSMENT OF )?RISK TO DEVELOPMENT OUTCOME"),
    ("bank_performance", r"ASSESSMENT OF BANK AND BORROWER PERFORMANCE|BANK PERFORMANCE"),
    ("me_quality", r"QUALITY OF MONITORING AND EVALUATION.*|MONITORING AND EVALUATION \(M&E\)"),
    ("compliance", r"ENVIRONMENTAL, SOCIAL,? AND FIDUCIARY COMPLIANCE"),
    ("lessons", r"LESSONS( LEARNED)?( AND RECOMMENDATIONS)?|LESSONS LEARNED AND RECOMMENDATIONS"),
    # The data sheet comes first and is followed by the body, so it must not be "sticky" like the annexes.
    ("data_sheet", r"DATA SHEET|RESULTS FRAMEWORK ANALYSIS"),
    ("annex", r"ANNEX(ES)?\b.*|COMMENTS ON ISSUES RAISED BY.*|LIST OF SUPPORTING DOCUMENTS"),
)

ICRR_SECTIONS = (
    ("project_data", r"PROJECT DATA|COMMENTS ON PROJECT COST.*"),
    ("objectives", r"PROJECT OBJECTIVES AND COMPONENTS"),
    ("relevance", r"RELEVANCE OF OBJECTIVES.*"),
    ("efficacy", r"ACHIEVEMENT OF OBJECTIVES.*"),
    ("efficiency", r"EFFICIENCY"),
    ("outcome", r"OUTCOME"),
    ("risk_to_do", r"(RATIONALE FOR )?RISK TO DEVELOPMENT OUTCOME( RATING)?"),
    ("bank_performance", r"ASSESSMENT OF BANK PERFORMANCE"),
    ("borrower_performance", r"ASSESSMENT OF BORROWER PERFORMANCE"),
    ("me_quality", r"M&E DESIGN, IMPLEMENTATION,? & UTILIZATION"),
    ("other_issues", r"OTHER ISSUES"),
    ("ratings", r"RATINGS"),
    ("lessons", r"LESSONS"),
    ("icr_quality", r"COMMENTS ON QUALITY OF ICR"),
)

# What goes into the index (D34). Everything else in a document is dropped before chunking.
# ICR "outcome" is left out: it is the largest section (about 10,000 chunks over 539 ICRs, mostly
# indicator-by-indicator discussion) and the ICR Review covers outcome, efficacy and efficiency concisely.
ICR_KEEP = ("key_factors", "risk_to_do", "bank_performance", "me_quality", "lessons")
ICRR_KEEP = ("objectives", "relevance", "efficacy", "efficiency", "outcome", "risk_to_do", "bank_performance",
             "borrower_performance", "me_quality", "other_issues", "lessons")

TARGET_TOKENS = 400
MAX_TOKENS = 500
MIN_SECTION_CHARS = 200        # shorter "sections" are table-of-contents remnants or bare headings
HEADING_MAX_CHARS = 90
_NUMBERING = re.compile(r"^(?:[IVX]{1,4}\.|[A-H]\.|\d{1,2}(?:\.\d+)*\.?)\s+")
_TOC_LINE = re.compile(r"\.{3,}|\s\d{1,3}$")
_ANNEX_HEADING = re.compile(r"^ANNEX(ES)?\s*\d*[A-Z]?\s*[.:\-–]?\s+[A-Z]\S*", re.I)


def estimate_tokens(text: str) -> int:
    """About 4 characters per token for English prose; good enough to size chunks."""
    return max(1, round(len(text) / 4))


# ---------------------------------------------------------------------------------------------
# 1. Cleaning
# ---------------------------------------------------------------------------------------------

def clean_text(text: str) -> str:
    """Normalize whitespace and drop boilerplate lines. Keeps paragraph breaks (blank lines)."""
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.replace("\r", "").split("\n")]
    # Lines that repeat 5+ times in one document and are short are running headers/footers.
    repeated = {line for line, count in Counter(l for l in lines if l).items() if count >= 5 and len(line) <= 80}
    kept = []
    for line in lines:
        if line in repeated or line == "FOR OFFICIAL USE ONLY" or re.fullmatch(r"(page\s*)?[-–]?\s*\d{1,3}\s*[-–]?", line, re.I):
            continue
        kept.append(line)
    text = "\n".join(kept)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------------------------
# 2. Sections
# ---------------------------------------------------------------------------------------------

@dataclass
class Section:
    key: str
    heading: str
    text: str


def match_heading(line: str, patterns) -> str | None:
    """Return the section key when `line` is a heading line for one of the patterns."""
    stripped = line.strip()
    if not stripped or len(stripped) > HEADING_MAX_CHARS or _TOC_LINE.search(stripped):
        return None
    body = _NUMBERING.sub("", stripped).strip(" .:").upper()
    for key, pattern in patterns:
        if re.fullmatch(pattern, body):
            # "Annex 2." alone or "82. Annex 7 provides a summary" are body text that mentions an annex;
            # a real annex heading starts the line with ANNEX and carries a title.
            if key == "annex" and body.startswith("ANNEX") and not _ANNEX_HEADING.match(stripped):
                return None
            return key
    return None


def split_sections(text: str, patterns) -> list[Section]:
    """Cut `text` at heading lines. Text before the first heading is the 'front_matter' section.
    Sections shorter than MIN_SECTION_CHARS are dropped (table-of-contents remnants, bare headings)."""
    sections: list[Section] = []
    current_key, current_heading, buffer = "front_matter", "", []
    lessons_seen = False   # annexes are sticky only after the lessons section, where real annexes start

    def flush():
        body = "\n".join(buffer).strip()
        if len(body) >= MIN_SECTION_CHARS:
            sections.append(Section(current_key, current_heading, body))

    for line in text.split("\n"):
        key = match_heading(line, patterns)
        # Once in the annexes, stay there: the borrower's own ICR (an annex) repeats headings like
        # "Lessons Learned", and only another ANNEX heading can follow an annex in the real template.
        if key and current_key == "annex" and key != "annex" and lessons_seen:
            key = None
        if key:
            flush()
            current_key, current_heading, buffer = key, line.strip(), []
            if key == "lessons":
                lessons_seen = True
        else:
            buffer.append(line)
    flush()
    return sections


# ---------------------------------------------------------------------------------------------
# 3. Chunks
# ---------------------------------------------------------------------------------------------

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\"'])")


def split_sentences(paragraph: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(paragraph.strip()) if s]


def _pack(units: list[str], target: int, maximum: int) -> list[str]:
    """Greedy packing of text units into chunks of about `target` tokens, never over `maximum`
    unless a single unit is itself longer (then it stands alone)."""
    chunks, current, current_tokens = [], [], 0
    for unit in units:
        tokens = estimate_tokens(unit)
        if current and (current_tokens + tokens > maximum or current_tokens >= target):
            chunks.append(" ".join(current))
            current, current_tokens = [], 0
        current.append(unit)
        current_tokens += tokens
    if current:
        chunks.append(" ".join(current))
    return chunks


def chunk_text(text: str, target_tokens: int = TARGET_TOKENS, max_tokens: int = MAX_TOKENS,
               overlap_sentences: int = 1) -> list[str]:
    """Paragraph-first packing: paragraphs are the units; a paragraph longer than `max_tokens` is split
    into sentences first. Each chunk after the first starts with the last sentence(s) of the previous
    one, so a point that straddles a boundary is still readable in both."""
    paragraphs = [re.sub(r"\s*\n\s*", " ", p).strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    units: list[str] = []
    for paragraph in paragraphs:
        if estimate_tokens(paragraph) > max_tokens:
            units.extend(_pack(split_sentences(paragraph), target_tokens, max_tokens))
        else:
            units.append(paragraph)
    chunks = _pack(units, target_tokens, max_tokens)
    if overlap_sentences <= 0 or len(chunks) < 2:
        return chunks
    with_overlap = [chunks[0]]
    for previous, chunk in zip(chunks, chunks[1:]):
        tail = split_sentences(previous)[-overlap_sentences:]
        with_overlap.append(" ".join(tail + [chunk]))
    return with_overlap


@dataclass
class Chunk:
    chunk_id: str
    section: str
    text: str
    n_tokens: int
    index: int


def chunk_document(doc_id: str, source_type: str, text: str, *, keep: tuple[str, ...] | None = None,
                   target_tokens: int = TARGET_TOKENS, max_tokens: int = MAX_TOKENS) -> list[Chunk]:
    """Clean -> sections -> chunks for one ICR ('icr') or ICR Review ('icrr'). `chunk_id` is
    `<source_type>:<doc_id>:<n>` with n counting over the whole document, so IDs are stable across runs
    as long as the text and the rules don't change."""
    patterns = ICR_SECTIONS if source_type == "icr" else ICRR_SECTIONS
    keep = keep if keep is not None else (ICR_KEEP if source_type == "icr" else ICRR_KEEP)
    chunks: list[Chunk] = []
    for section in split_sections(clean_text(text), patterns):
        if section.key not in keep:
            continue
        for piece in chunk_text(section.text, target_tokens, max_tokens):
            n = len(chunks)
            chunks.append(Chunk(f"{source_type}:{doc_id}:{n}", section.key, piece, estimate_tokens(piece), n))
    return chunks


# ---------------------------------------------------------------------------------------------
# 4. Dedupe against IEG lesson rows
# ---------------------------------------------------------------------------------------------

def _normalize(text: str) -> str:
    # Drop everything but letters and digits: the lessons file has words run together
    # ("thefollowing"), so comparing with spaces removed on both sides is what makes them match.
    return re.sub(r"[^a-z0-9]", "", text.lower())


def shingles(text: str, size: int = 20) -> set[str]:
    normalized = _normalize(text)
    if len(normalized) < size:
        return {normalized} if normalized else set()
    return {normalized[i:i + size] for i in range(len(normalized) - size + 1)}


def containment(chunk_text_: str, reference_text: str, size: int = 20) -> float:
    """Share of the chunk's character shingles that also appear in the reference text (0 to 1)."""
    chunk_shingles = shingles(chunk_text_, size)
    if not chunk_shingles:
        return 0.0
    reference_shingles = shingles(reference_text, size)
    return len(chunk_shingles & reference_shingles) / len(chunk_shingles)


DEDUPE_THRESHOLD = 0.6


def drop_duplicate_lesson_chunks(chunks: list[Chunk], lesson_texts: list[str],
                                 threshold: float = DEDUPE_THRESHOLD) -> tuple[list[Chunk], list[Chunk]]:
    """Return (kept, dropped): 'lessons' chunks mostly contained in the project's IEG lesson rows are dropped."""
    if not lesson_texts:
        return chunks, []
    reference = " ".join(lesson_texts)
    kept, dropped = [], []
    for chunk in chunks:
        if chunk.section == "lessons" and containment(chunk.text, reference) >= threshold:
            dropped.append(chunk)
        else:
            kept.append(chunk)
    return kept, dropped


# ---------------------------------------------------------------------------------------------
# 5. History documents (phase 03b): ISRs, restructuring papers, cancellation notes
# ---------------------------------------------------------------------------------------------

ISR_SECTIONS = (
    ("key_dates", r"KEY DATES"),
    ("status", r"IMPLEMENTATION STATUS AND KEY DECISIONS"),
    ("risks", r"RISKS?"),
    ("results", r"RESULTS"),
    ("data", r"DATA"),
)
ISR_KEEP = ("status", "risks")                 # the narrative; the results block is indicator tables

RESTRUCTURING_SECTIONS = (
    ("front", r"BASIC DATA|OPERATION STATUS|TABLE OF CONTENTS"),
    ("rationale", r"PROJECT STATUS AND RATIONALE FOR RESTRUCTURING"),
    ("changes", r"DESCRIPTION OF PROPOSED CHANGES"),
    ("tables", r"PROPOSED CHANGES|DETAILED CHANGE\(S\)|DETAILED CHANGES"),
)
RESTRUCTURING_KEEP = ("rationale", "changes")

NCO_SECTIONS = (
    ("data_sheet", r"DATA SHEET|BASIC DATA|RATINGS SUMMARY|ISR RATINGS"),
    ("context", r"PROJECT CONTEXT AND DEVELOPMENT OBJECTIVES"),
    ("key_factors", r"KEY FACTORS LEADING TO CANCELLATION"),
    ("bank_performance", r"BANK PERFORMANCE"),
    ("lessons", r"LESSONS AND RECOMMENDATIONS|LESSONS( LEARNED)?"),
    ("annex", r"ANNEX(ES)?\b.*|TASK TEAM MEMBERS|STAFF TIME AND COST"),
)
NCO_KEEP = ("context", "key_factors", "bank_performance", "lessons")

HISTORY_PROFILES = {
    "isr": (ISR_SECTIONS, ISR_KEEP),
    "restructuring": (RESTRUCTURING_SECTIONS, RESTRUCTURING_KEEP),
    "nco": (NCO_SECTIONS, NCO_KEEP),
}


def chunk_history_document(doc_id: str, source_type: str, text: str, *, target_tokens: int = TARGET_TOKENS,
                           max_tokens: int = MAX_TOKENS) -> list[Chunk]:
    """Same pipeline as chunk_document for ISR / restructuring / cancellation-note text. ISR pages are
    separated by form feeds, which clean_text keeps as paragraph breaks."""
    patterns, keep = HISTORY_PROFILES[source_type]
    chunks: list[Chunk] = []
    for section in split_sections(clean_text(text.replace("\f", "\n\n")), patterns):
        if section.key not in keep:
            continue
        for piece in chunk_text(section.text, target_tokens, max_tokens):
            n = len(chunks)
            chunks.append(Chunk(f"{source_type}:{doc_id}:{n}", section.key, piece, estimate_tokens(piece), n))
    return chunks
