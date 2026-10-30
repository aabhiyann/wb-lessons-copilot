"""Extraction schema for ISR ratings (phase 03b, D17). Pydantic models give the LLM / ai_extract a
fixed shape and give us one place to validate and normalize what comes back.

Fields are deliberately few (D17): report date, sequence number, and five ratings, each with the
current value, the "previous" value as printed in the report (used for the self-consistency check),
and the page the value came from. Values that don't map to the fixed scales are kept with
`valid = false`, never guessed (D18).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from src.history.change_detector import PROGRESS_FIELDS, RISK_FIELDS, normalize

RATING_FIELDS = ("pdo_progress", "implementation_progress", "overall_risk", "political_governance_risk", "sector_strategy_risk")

# Short labels the app shows; the detector's full names are the canonical stored values.
PROGRESS_ABBREVIATIONS = {"Highly Satisfactory": "HS", "Satisfactory": "S", "Moderately Satisfactory": "MS",
                          "Moderately Unsatisfactory": "MU", "Unsatisfactory": "U", "Highly Unsatisfactory": "HU"}


class RatingValue(BaseModel):
    """One rating as printed in the report. `current` is required when the report shows it; null means
    the report does not state it. `previous` is the report's own 'Previous' column, if printed."""
    current: str | None = Field(default=None, description="Rating as printed, e.g. 'Moderately Satisfactory' or 'Substantial'")
    previous: str | None = Field(default=None, description="The 'Previous' rating printed next to it, if any")
    page: int | None = Field(default=None, description="1-based page number where the current value is printed")


class IsrExtraction(BaseModel):
    """What we ask the model for, per ISR. Field descriptions double as the extraction instructions."""
    report_date: date | None = Field(default=None, description="The ISR's archive/report date (YYYY-MM-DD)")
    sequence_number: int | None = Field(default=None, description="The 'Seq No' / 'Sequence No' of this ISR")
    pdo_progress: RatingValue = Field(default_factory=RatingValue, description="Progress towards achievement of PDO")
    implementation_progress: RatingValue = Field(default_factory=RatingValue, description="Overall Implementation Progress (IP)")
    overall_risk: RatingValue = Field(default_factory=RatingValue, description="Overall risk rating (Systematic Operations Risk-rating Tool)")
    political_governance_risk: RatingValue = Field(default_factory=RatingValue, description="Political and Governance risk category")
    sector_strategy_risk: RatingValue = Field(default_factory=RatingValue, description="Sector Strategies and Policies risk category")


class Observation(BaseModel):
    """One normalized rating row for silver_isr_observations."""
    field: str
    value_raw: str | None
    value_norm: str | None
    previous_value_in_report: str | None
    source_page: int | None
    method: Literal["parser", "ai_extract", "llm", "reference"]
    valid: bool


def json_schema_for_llm() -> dict:
    """The JSON schema handed to the model (OpenAI-style structured output)."""
    return IsrExtraction.model_json_schema()


def to_observations(extraction: IsrExtraction, method: Literal["parser", "ai_extract", "llm", "reference"]) -> list[Observation]:
    """Normalize each rating to the fixed scale. A null current value gives a row with value None and
    valid=True (the report didn't state it); an unmappable value gives valid=False with the raw text kept."""
    rows = []
    for field in RATING_FIELDS:
        rating: RatingValue = getattr(extraction, field)
        value_norm, valid = normalize(field, rating.current)
        previous_norm, _ = normalize(field, rating.previous)
        rows.append(Observation(field=field, value_raw=rating.current, value_norm=value_norm if valid else None,
                                previous_value_in_report=previous_norm, source_page=rating.page, method=method, valid=valid))
    return rows


def to_detector_record(project_id: str, doc_id: str, source_url: str | None, extraction: IsrExtraction,
                       observations: list[Observation]) -> dict:
    """The dict shape `src.history.change_detector.detect_changes` and `self_consistency` expect."""
    pages_rating = next((o.source_page for o in observations if o.field in ("pdo_progress", "implementation_progress", "overall_risk") and o.source_page), None)
    pages_risk = next((o.source_page for o in observations if o.field in ("political_governance_risk", "sector_strategy_risk") and o.source_page), None)
    return {
        "project_id": project_id, "doc_id": doc_id,
        "report_date": extraction.report_date.isoformat() if extraction.report_date else None,
        "sequence_number": extraction.sequence_number or 0, "source_url": source_url,
        "source_page_rating": pages_rating, "source_page_risk_category": pages_risk,
        "observations": {o.field: o.value_norm for o in observations if o.valid and o.value_norm is not None},
        "reported_previous": {o.field: o.previous_value_in_report for o in observations if o.previous_value_in_report},
    }


def scale_for(field: str) -> str:
    return "progress" if field in PROGRESS_FIELDS else "risk" if field in RISK_FIELDS else "text"
