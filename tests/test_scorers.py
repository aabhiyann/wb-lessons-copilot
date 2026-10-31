"""Deterministic eval scorers (eval/scorers.py)."""

from datetime import date

from eval import scorers

OUTPUT = {
    "in_scope": True,
    "filters": {"global_practice": "Water", "region": "South Asia", "country_iso2": "NP"},
    "verification": {"first_draft_passed": False, "dropped_findings": 1},
    "findings": [{"text": "A finding."}, {"text": "Another about the 2024 cancellation."}, {"text": "Third."}],
    "evidence": [
        {"chunk_id": "a", "evaluation_fy": 2018, "rating_evaluation_fy": 2018, "outcome": "Satisfactory", "doc_date": None},
        {"chunk_id": "b", "evaluation_fy": 2019, "rating_evaluation_fy": 2023, "outcome": "unknown", "doc_date": "2019-05-01"},
        {"chunk_id": "c", "evaluation_fy": 2024, "rating_evaluation_fy": 2024, "outcome": "Satisfactory", "doc_date": "2024-01-01"},
    ],
    "similar_projects": [{"project_id": "P1", "evaluation_fy": 2018, "outcome": "Satisfactory"},
                         {"project_id": "P2", "evaluation_fy": 2023, "outcome": "unknown"},
                         {"project_id": "P3", "evaluation_fy": 2023, "outcome": "Satisfactory"}],
    "history": [{"project_id": "P176543", "timeline": [{"report_date": "2022-09-21"}, {"report_date": "2024-03-05"}],
                 "change_events": [{"current_date": "2023-08-28"}]}],
}


def test_anticipation_prompt_keeps_the_json_example_and_fills_both_texts():
    # The template holds a literal {"score": ...} example; str.format read it as a placeholder and the judge
    # failed on every case of the first eval run. Both texts must appear and the example must survive.
    prompt = scorers.anticipation_prompt("LESSON ONE", "FINDING ONE")
    assert "LESSON ONE" in prompt and "FINDING ONE" in prompt
    assert '{"score": 0|1|2' in prompt and "{target_lessons}" not in prompt


def test_citation_pass_and_dropped_share():
    assert scorers.first_draft_citation_pass(OUTPUT) == 0
    assert scorers.dropped_findings_share(OUTPUT) == 0.25        # 1 dropped of 4 drafted
    assert scorers.first_draft_citation_pass({"verification": {}}) is None
    assert scorers.dropped_findings_share({"findings": [], "verification": {}}) is None


def test_scope_and_filter_accuracy():
    assert scorers.scope_accuracy(OUTPUT, True) == 1 and scorers.scope_accuracy(OUTPUT, False) == 0
    result = scorers.filter_accuracy(OUTPUT, {"expected_global_practice": "Water", "expected_region": "South Asia", "expected_country_iso2": "IN"})
    assert result == {"global_practice": 1, "region": 1, "country_iso2": 0, "all": 0}
    assert scorers.filter_accuracy({"filters": {}}, {"expected_country_iso2": None})["country_iso2"] == 1


def test_leakage_violations_catch_future_ratings_and_dates():
    problems = scorers.leakage_violations(OUTPUT, as_of_fy=2023, as_of_date=date(2023, 6, 30))
    joined = "\n".join(problems)
    assert "evidence c has evaluation_fy 2024" in joined
    assert "similar project P3 shows outcome rated in FY2023" in joined
    assert "P2" not in joined                                   # masked as unknown: fine
    assert "report 2024-03-05 after 2023-06-30" in joined and "change event 2023-08-28 after" in joined
    assert "evidence b" not in joined                           # rating masked, document dated before the as-of date
    assert scorers.leakage_violations(OUTPUT, as_of_fy=None) == []


def test_temporal_mentions():
    assert scorers.mentions_after(scorers.findings_text(OUTPUT), ["cancellation", "restructuring"]) == ["cancellation"]
