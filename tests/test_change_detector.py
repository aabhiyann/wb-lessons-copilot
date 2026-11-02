"""Tests for the deterministic ISR change detector.

The reference-data test is a regression check on hand-entered values (it can't prove extraction
works; phase 03b measures that). The other tests cover the bugs found in the original prototype.
"""
import json
from pathlib import Path

from src.history.change_detector import detect_changes, drop_duplicate_filings, normalize, self_consistency

REFERENCE = Path(__file__).resolve().parents[1] / "reference" / "isr_reference.json"


def rec(date, seq, obs, **extra):
    """Small helper to build a report record."""
    return {
        "project_id": extra.pop("project_id", "P000001"),
        "report_date": date,
        "sequence_number": seq,
        "source_url": f"https://example.test/{seq}.pdf",
        "source_page_rating": 1,
        "source_page_risk_category": 2,
        "observations": obs,
        **extra,
    }


def test_reference_nepal_changes():
    # The reference file now holds other projects too (Nov 2); this test is about the Nepal digital timeline.
    records = [r for r in json.loads(REFERENCE.read_text())["records"] if r["project_id"] == "P176543"]
    events, invalid = detect_changes(records)
    got = {(e.field, e.previous_value, e.current_value, e.current_report_date) for e in events}
    assert invalid == []
    assert got == {
        ("implementation_progress", "Satisfactory", "Moderately Satisfactory", "2023-04-24"),
        ("political_governance_risk", "Substantial", "High", "2023-04-24"),
        ("pdo_progress", "Satisfactory", "Unsatisfactory", "2023-08-28"),
        ("implementation_progress", "Moderately Satisfactory", "Unsatisfactory", "2023-08-28"),
        ("sector_strategy_risk", "Moderate", "Substantial", "2023-08-28"),
    }
    # Overall risk stayed Substantial across all four reports: no event.
    assert not any(e.field == "overall_risk" for e in events)


def test_direction_progress_and_risk():
    events, _ = detect_changes([
        rec("2023-01-01", 1, {"pdo_progress": "Moderately Satisfactory", "overall_risk": "Moderate"}),
        rec("2023-06-01", 2, {"pdo_progress": "Unsatisfactory", "overall_risk": "Substantial"}),
        rec("2024-01-01", 3, {"pdo_progress": "Moderately Satisfactory", "overall_risk": "Moderate"}),
    ])
    kinds = [(e.field, e.change_type) for e in events]
    assert ("pdo_progress", "worsened") in kinds and ("pdo_progress", "improved") in kinds
    assert ("overall_risk", "worsened") in kinds and ("overall_risk", "improved") in kinds


def test_overall_risk_cites_ratings_block_page():
    events, _ = detect_changes([
        rec("2023-01-01", 1, {"overall_risk": "Moderate"}),
        rec("2023-06-01", 2, {"overall_risk": "Substantial"}),
    ])
    assert events[0].current_evidence["page"] == 1  # ratings block, not the risk table (page 2)


def test_risk_category_cites_risk_table_page():
    events, _ = detect_changes([
        rec("2023-01-01", 1, {"sector_strategy_risk": "Moderate"}),
        rec("2023-06-01", 2, {"sector_strategy_risk": "High"}),
    ])
    assert events[0].current_evidence["page"] == 2


def test_disappeared_field_is_reported():
    events, _ = detect_changes([
        rec("2023-01-01", 1, {"pdo_progress": "Satisfactory", "overall_risk": "High"}),
        rec("2023-06-01", 2, {"pdo_progress": "Satisfactory"}),
    ])
    assert [(e.field, e.change_type) for e in events] == [("overall_risk", "disappeared")]


def test_appeared_field_is_not_a_rating_change():
    events, _ = detect_changes([
        rec("2023-01-01", 1, {"pdo_progress": "Satisfactory"}),
        rec("2023-06-01", 2, {"pdo_progress": "Satisfactory", "overall_risk": "High"}),
    ])
    assert [(e.field, e.change_type) for e in events] == [("overall_risk", "appeared")]


def test_case_and_spacing_do_not_create_changes():
    events, _ = detect_changes([
        rec("2023-01-01", 1, {"pdo_progress": "Moderately Satisfactory"}),
        rec("2023-06-01", 2, {"pdo_progress": "  moderately   satisfactory "}),
    ])
    assert events == []


def test_abbreviations_normalize():
    assert normalize("pdo_progress", "MS") == ("Moderately Satisfactory", True)
    assert normalize("overall_risk", "substantial") == ("Substantial", True)


def test_unknown_value_is_flagged_not_compared():
    events, invalid = detect_changes([
        rec("2023-01-01", 1, {"pdo_progress": "Satisfactory"}),
        rec("2023-06-01", 2, {"pdo_progress": "Satisfactoryy"}),  # typo / bad extraction
    ])
    assert len(invalid) == 1 and invalid[0].raw_value == "Satisfactoryy"
    # The bad value is excluded, so the field looks like it disappeared rather than "changed".
    assert [(e.field, e.change_type) for e in events] == [("pdo_progress", "disappeared")]


def test_unsorted_input_is_sorted_by_date_then_sequence():
    events, _ = detect_changes([
        rec("2023-06-01", 2, {"pdo_progress": "Unsatisfactory"}),
        rec("2023-01-01", 1, {"pdo_progress": "Satisfactory"}),
    ])
    assert events[0].previous_value == "Satisfactory" and events[0].current_value == "Unsatisfactory"


def test_projects_are_compared_separately():
    events, _ = detect_changes([
        rec("2023-01-01", 1, {"pdo_progress": "Satisfactory"}, project_id="P1"),
        rec("2023-06-01", 1, {"pdo_progress": "Unsatisfactory"}, project_id="P2"),
    ])
    assert events == []


def test_self_consistency_flags_mismatch():
    records = [
        rec("2023-01-01", 1, {"pdo_progress": "Satisfactory"}),
        rec("2023-06-01", 2, {"pdo_progress": "Unsatisfactory"},
            reported_previous={"pdo_progress": "Moderately Satisfactory"}),
    ]
    issues = self_consistency(records)
    assert len(issues) == 1 and issues[0]["prior_report_current"] == "Satisfactory"


def test_self_consistency_passes_when_previous_matches():
    records = [
        rec("2023-01-01", 1, {"pdo_progress": "Satisfactory"}),
        rec("2023-06-01", 2, {"pdo_progress": "Unsatisfactory"}, reported_previous={"pdo_progress": "S"}),
    ]
    assert self_consistency(records) == []


def test_duplicate_filing_is_not_compared_with_itself():
    # P158364 seq 5 is in WDS twice: compared with itself, its printed Previous column contradicts its own Current.
    older = rec("2019-11-08", 4, {"pdo_progress": "Moderately Unsatisfactory"})
    dup_a = rec("2020-05-14", 5, {"pdo_progress": "Moderately Satisfactory"}, reported_previous={"pdo_progress": "Moderately Unsatisfactory"})
    dup_b = rec("2020-05-14", 5, {"pdo_progress": "Moderately Satisfactory"}, reported_previous={"pdo_progress": "Moderately Unsatisfactory"})
    assert len(drop_duplicate_filings([older, dup_a, dup_b])) == 2
    assert self_consistency([older, dup_a, dup_b]) == []
    events, _ = detect_changes([older, dup_a, dup_b])
    assert [(e.previous_value, e.current_value) for e in events] == [("Moderately Unsatisfactory", "Moderately Satisfactory")]
