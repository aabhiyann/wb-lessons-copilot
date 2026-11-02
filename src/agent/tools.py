"""Tools the agent graph calls (phase 04): SQL functions through the warehouse, AI Search, history,
procurement. Every tool takes the leakage parameters (`as_of_fy` / `as_of_date`, `exclude_project_id`)
and passes them to the source (D14, D20, D24); nothing is filtered after the fact.

# Plan
- `SqlRunner`: one place that executes a statement on the SQL warehouse (Databricks SDK statement
  execution API) and returns rows as dicts. Injectable, so tests pass a fake runner.
- Each tool returns a `ToolResult` (`ok`, `rows`/`data`, `error`): a failed call is a value the graph can
  route on, never an unhandled exception.
- `search_evidence` is traced as an MLflow RETRIEVER span so the groundedness judge sees the chunks.
- Pure helpers (`mask_outcome`, `merge_balanced`, `rederive_outcomes`, `cumulative_incidence`) are
  separate from I/O so they can be unit-tested on the laptop.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Iterable

import mlflow

from src.etl.clean import fiscal_year

log = logging.getLogger("agent.tools")

CATALOG, SCHEMA = "workspace", "wb_lessons"
INDEX_NAME = os.environ.get("WB_AI_SEARCH_INDEX", f"{CATALOG}.{SCHEMA}.gold_knowledge_chunks_index")
ENDPOINT_NAME = os.environ.get("WB_AI_SEARCH_ENDPOINT", "wb-lessons")
SQL_TIMEOUT_SECONDS = 50
UNKNOWN = "unknown"
CLOSE_MATCH_SCORE = 3
SEARCH_COLUMNS = ["chunk_id", "project_id", "source_type", "section", "text", "outcome", "outcome_score", "successful",
                  "rating_evaluation_fy", "evaluation_fy", "global_practice", "country_iso2", "doc_url", "doc_id", "doc_date"]


@dataclass
class ToolResult:
    ok: bool
    rows: list[dict] = field(default_factory=list)
    data: dict = field(default_factory=dict)
    error: str | None = None
    seconds: float = 0.0

    @classmethod
    def failure(cls, error: Exception | str, seconds: float = 0.0) -> "ToolResult":
        message = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
        log.warning("tool failed: %s", message)
        return cls(ok=False, error=message[:500], seconds=seconds)


def sql_literal(value) -> str:
    """SQL literal for a Python value; strings are single-quoted with quotes doubled."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, date):
        return f"DATE '{value.isoformat()}'"
    # Spark reads a backslash in a quoted literal as an escape, so it is doubled along with the quote.
    return "'" + str(value).replace("\\", "\\\\").replace("'", "''") + "'"


# ---------------------------------------------------------------------------------------------
# SQL execution
# ---------------------------------------------------------------------------------------------

class SqlRunner:
    """Runs a statement on the SQL warehouse and returns rows as dicts. Uses the SDK's statement
    execution API (works from the laptop with the CLI profile and from the app with its service principal)."""

    def __init__(self, warehouse_id: str | None = None, client=None):
        self.warehouse_id = warehouse_id or os.environ.get("WB_WAREHOUSE_ID")
        self._client = client

    @property
    def client(self):
        if self._client is None:
            from databricks.sdk import WorkspaceClient
            self._client = WorkspaceClient()
        return self._client

    def resolve_warehouse(self) -> str:
        if not self.warehouse_id:
            warehouses = list(self.client.warehouses.list())
            if not warehouses:
                raise RuntimeError("no SQL warehouse available")
            self.warehouse_id = warehouses[0].id
        return self.warehouse_id

    def run(self, statement: str, timeout_seconds: int = SQL_TIMEOUT_SECONDS) -> list[dict]:
        from databricks.sdk.service.sql import StatementState
        response = self.client.statement_execution.execute_statement(
            warehouse_id=self.resolve_warehouse(), statement=statement, catalog=CATALOG, schema=SCHEMA,
            wait_timeout=f"{min(timeout_seconds, 50)}s")
        deadline = time.monotonic() + timeout_seconds
        while response.status.state in (StatementState.PENDING, StatementState.RUNNING) and time.monotonic() < deadline:
            time.sleep(1.0)
            response = self.client.statement_execution.get_statement(response.statement_id)
        if response.status.state != StatementState.SUCCEEDED:
            error = response.status.error.message if response.status.error else response.status.state
            raise RuntimeError(f"SQL {response.status.state}: {error}")
        columns = [c.name for c in response.manifest.schema.columns]
        rows = response.result.data_array or [] if response.result else []
        return [dict(zip(columns, row)) for row in rows]


def _timed(call: Callable[[], Any]) -> tuple[Any, float]:
    started = time.monotonic()
    return call(), time.monotonic() - started


# ---------------------------------------------------------------------------------------------
# SQL-backed tools
# ---------------------------------------------------------------------------------------------

def find_similar_projects(runner: SqlRunner, global_practice: str, region: str | None = None, country_iso2: str | None = None,
                          instrument: str | None = None, max_rows: int = 25, as_of_fy: int | None = None,
                          exclude_project_id: str | None = None) -> ToolResult:
    statement = (f"SELECT * FROM find_similar_projects({sql_literal(global_practice)}, {sql_literal(region)}, "
                 f"{sql_literal(country_iso2)}, {sql_literal(instrument)}, {int(max_rows)}, {int(as_of_fy or 0)}, "
                 f"{sql_literal(exclude_project_id or '')})")
    try:
        rows, seconds = _timed(lambda: runner.run(statement))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    close = [r for r in rows if str(r.get("is_close_match")).lower() == "true"]
    return ToolResult(ok=True, rows=rows, seconds=seconds,
                      data={"n": len(rows), "n_close": len(close), "statement": statement})


def rating_breakdown(runner: SqlRunner, global_practice: str, region: str | None = None, as_of_fy: int | None = None,
                     exclude_project_id: str | None = None) -> ToolResult:
    statement = (f"SELECT * FROM rating_breakdown({sql_literal(global_practice)}, {sql_literal(region)}, "
                 f"{int(as_of_fy or 0)}, {sql_literal(exclude_project_id or '')})")
    try:
        rows, seconds = _timed(lambda: runner.run(statement))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    return ToolResult(ok=True, rows=rows, seconds=seconds, data={"by_scope": {r["scope"]: r for r in rows}})


def get_project(runner: SqlRunner, project_id: str, as_of_fy: int | None = None) -> ToolResult:
    statement = f"SELECT * FROM get_project({sql_literal(project_id)}, {int(as_of_fy or 0)})"
    try:
        rows, seconds = _timed(lambda: runner.run(statement))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    return ToolResult(ok=bool(rows), rows=rows, seconds=seconds, error=None if rows else f"{project_id} not found")


def find_related_projects(runner: SqlRunner, country_iso2: str, global_practice: str | None = None,
                          as_of_fy: int | None = None) -> ToolResult:
    statement = (f"SELECT * FROM find_related_projects({sql_literal(country_iso2)}, {sql_literal(global_practice)}, "
                 f"{int(as_of_fy or 0)})")
    try:
        rows, seconds = _timed(lambda: runner.run(statement))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    return ToolResult(ok=True, rows=rows, seconds=seconds)


# ---------------------------------------------------------------------------------------------
# Evidence search (AI Search, hybrid) with point-in-time masking
# ---------------------------------------------------------------------------------------------

def mask_outcome(chunk: dict, as_of_fy: int | None) -> dict:
    """D24: a rating assigned in or after the as-of year wasn't known then; show 'unknown'."""
    if as_of_fy is None:
        return chunk
    rating_fy = chunk.get("rating_evaluation_fy")
    try:
        rating_fy = int(rating_fy) if rating_fy is not None else None
    except (TypeError, ValueError):
        rating_fy = None
    if rating_fy is None or rating_fy >= as_of_fy:
        masked = dict(chunk)
        masked.update({"outcome": UNKNOWN, "outcome_score": None, "successful": UNKNOWN})
        return masked
    return chunk


def build_search_filters(project_ids: Iterable[str] | None = None, successful: bool | None = None,
                         source_types: Iterable[str] | None = None, as_of_fy: int | None = None,
                         exclude_project_id: str | None = None, as_of_date: date | None = None) -> dict:
    """AI Search filter dict. Operators follow the SDK convention: {"col": v}, {"col <": v}, {"col NOT": v}."""
    filters: dict[str, Any] = {}
    if project_ids:
        filters["project_id"] = list(project_ids)
    if successful is not None:
        filters["successful"] = successful
    if source_types:
        filters["source_type"] = list(source_types)
    if as_of_fy is not None:
        filters["evaluation_fy <"] = as_of_fy
    if exclude_project_id:
        filters["project_id NOT"] = exclude_project_id
    if as_of_date is not None:
        filters["doc_date <="] = as_of_date.isoformat()
    return filters


def ai_search_credentials(env: dict | os._Environ | None = None) -> dict:
    """Constructor kwargs for AISearchClient. Unlike the SQL and model clients, it does not fall back to the
    Databricks SDK's unified auth: with no explicit credentials it raises "Please specify either personal
    access token or service principal client ID and secret" (seen in the deployed app, Nov 1 2026).
    Databricks Apps inject DATABRICKS_HOST + DATABRICKS_CLIENT_ID + DATABRICKS_CLIENT_SECRET for the app's
    service principal; a laptop has DATABRICKS_HOST + DATABRICKS_TOKEN. Anything else returns {} so the
    client's own defaults (and its own error) apply."""
    env = os.environ if env is None else env
    host = env.get("DATABRICKS_HOST") or ""
    if host and "://" not in host:
        host = "https://" + host   # Databricks Apps inject the bare hostname; requests needs the scheme
    if host and env.get("DATABRICKS_CLIENT_ID") and env.get("DATABRICKS_CLIENT_SECRET"):
        return {"workspace_url": host, "service_principal_client_id": env["DATABRICKS_CLIENT_ID"],
                "service_principal_client_secret": env["DATABRICKS_CLIENT_SECRET"]}
    if host and env.get("DATABRICKS_TOKEN"):
        return {"workspace_url": host, "personal_access_token": env["DATABRICKS_TOKEN"]}
    return {}


class EvidenceIndex:
    """Thin wrapper around the AI Search index; injectable for tests via `searcher`."""

    def __init__(self, searcher: Callable[..., dict] | None = None):
        self._searcher = searcher

    def _search(self, **kwargs) -> dict:
        if self._searcher is None:
            from databricks.ai_search.client import AISearchClient
            client = AISearchClient(disable_notice=True, **ai_search_credentials())
            index = client.get_index(ENDPOINT_NAME, INDEX_NAME)
            self._searcher = index.similarity_search
        return self._searcher(**kwargs)

    def query(self, query: str, filters: dict | None, k: int) -> list[dict]:
        result = self._search(columns=SEARCH_COLUMNS, query_text=query, num_results=k, query_type="HYBRID",
                              filters=filters or None)
        columns = [c["name"] for c in result["manifest"]["columns"]]
        return [dict(zip(columns, row)) for row in result["result"]["data_array"]]


@mlflow.trace(span_type="RETRIEVER", name="search_evidence")
def search_evidence(index: EvidenceIndex, query: str, project_ids: list[str] | None = None, successful: bool | None = None,
                    source_types: list[str] | None = None, k: int = 8, as_of_fy: int | None = None,
                    exclude_project_id: str | None = None) -> ToolResult:
    filters = build_search_filters(project_ids, successful, source_types, as_of_fy, exclude_project_id)
    try:
        hits, seconds = _timed(lambda: index.query(query, filters, k))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    rows = [mask_outcome(h, as_of_fy) for h in hits]
    return ToolResult(ok=True, rows=rows, seconds=seconds, data={"filters": filters, "n": len(rows)})


def merge_balanced(successful_rows: list[dict], unsuccessful_rows: list[dict]) -> dict:
    """Interleave the two sides and count distinct projects per side (the thin-evidence rule reads these)."""
    merged, seen = [], set()
    for a, b in zip(successful_rows + [None] * len(unsuccessful_rows), unsuccessful_rows + [None] * len(successful_rows)):
        for row in (a, b):
            if row and row["chunk_id"] not in seen:
                seen.add(row["chunk_id"])
                merged.append(row)
    return {"rows": merged,
            "projects_successful": len({r["project_id"] for r in successful_rows}),
            "projects_unsuccessful": len({r["project_id"] for r in unsuccessful_rows}),
            "projects_total": len({r["project_id"] for r in merged})}


def balanced_evidence(index: EvidenceIndex, query: str, similar_projects: list[dict], k_per_side: int = 5,
                      as_of_fy: int | None = None, exclude_project_id: str | None = None,
                      source_types: list[str] | None = None) -> ToolResult:
    """Evidence from successful and unsuccessful similar projects, searched separately so one side can't
    crowd out the other (D7). Projects with an unknown outcome as of `as_of_fy` are searched as a third group."""
    def ids(flag):
        return [p["project_id"] for p in similar_projects if str(p.get("successful")).lower() == flag]
    good, bad = ids("true"), ids("false")
    results = {}
    for side, project_ids in (("successful", good), ("unsuccessful", bad)):
        if not project_ids:
            results[side] = ToolResult(ok=True, rows=[])
            continue
        results[side] = search_evidence(index, query, project_ids=project_ids, source_types=source_types, k=k_per_side,
                                        as_of_fy=as_of_fy, exclude_project_id=exclude_project_id)
    errors = [f"{side}: {r.error}" for side, r in results.items() if not r.ok]
    merged = merge_balanced(results["successful"].rows, results["unsuccessful"].rows)
    return ToolResult(ok=not errors, rows=merged["rows"], error="; ".join(errors) or None,
                      seconds=sum(r.seconds for r in results.values()),
                      data={k: v for k, v in merged.items() if k != "rows"} | {"n_similar_successful": len(good), "n_similar_unsuccessful": len(bad)})


# ---------------------------------------------------------------------------------------------
# Implementation history
# ---------------------------------------------------------------------------------------------

def get_project_history(runner: SqlRunner, project_id: str, as_of_date: date | None = None) -> ToolResult:
    """Timeline (valid primary observations) and change events up to `as_of_date`, with document IDs and pages."""
    cutoff = f" AND report_date <= {sql_literal(as_of_date)}" if as_of_date else ""
    events_cutoff = f" AND current_date <= {sql_literal(as_of_date)}" if as_of_date else ""
    observations_sql = (f"SELECT project_id, doc_id, report_date, sequence_number, field, value_norm, previous_value_in_report, "
                        f"source_page, method FROM silver_isr_observations WHERE project_id = {sql_literal(project_id)} "
                        f"AND valid AND value_norm IS NOT NULL AND method IN ('parser', 'llm'){cutoff} "
                        f"ORDER BY report_date, sequence_number, field")
    events_sql = (f"SELECT * FROM gold_change_events WHERE project_id = {sql_literal(project_id)}{events_cutoff} "
                  f"ORDER BY current_date, field")
    try:
        observations, s1 = _timed(lambda: runner.run(observations_sql))
        events, s2 = _timed(lambda: runner.run(events_sql))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    # one row per report with its ratings, parser values winning over llm values for the same field
    reports: dict[str, dict] = {}
    for o in observations:
        report = reports.setdefault(o["doc_id"], {"doc_id": o["doc_id"], "report_date": o["report_date"],
                                                  "sequence_number": o["sequence_number"], "ratings": {}, "pages": {}, "method": {}})
        if o["field"] not in report["ratings"] or o["method"] == "parser":
            report["ratings"][o["field"]] = o["value_norm"]
            report["pages"][o["field"]] = o["source_page"]
            report["method"][o["field"]] = o["method"]
    timeline = sorted(reports.values(), key=lambda r: (str(r["report_date"]), r["sequence_number"] or 0))
    return ToolResult(ok=True, rows=events, seconds=s1 + s2,
                      data={"timeline": timeline, "n_reports": len(timeline), "n_events": len(events), "as_of_date": as_of_date})


def search_history_evidence(index: EvidenceIndex, query: str, project_id: str, as_of_date: date | None = None,
                            k: int = 6) -> ToolResult:
    filters = build_search_filters(project_ids=[project_id], source_types=["isr", "restructuring", "nco"], as_of_date=as_of_date)
    try:
        hits, seconds = _timed(lambda: index.query(query, filters, k))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    # Same point-in-time masking as every other search (D24): a predecessor's IEG outcome assigned after the
    # as-of year must not ride along on its own report passages (review of phases 01 to 04, Nov 2).
    as_of_fy = fiscal_year(as_of_date) if as_of_date else None
    rows = [mask_outcome(h, as_of_fy) for h in hits]
    return ToolResult(ok=True, rows=rows, seconds=seconds, data={"filters": filters})


# ---------------------------------------------------------------------------------------------
# Procurement lens
# ---------------------------------------------------------------------------------------------

def procurement_profile(runner: SqlRunner, project_ids: list[str], as_of_date: date | None = None) -> ToolResult:
    """Precedent profile recomputed from silver_contracts with only contracts signed before as_of_date."""
    if not project_ids:
        return ToolResult(ok=True, rows=[], data={"n_projects": 0})
    id_list = ", ".join(sql_literal(p) for p in project_ids)
    cutoff = f" AND signing_date <= {sql_literal(as_of_date)}" if as_of_date else ""   # "as of" includes the day, like history (D20)
    statement = f"""
        SELECT project_id, COUNT(*) AS contract_count, SUM(amount_usd) AS total_amount_usd,
               percentile_approx(amount_usd, 0.5) AS median_amount_usd,
               SUM(CASE WHEN review_type = 'Prior' THEN 1 ELSE 0 END) AS prior_review_count,
               MIN(signing_date) AS first_signing_date, MAX(signing_date) AS last_signing_date,
               SUM(CASE WHEN procurement_category = 'Goods' THEN 1 ELSE 0 END) AS goods_count,
               SUM(CASE WHEN procurement_category = 'Works' THEN 1 ELSE 0 END) AS works_count,
               SUM(CASE WHEN procurement_category = 'Consultant Services' THEN 1 ELSE 0 END) AS consultant_services_count,
               SUM(CASE WHEN procurement_category = 'Non-consulting Services' THEN 1 ELSE 0 END) AS non_consulting_services_count
        FROM silver_contracts WHERE project_id IN ({id_list}){cutoff}
        GROUP BY project_id ORDER BY contract_count DESC"""
    methods_sql = f"""
        SELECT procurement_method, COUNT(*) AS n FROM silver_contracts
        WHERE project_id IN ({id_list}){cutoff} GROUP BY procurement_method ORDER BY n DESC LIMIT 8"""
    try:
        rows, s1 = _timed(lambda: runner.run(statement))
        methods, s2 = _timed(lambda: runner.run(methods_sql))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    return ToolResult(ok=True, rows=rows, seconds=s1 + s2,
                      data={"n_projects": len(project_ids), "n_with_contracts": len(rows), "method_mix": methods,
                            "as_of_date": as_of_date,
                            "coverage_note": "Contract awards cover contracts signed since FY2020 (July 2019) only."})


EVENT_SIGNED, EVENT_CLOSED_NO_CONTRACT, EVENT_CENSORED = 1, 2, 0


def rederive_outcomes(rows: list[dict], as_of_date: date) -> list[dict]:
    """Re-derive (days, event_type) as of `as_of_date` from the stored dates (D21/D25). A contract signed after
    the as-of date hasn't happened yet; a closing after it hasn't either; both become censored at as_of_date."""
    out = []
    for r in rows:
        approval, first, closing = r.get("approval_date"), r.get("first_signing_date"), r.get("closing_date")
        if approval is None or approval > as_of_date:
            continue
        if first is not None and first <= as_of_date:
            days, event = max(0, (first - approval).days), EVENT_SIGNED
        elif closing is not None and closing <= as_of_date:
            days, event = max(0, (closing - approval).days), EVENT_CLOSED_NO_CONTRACT
        else:
            days, event = max(0, (as_of_date - approval).days), EVENT_CENSORED
        out.append({**r, "days": days, "event_type": event})
    return out


def cumulative_incidence(rows: list[dict], horizons_days=(182, 365, 548)) -> dict:
    """Aalen-Johansen cumulative incidence of 'first contract signed' with 'closed without one' as a
    competing event (D25). Returns the share contracted by each horizon, curve points and n per group."""
    counts = {"n": len(rows), "n_signed": sum(r["event_type"] == EVENT_SIGNED for r in rows),
              "n_closed_without": sum(r["event_type"] == EVENT_CLOSED_NO_CONTRACT for r in rows),
              "n_still_waiting": sum(r["event_type"] == EVENT_CENSORED for r in rows)}
    if counts["n"] == 0 or counts["n_signed"] == 0:
        return {**counts, "by_horizon": {}, "curve": [], "small_sample": True, "note": "no signed contracts in this group"}
    import pandas as pd
    from lifelines import AalenJohansenFitter
    durations = pd.Series([max(r["days"], 0.5) for r in rows], dtype=float)   # 0-day ties break the fitter
    events = pd.Series([r["event_type"] for r in rows], dtype=int)
    fitter = AalenJohansenFitter(calculate_variance=False, seed=0)
    fitter.fit(durations, events, event_of_interest=EVENT_SIGNED)
    curve = fitter.cumulative_density_
    column = curve.columns[0]
    by_horizon = {}
    for horizon in horizons_days:
        at = curve[curve.index <= horizon]
        by_horizon[f"{round(horizon / 30.4)}m"] = round(float(at[column].iloc[-1]), 3) if len(at) else 0.0
    points = [{"days": int(i), "share": round(float(v), 3)} for i, v in curve[column].items()]
    step = max(1, len(points) // 60)
    return {**counts, "by_horizon": by_horizon, "curve": points[::step], "small_sample": counts["n"] < 15}


def time_to_contract_benchmark(runner: SqlRunner, global_practice: str | None, region: str | None = None,
                               as_of_date: date | None = None) -> ToolResult:
    conditions = ["approval_date IS NOT NULL"]
    if global_practice:
        conditions.append(f"global_practice = {sql_literal(global_practice)}")
    if region:
        conditions.append(f"region = {sql_literal(region)}")
    statement = ("SELECT project_id, approval_date, first_signing_date, closing_date, status, days, event_type, global_practice, "
                 f"global_practice_source, region FROM gold_time_to_first_contract WHERE {' AND '.join(conditions)}")
    try:
        rows, seconds = _timed(lambda: runner.run(statement))
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error)
    for r in rows:   # the statement API returns dates as strings
        for key in ("approval_date", "first_signing_date", "closing_date"):
            if isinstance(r.get(key), str):
                r[key] = date.fromisoformat(r[key][:10])
        r["event_type"] = int(r["event_type"]) if r.get("event_type") is not None else None
        r["days"] = int(r["days"]) if r.get("days") is not None else None
    if as_of_date:
        rows = rederive_outcomes(rows, as_of_date)
    try:
        result = cumulative_incidence(rows)
    except Exception as error:  # noqa: BLE001
        return ToolResult.failure(error, seconds)
    # D41: most of this cohort is not IEG-rated yet, so its Global Practice label usually comes from the
    # project's dominant sector. Say so next to the numbers rather than letting the label look authoritative.
    note = "Projects approved on or after 2019-07-01 only (contracts data starts FY2020)."
    if global_practice and rows:
        from_sector = sum(1 for r in rows if r.get("global_practice_source") == "dominant_sector")
        if from_sector:
            note += (f" Global Practice label from the project's dominant sector for {from_sector} of {len(rows)} projects "
                     f"(IEG has not rated them yet); from IEG ratings for the rest.")
    return ToolResult(ok=True, rows=[], seconds=seconds,
                      data={**result, "global_practice": global_practice, "region": region, "as_of_date": as_of_date,
                            "coverage_note": note})
