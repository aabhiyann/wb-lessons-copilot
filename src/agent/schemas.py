"""Pydantic models for the agent (phase 05): LLM outputs, graph state and the output schema the UI renders
(`docs/ARCHITECTURE.md` "Output schema"). Keeping them here means the prompts, the verify node, the API and
the eval all agree on field names.
"""

from __future__ import annotations

import operator
from datetime import date
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, Field

FindingType = Literal["recurring_lesson", "success_factor", "predecessor_history", "procurement", "risk", "design_question"]
Basis = Literal["observed", "documented", "interpretation"]
Coverage = Literal["supported", "incomplete", "conflicting", "unavailable"]


class Filters(BaseModel):
    """Exact values from gold_filter_values (filters.py normalizes user words into these)."""
    global_practice: str | None = None
    region: str | None = None
    country_iso2: str | None = None
    instrument: str | None = None


class UnderstoodFilters(BaseModel):
    """What the model returns before normalization: country as a name (or code); filters.py maps it to ISO2."""
    global_practice: str | None = None
    region: str | None = None
    country: str | None = None
    country_iso2: str | None = None
    instrument: str | None = None


class Understanding(BaseModel):
    """What the `understand` prompt returns."""
    in_scope: bool = Field(description="True only for a World Bank project-design request in a covered Global Practice")
    filters: UnderstoodFilters = Field(default_factory=UnderstoodFilters)
    related_project_ids: list[str] = Field(default_factory=list, description="Project IDs (P + 6 digits) named as predecessors or related")
    themes: list[str] = Field(default_factory=list, max_length=5)
    reason: str | None = Field(default=None, description="One sentence on why in or out of scope")


class SimilarProject(BaseModel):
    project_id: str
    name: str | None = None
    country_iso2: str | None = None
    country_name: str | None = None
    region: str | None = None
    instrument: str | None = None
    outcome: str | None = None
    outcome_score: int | None = None
    successful: bool | str | None = None
    evaluation_fy: int | None = None
    match_score: int | None = None
    is_close_match: bool | None = None
    has_lessons: bool | None = None
    has_docs: bool | None = None


class Evidence(BaseModel):
    chunk_id: str
    project_id: str | None = None
    source_type: str | None = None
    section: str | None = None
    text: str
    outcome: str | None = None
    successful: bool | str | None = None
    evaluation_fy: int | None = None
    doc_date: str | None = None
    url: str | None = None


class TimelineEntry(BaseModel):
    report_date: str
    sequence_number: int | None = None
    doc_id: str | None = None
    ratings: dict[str, str] = Field(default_factory=dict)
    pages: dict[str, int | None] = Field(default_factory=dict)


class ChangeEvent(BaseModel):
    event_id: str
    project_id: str
    field: str
    change_type: str
    previous_value: str | None
    current_value: str | None
    previous_date: str | None
    current_date: str
    current_doc_id: str | None = None
    current_page: int | None = None
    current_url: str | None = None


class HistoryTimeline(BaseModel):
    project_id: str
    timeline: list[TimelineEntry] = Field(default_factory=list)
    change_events: list[ChangeEvent] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    as_of_date: str | None = None


class Finding(BaseModel):
    type: FindingType
    basis: Basis
    text: str = Field(min_length=1)
    citations: list[str] = Field(default_factory=list, description="chunk IDs or change-event IDs this finding rests on")


class Draft(BaseModel):
    """What the `synthesize` prompt returns."""
    findings: list[Finding] = Field(default_factory=list)
    contrast_possible: bool = True
    notes: str | None = Field(default=None, description="What the evidence could not answer")


class Verification(BaseModel):
    passed: bool
    problems: list[str] = Field(default_factory=list)
    first_draft_passed: bool | None = None
    attempts: int = 0
    dropped_findings: int = 0


class ProcurementSummary(BaseModel):
    precedents: dict[str, Any] = Field(default_factory=dict)
    benchmark: dict[str, Any] = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)


class AgentOutput(BaseModel):
    in_scope: bool
    filters: Filters
    relaxed: bool = False
    similar_projects: list[SimilarProject] = Field(default_factory=list)
    base_rates: dict[str, Any] = Field(default_factory=dict)
    procurement: ProcurementSummary = Field(default_factory=ProcurementSummary)
    history: list[HistoryTimeline] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    coverage: Coverage = "unavailable"
    evidence: list[Evidence] = Field(default_factory=list)
    thin_evidence: bool = False
    verification: Verification = Field(default_factory=lambda: Verification(passed=False))
    how_made: dict[str, Any] = Field(default_factory=dict)
    message: str | None = None
    trace_id: str | None = None


class State(TypedDict, total=False):
    """LangGraph state. `events` has an additive reducer so every node appends its step events."""
    description: str
    filters: dict
    filters_provided: bool
    in_scope: bool
    understanding: dict
    relaxed: bool
    related_project_ids: list[str]
    similar_projects: list[dict]
    base_rates: dict
    procurement: dict
    evidence_chunks: list[dict]
    evidence_sides: dict
    thin_evidence: bool
    history: list[dict]
    draft: dict
    verification: dict
    attempts: int
    as_of_date: date | None
    as_of_fy: int | None
    exclude_project_id: str | None
    tool_errors: list[str]
    output: dict
    events: Annotated[list[dict], operator.add]
