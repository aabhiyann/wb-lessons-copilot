"""Deterministic verify checks (src/agent/verify.py)."""

from datetime import date

from src.agent.verify import Context, verify_draft

EVIDENCE = {
    "icrr:1:0": {"chunk_id": "icrr:1:0", "project_id": "P000001", "doc_date": "2019-05-01", "text": "Tariffs covered O&M."},
    "lesson:L2:0": {"chunk_id": "lesson:L2:0", "project_id": "P000002", "doc_date": None, "text": "The PIU was weak."},
    "isr:9:0": {"chunk_id": "isr:9:0", "project_id": "P176543", "doc_date": "2024-03-05", "text": "No progress."},
}
EVENTS = {"ev:1": {"event_id": "ev:1", "project_id": "P176543", "field": "pdo_progress", "previous_value": "Satisfactory",
                   "current_value": "Unsatisfactory", "current_date": "2023-08-28"}}
BENCH = {"bench:water": {"row_id": "bench:water", "n": 41, "by_horizon": {"6m": 0.42, "12m": 0.7}}}
CONTEXT = Context(evidence=EVIDENCE, change_events=EVENTS, benchmark_rows=BENCH,
                  project_outcomes={"P000001": "Satisfactory", "P000002": "Unsatisfactory", "P000003": None},
                  base_rates={"n": 41, "share_successful": 0.68}, as_of_date=date(2023, 12, 31))


def test_clean_draft_passes():
    findings = [
        {"type": "recurring_lesson", "basis": "documented", "text": "Tariffs that cover O&M kept schemes running (P000001).", "citations": ["icrr:1:0"]},
        {"type": "predecessor_history", "basis": "observed", "text": "P176543's PDO progress fell from Satisfactory to Unsatisfactory.", "citations": ["ev:1"]},
        {"type": "procurement", "basis": "observed", "text": "42% of 41 comparable projects had signed a first contract within 6 months.", "citations": ["bench:water"]},
    ]
    problems, failing = verify_draft(findings, CONTEXT)
    assert problems == [] and failing == []


def test_observed_share_may_be_written_as_percent_with_one_decimal():
    ctx = Context(evidence=EVIDENCE, benchmark_rows={"bench:x": {"row_id": "bench:x", "n": 33, "by_horizon": {"12m": 0.576}}})
    ok = [{"type": "procurement", "basis": "observed", "citations": ["bench:x"], "text": "57.6% of 33 projects signed within 12 months (about 58%)."}]
    assert verify_draft(ok, ctx) == ([], [])
    bad = [{"type": "procurement", "basis": "observed", "citations": ["bench:x"], "text": "57.9% signed within 12 months."}]
    problems, failing = verify_draft(bad, ctx)
    assert failing == [0] and "57.9" in problems[0]


def test_observed_amounts_dates_with_odd_hyphens_and_bench_alias():
    from src.agent.verify import normalize_citations
    ctx = Context(evidence=EVIDENCE, change_events=EVENTS,
                  benchmark_rows={"bench:time_to_first_contract": {"row_id": "bench:time_to_first_contract", "n": 28, "as_of_date": "2019-07-01"},
                                  "proc:P000001": {"row_id": "proc:P000001", "contract_count": 12, "total_amount_usd": 197820000.0, "prior_review_share": 0.453}},
                  as_of_date=date(2023, 12, 31))
    findings = normalize_citations([{"type": "procurement", "basis": "observed", "citations": ["bench", "proc:P000001"],
                                     "text": "P000001 signed 12 contracts worth US$197.82 million (197,820,000 dollars; about 198 million), 45.3% under prior review, "
                                             "benchmark of 28 projects as of 2019‑07‑01."}], set(ctx.benchmark_rows))
    assert findings[0]["citations"] == ["bench:time_to_first_contract", "proc:P000001"]
    assert verify_draft(findings, ctx) == ([], [])
    # a number that is not in the rows still fails
    bad = [{"type": "procurement", "basis": "observed", "citations": ["proc:P000001"], "text": "P000001 signed 14 contracts."}]
    problems, failing = verify_draft(bad, ctx)
    assert failing == [0] and "'14'" in problems[0]


def test_observed_dates_are_checked_whole_not_as_digits():
    # The change event is dated 2023-08-28: quoting that date (ISO or spelled out) is fine, and its digits
    # must not be reported as unsupported values. A date the data does not hold is a problem.
    ok = [{"type": "predecessor_history", "basis": "observed", "citations": ["ev:1"],
           "text": "P176543 fell from Satisfactory to Unsatisfactory on 2023-08-28, i.e. by 28 August 2023 (Sept. 2022 was still fine)."}]
    problems, failing = verify_draft(ok, CONTEXT)
    assert problems == [] and failing == []
    bad = [{"type": "predecessor_history", "basis": "observed", "citations": ["ev:1"],
            "text": "P176543 was downgraded on 2023-11-30."}]
    problems, failing = verify_draft(bad, CONTEXT)
    assert failing == [0] and "dates not in the data: ['2023-11-30']" in problems[0]


def test_missing_and_unknown_citations_fail():
    findings = [
        {"type": "risk", "basis": "interpretation", "text": "Risky.", "citations": []},
        {"type": "risk", "basis": "documented", "text": "Risky.", "citations": ["icrr:does-not-exist"]},
    ]
    problems, failing = verify_draft(findings, CONTEXT)
    assert failing == [0, 1]
    assert "no citations" in problems[0] and "not in the evidence" in problems[1]


def test_citation_dated_after_as_of_date_fails():
    findings = [{"type": "predecessor_history", "basis": "documented", "text": "No progress by 2024.", "citations": ["isr:9:0"]}]
    problems, failing = verify_draft(findings, CONTEXT)
    assert failing == [0] and "after the as-of date" in problems[0]


def test_observed_finding_must_match_data():
    findings = [{"type": "success_factor", "basis": "observed", "text": "73% of comparable projects were successful.", "citations": ["bench:water"]}]
    problems, failing = verify_draft(findings, CONTEXT)
    assert failing == [0] and "not in the data" in problems[0]
    findings = [{"type": "success_factor", "basis": "observed", "text": "68% of 41 comparable projects were successful.", "citations": ["bench:water"]}]
    assert verify_draft(findings, CONTEXT) == ([], [])


def test_rating_claims_about_projects_are_checked():
    wrong = [{"type": "success_factor", "basis": "documented", "text": "P000001 was rated Unsatisfactory because tariffs failed.", "citations": ["icrr:1:0"]}]
    problems, failing = verify_draft(wrong, CONTEXT)
    assert failing == [0] and "data says Satisfactory" in problems[0]
    unknown = [{"type": "success_factor", "basis": "documented", "text": "P000003 was rated Satisfactory.", "citations": ["icrr:1:0"]}]
    problems, failing = verify_draft(unknown, CONTEXT)
    assert failing == [0] and "unknown as of the as-of date" in problems[0]


# --- D43: a rating word belongs to the nearest project ID, and ISR ratings of a related project are facts ------

def test_rating_word_is_attributed_to_the_nearest_project_id():
    ctx = Context(evidence=EVIDENCE, project_outcomes={"P000001": "Satisfactory", "P000002": "Unsatisfactory"})
    two = [{"type": "success_factor", "basis": "documented",
            "text": "P000002 stalled on procurement, while P000001 was rated Satisfactory after a quick start.", "citations": ["icrr:1:0"]}]
    assert verify_draft(two, ctx) == ([], [])
    swapped = [{"type": "success_factor", "basis": "documented",
                "text": "P000001 stalled on procurement, while P000002 was rated Satisfactory after a quick start.", "citations": ["icrr:1:0"]}]
    problems, failing = verify_draft(swapped, ctx)
    assert failing == [0] and "says P000002 was rated Satisfactory, data says Unsatisfactory" in problems[0]


def test_isr_ratings_of_a_related_project_are_not_outcome_claims():
    ctx = Context(evidence=EVIDENCE, project_outcomes={"P000009": None},
                  history_ratings={"P000009": {"Satisfactory", "Moderately Satisfactory", "Unsatisfactory"}})
    finding = [{"type": "predecessor_history", "basis": "documented",
                "text": "P000009's implementation progress fell from Satisfactory to Unsatisfactory by 2024.", "citations": ["icrr:1:0"]}]
    assert verify_draft(finding, ctx) == ([], [])
    outcome_claim = [{"type": "predecessor_history", "basis": "documented",
                      "text": "P000009 was rated Highly Unsatisfactory by IEG.", "citations": ["icrr:1:0"]}]
    problems, failing = verify_draft(outcome_claim, ctx)
    assert failing == [0] and "whose outcome is unknown" in problems[0]


def test_numbers_quoted_from_string_valued_sql_rows_are_observable():
    # Precedent rows come back from the warehouse with every value as a string (Nov 1: '43' and '1119448.82' were
    # flagged as "not in the data" although both sat in proc rows).
    rows = {"proc:P000001": {"row_id": "proc:P000001", "project_id": "P000001", "contract_count": "43",
                             "median_amount_usd": "1119448.82", "total_amount_usd": "1.1644717320000004E7",
                             "first_signing_date": "2019-07-15"}}
    ctx = Context(evidence=EVIDENCE, benchmark_rows=rows)
    ok = [{"type": "procurement", "basis": "observed", "citations": ["proc:P000001"],
           "text": "P000001 awarded 43 contracts with a median of 1,119,448.82 USD and about 11.6 million USD in total."}]
    assert verify_draft(ok, ctx) == ([], [])
    derived = [{"type": "procurement", "basis": "observed", "citations": ["proc:P000001"],
                "text": "P000001 awarded 43 contracts averaging 270,807 USD each."}]
    problems, failing = verify_draft(derived, ctx)
    assert failing == [0] and "270" in problems[0]


def test_isr_report_dates_without_a_rating_change_are_observable():
    ctx = Context(evidence=EVIDENCE, change_events=EVENTS, history_dates={"2024-09-30"})
    finding = [{"type": "predecessor_history", "basis": "observed", "citations": list(EVENTS)[:1],
                "text": "The rating stayed Unsatisfactory in the report of 2024-09-30."}]
    assert verify_draft(finding, ctx) == ([], [])
    without = Context(evidence=EVIDENCE, change_events=EVENTS)
    problems, failing = verify_draft(finding, without)
    assert failing == [0] and "2024-09-30" in problems[0]


def test_dates_written_inside_a_row_text_field_are_observable():
    rows = {"bench:x": {"row_id": "bench:x", "n": 5, "coverage_note": "Projects approved on or after 2019-07-01 only (contracts data starts FY2020)."}}
    finding = [{"type": "procurement", "basis": "observed", "citations": ["bench:x"],
                "text": "The benchmark covers 5 projects approved on or after 2019-07-01."}]
    assert verify_draft(finding, Context(evidence=EVIDENCE, benchmark_rows=rows)) == ([], [])


def test_citation_ids_and_non_iso_dates_in_the_text_are_not_quoted_values():
    # Nov 1 (deployed run): "08" flagged in a predecessor finding that wrote a date in another form and named
    # its event ids inline.
    ctx = Context(evidence=EVIDENCE, change_events=EVENTS, history_dates={"2023-08-28"})
    finding = [{"type": "predecessor_history", "basis": "observed", "citations": list(EVENTS)[:1],
                "text": "Implementation progress fell to Unsatisfactory on 28/08/2023 (event:P176543:2), also written 2023.08.28 and 2023-08."}]
    assert verify_draft(finding, ctx) == ([], [])


def test_bare_project_id_citation_is_repaired_only_when_unambiguous():
    from src.agent.verify import normalize_citations
    by_project = {"P144140": ["proc:P144140"], "P000001": ["icrr:1:0", "proc:P000001"]}
    known = {"proc:P144140", "proc:P000001", "icrr:1:0", "bench:time_to_first_contract"}
    findings = normalize_citations([{"type": "procurement", "basis": "observed", "text": "x", "citations": ["P144140", "P000001", "P999999", "bench"]}], known, by_project)
    # one item for P144140 -> repaired; two for P000001 -> left for verify to fail; unknown project -> left
    assert findings[0]["citations"] == ["proc:P144140", "P000001", "P999999", "bench:time_to_first_contract"]
