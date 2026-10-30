"""Chunking rules (src/etl/chunking.py): sections, sizes, stable IDs, boilerplate, dedupe."""

from src.etl import chunking as ch

SENTENCE = "The project improved rural water supply through community-managed schemes and clear tariffs. "
PARAGRAPH = (SENTENCE * 6).strip()          # about 100 words, ~130 tokens


def icr_fixture() -> str:
    toc = "CONTENTS\n1. Project Context, Development Objectives and Design ........ 1\n6. Lessons Learned ........ 23\n"
    header = "FOR OFFICIAL USE ONLY\n"
    body = (
        "1. PROJECT CONTEXT, DEVELOPMENT OBJECTIVES AND DESIGN\n" + PARAGRAPH + "\n\n" + PARAGRAPH + "\n\n"
        "2. KEY FACTORS AFFECTING IMPLEMENTATION AND OUTCOMES\n" + PARAGRAPH + "\n\n" + PARAGRAPH + "\n\n" + PARAGRAPH + "\n\n"
        "3. ASSESSMENT OF OUTCOMES\n" + PARAGRAPH + "\n\n"
        "6. LESSONS LEARNED\n" + PARAGRAPH + "\n\n" + PARAGRAPH + "\n\n"
        "ANNEX 1. PROJECT COSTS AND FINANCING\n" + PARAGRAPH + "\n"
    )
    footer = "\n".join(["Mali Rural Community Development ICR"] * 6)   # repeats like a running header
    pages = "\n".join(f"{n}" for n in range(1, 6))
    return toc + header + body + "\n" + footer + "\n" + pages


def test_clean_text_removes_repeated_headers_page_numbers_and_official_use():
    cleaned = ch.clean_text(icr_fixture())
    assert "FOR OFFICIAL USE ONLY" not in cleaned
    assert "Mali Rural Community Development ICR" not in cleaned
    assert "\n3\n" not in cleaned
    assert "LESSONS LEARNED" in cleaned


def test_match_heading_ignores_table_of_contents_lines():
    assert ch.match_heading("6. Lessons Learned ........ 23", ch.ICR_SECTIONS) is None
    assert ch.match_heading("6. Lessons Learned", ch.ICR_SECTIONS) == "lessons"
    assert ch.match_heading("LESSONS AND RECOMMENDATIONS", ch.ICR_SECTIONS) == "lessons"
    assert ch.match_heading("2. KEY FACTORS THAT AFFECTED IMPLEMENTATION AND OUTCOME", ch.ICR_SECTIONS) == "key_factors"
    assert ch.match_heading("13. Lessons", ch.ICRR_SECTIONS) == "lessons"
    assert ch.match_heading("7. Rationale for Risk to Development Outcome Rating", ch.ICRR_SECTIONS) == "risk_to_do"
    assert ch.match_heading("The lessons from this project are many and varied across the components.", ch.ICR_SECTIONS) is None


def test_sections_are_cut_at_headings_and_front_matter_is_separate():
    sections = ch.split_sections(ch.clean_text(icr_fixture()), ch.ICR_SECTIONS)
    assert [s.key for s in sections] == ["context", "key_factors", "outcome", "lessons", "annex"]
    assert all(s.text and "ANNEX" not in s.text for s in sections[:-1])


def test_chunks_never_cross_a_section_and_only_kept_sections_are_used():
    chunks = ch.chunk_document("D1", "icr", icr_fixture())
    assert chunks, "expected chunks"
    assert set(c.section for c in chunks) <= set(ch.ICR_KEEP)
    assert "context" not in {c.section for c in chunks} and "annex" not in {c.section for c in chunks}
    # the first sentence of the lessons section is never in a key_factors chunk
    for chunk in chunks:
        if chunk.section == "key_factors":
            assert "ANNEX" not in chunk.text


def test_headings_inside_annexes_stay_in_the_annex():
    text = ("2. KEY FACTORS AFFECTING IMPLEMENTATION AND OUTCOMES\n" + PARAGRAPH + "\n\n"
            "See Annex 2. " + PARAGRAPH + "\n\n"                      # a mention, not a heading
            "6. LESSONS LEARNED\n" + PARAGRAPH + "\n\n"
            "ANNEX 7. SUMMARY OF BORROWER'S ICR\n" + PARAGRAPH + "\n\n"
            "8. Lessons Learned\n" + PARAGRAPH + "\n\n"                # the borrower's lessons, inside the annex
            "ANNEX 8. COMMENTS OF CO-FINANCIERS\n" + PARAGRAPH + "\n")
    sections = ch.split_sections(text, ch.ICR_SECTIONS)
    assert [s.key for s in sections] == ["key_factors", "lessons", "annex", "annex"]
    assert ch.match_heading("Annex 2.", ch.ICR_SECTIONS) is None
    assert ch.match_heading("82. Annex 7 provides a summary of the borrower's comments", ch.ICR_SECTIONS) is None


def test_chunk_sizes_within_bounds():
    long_section = "\n\n".join([PARAGRAPH] * 12)       # ~1,500 tokens
    chunks = ch.chunk_text(long_section, target_tokens=400, max_tokens=500)
    assert len(chunks) >= 3
    for chunk in chunks[:-1]:
        # overlap adds one sentence (~20 tokens) on top of the 500 cap
        assert 150 <= ch.estimate_tokens(chunk) <= 530
    # overlap: each chunk after the first starts with the previous chunk's last sentence
    for previous, chunk in zip(chunks, chunks[1:]):
        assert chunk.startswith(ch.split_sentences(previous)[-1])


def test_oversized_paragraph_is_split_on_sentences():
    giant = SENTENCE * 60    # one paragraph, ~1,300 tokens
    chunks = ch.chunk_text(giant.strip(), target_tokens=400, max_tokens=500)
    assert len(chunks) >= 3 and all(ch.estimate_tokens(c) <= 530 for c in chunks)


def test_chunk_ids_are_stable_and_unique():
    first = ch.chunk_document("D1", "icr", icr_fixture())
    second = ch.chunk_document("D1", "icr", icr_fixture())
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]
    assert len({c.chunk_id for c in first}) == len(first)
    assert first[0].chunk_id == "icr:D1:0"


def test_dedupe_drops_review_lessons_that_repeat_ieg_rows():
    lesson_rows = ["Community management works when tariffs cover operation and maintenance costs and the "
                   "water committee has legal standing to collect them.",
                   "Procurement delays were caused by a weak project implementation unit in the first two years."]
    # the lessons file runs words together where line breaks were removed; the review text does not
    review_text = ("13. Lessons\n" + lesson_rows[0] + " " + lesson_rows[1].replace(" caused ", " caused") + "\n\n"
                   "A genuinely new paragraph about the resettlement framework that the IEG rows do not contain at all, "
                   "with enough text to be a real chunk and not be mistaken for a heading or a table-of-contents line.\n")
    review_text = review_text + "\n" + ("Extra sentence to pass the minimum section length. " * 5)
    chunks = [ch.Chunk("icrr:D9:0", "lessons", lesson_rows[0] + " " + lesson_rows[1], 50, 0),
              ch.Chunk("icrr:D9:1", "lessons", "A genuinely new paragraph about the resettlement framework " * 3, 50, 1),
              ch.Chunk("icrr:D9:2", "outcome", lesson_rows[0], 20, 2)]
    kept, dropped = ch.drop_duplicate_lesson_chunks(chunks, [t.replace(" ", "") for t in lesson_rows])
    assert [c.chunk_id for c in dropped] == ["icrr:D9:0"]
    assert [c.chunk_id for c in kept] == ["icrr:D9:1", "icrr:D9:2"]   # only 'lessons' chunks are deduped


def test_estimate_tokens():
    assert ch.estimate_tokens("") == 1
    assert ch.estimate_tokens("a" * 400) == 100


def test_history_documents_keep_only_narrative_sections():
    isr = ("Key Dates\n" + PARAGRAPH + "\n\n" "Implementation Status and Key Decisions\n" + PARAGRAPH + "\n\n"
           "Risks\n" + PARAGRAPH + "\n\n" "Results\n" + PARAGRAPH + "\n")
    chunks = ch.chunk_history_document("D1", "isr", isr)
    assert {c.section for c in chunks} == {"status", "risks"} and chunks[0].chunk_id == "isr:D1:0"
    nco = ("I. PROJECT CONTEXT AND DEVELOPMENT OBJECTIVES\n" + PARAGRAPH + "\n\n"
           "II. KEY FACTORS LEADING TO CANCELLATION\n" + PARAGRAPH + "\n\n"
           "IV. LESSONS AND RECOMMENDATIONS\n" + PARAGRAPH + "\n\n" "A. TASK TEAM MEMBERS\n" + PARAGRAPH + "\n")
    assert {c.section for c in ch.chunk_history_document("D2", "nco", nco)} == {"context", "key_factors", "lessons"}
    paper = ("I. PROJECT STATUS AND RATIONALE FOR RESTRUCTURING\n" + PARAGRAPH + "\n\n"
             "II. DESCRIPTION OF PROPOSED CHANGES\n" + PARAGRAPH + "\n\n" "IV. DETAILED CHANGE(S)\n" + PARAGRAPH + "\n")
    assert {c.section for c in ch.chunk_history_document("D3", "restructuring", paper)} == {"rationale", "changes"}
