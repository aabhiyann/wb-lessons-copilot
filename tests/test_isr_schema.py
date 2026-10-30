"""ISR extraction schema and normalization (src/history/schema.py)."""

from datetime import date

from src.history import schema
from src.history.change_detector import detect_changes, normalize, self_consistency


def test_normalize_handles_case_spacing_and_abbreviations():
    assert normalize("pdo_progress", "Moderately  satisfactory ") == ("Moderately Satisfactory", True)
    assert normalize("implementation_progress", "MU") == ("Moderately Unsatisfactory", True)
    assert normalize("overall_risk", "substantial") == ("Substantial", True)
    assert normalize("political_governance_risk", "H") == ("High", True)
    assert normalize("pdo_progress", None) == (None, True)


def test_unmappable_value_is_kept_but_invalid():
    value, valid = normalize("pdo_progress", "Fairly OK")
    assert valid is False and value == "fairly ok"
    extraction = schema.IsrExtraction(pdo_progress={"current": "Fairly OK", "page": 1})
    rows = {o.field: o for o in schema.to_observations(extraction, "llm")}
    assert rows["pdo_progress"].valid is False
    assert rows["pdo_progress"].value_norm is None and rows["pdo_progress"].value_raw == "Fairly OK"


def test_missing_value_is_null_and_valid():
    rows = {o.field: o for o in schema.to_observations(schema.IsrExtraction(), "llm")}
    assert all(o.value_norm is None and o.valid for o in rows.values())
    assert set(rows) == set(schema.RATING_FIELDS)


def test_json_schema_lists_every_rating_field():
    props = schema.json_schema_for_llm()["properties"]
    assert set(schema.RATING_FIELDS) <= set(props)
    assert "report_date" in props and "sequence_number" in props


def test_detector_record_feeds_change_detection_and_self_consistency():
    first = schema.IsrExtraction(report_date=date(2022, 9, 21), sequence_number=1,
                                 pdo_progress={"current": "Satisfactory", "page": 1},
                                 overall_risk={"current": "Substantial", "page": 1},
                                 political_governance_risk={"current": "Substantial", "page": 2})
    second = schema.IsrExtraction(report_date=date(2023, 4, 24), sequence_number=2,
                                  pdo_progress={"current": "Satisfactory", "previous": "Satisfactory", "page": 1},
                                  overall_risk={"current": "Substantial", "previous": "Substantial", "page": 1},
                                  political_governance_risk={"current": "High", "previous": "Moderate", "page": 2})
    records = [schema.to_detector_record("P176543", f"D{i}", "https://example.test", e, schema.to_observations(e, "llm"))
               for i, e in enumerate([first, second])]
    events, invalid = detect_changes(records)
    assert invalid == []
    assert [(e.field, e.previous_value, e.current_value, e.change_type) for e in events] == \
        [("political_governance_risk", "Substantial", "High", "worsened")]
    assert events[0].current_evidence["page"] == 2      # risk category: risk-table page
    # the second report prints "Previous: Moderate" but the first report said Substantial -> flagged
    disagreements = self_consistency(records)
    assert disagreements == [{"project_id": "P176543", "field": "political_governance_risk", "report_date": "2023-04-24",
                              "printed_previous": "Moderate", "prior_report_current": "Substantial"}]
