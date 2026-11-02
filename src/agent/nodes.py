"""Graph nodes (phase 05). One function per node; each returns a partial state update that includes one
or more `events` ({"step", "status", "detail"}) which the SSE stream shows as they happen.

All I/O goes through a `Toolbox` (SQL runner, search index, LLM, filter values) so the graph can run with
fakes in tests. Loop numbers come from docs/ARCHITECTURE.md and are constants here.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any

from src.agent import tools
from src.agent.filters import FilterValues, normalize_filters
from src.agent.llm import Llm, load_prompt, schema_hint
from src.agent.schemas import Draft, Finding, State, Understanding
from src.agent.verify import Context, normalize_citations, verify_draft
from src.etl.clean import fiscal_year

log = logging.getLogger("agent.nodes")

MIN_CLOSE_MATCHES = 5          # fewer than this -> relax once (drop country)
MIN_PROJECTS_WITH_EVIDENCE = 2  # fewer -> thin evidence, stop early
MIN_PROJECTS_PER_SIDE = 2       # fewer on a side -> no contrast
MAX_SYNTHESIZE_ATTEMPTS = 2
SIMILAR_MAX_ROWS = 25
EVIDENCE_PER_SIDE = 6
# D43: an open search across all projects runs beside the balanced one. The eval's search-only baseline, which
# searches everything, anticipated IEG lessons slightly better (0.70 vs 0.63); the balanced set is kept for the
# contrast and the open rows are added for breadth. Same leakage parameters as every other search.
OPEN_EVIDENCE_K = 6
HISTORY_EVIDENCE_K = 6
RELAX_DROPS = ("country_iso2",)


@dataclass
class Toolbox:
    runner: tools.SqlRunner
    index: tools.EvidenceIndex
    llm: Llm
    filter_values: FilterValues
    today: date | None = None


def event(step: str, status: str, detail: str = "", **extra) -> dict:
    return {"step": step, "status": status, "detail": detail, **extra}


def _as_of(state: State) -> tuple[date | None, int | None]:
    as_of_date = state.get("as_of_date")
    return as_of_date, state.get("as_of_fy") or (fiscal_year(as_of_date) if as_of_date else None)


# ---------------------------------------------------------------------------------------------

def understand(state: State, box: Toolbox) -> dict:
    version, template = load_prompt("understand")
    values = box.filter_values
    system = (template.replace("{{global_practices}}", ", ".join(values.allowed("global_practice")))
                      .replace("{{regions}}", ", ".join(values.allowed("region")))
                      .replace("{{instruments}}", ", ".join(values.allowed("instrument"))))
    user = f"Description:\n<<<\n{state['description']}\n>>>\nSchema: {schema_hint(Understanding)}"
    try:
        parsed, call = box.llm.json(Understanding, system, user)
    except Exception as error:  # noqa: BLE001
        return {"in_scope": False, "understanding": {"error": str(error)},
                "events": [event("understand", "error", f"model call failed: {error}")]}
    normalized = normalize_filters(parsed.filters.model_dump(), values)
    in_scope = parsed.in_scope and normalized.in_scope
    detail = (f"{'in scope' if in_scope else 'out of scope'}: {normalized.filters}"
              + (f"; unmatched {normalized.unmatched}" if normalized.unmatched else "")
              + (f"; related {parsed.related_project_ids}" if parsed.related_project_ids else ""))
    related = list(dict.fromkeys(list(state.get("related_project_ids") or []) + parsed.related_project_ids))
    return {"filters": normalized.filters, "in_scope": in_scope, "related_project_ids": related,
            "understanding": {**parsed.model_dump(), "unmatched": normalized.unmatched, "prompt_version": version,
                              "llm_seconds": round(call.seconds, 2)},
            "events": [event("understand", "done", detail, filters=normalized.filters)]}


def find_similar(state: State, box: Toolbox) -> dict:
    filters = dict(state.get("filters") or {})
    as_of_date, as_of_fy = _as_of(state)
    result = tools.find_similar_projects(box.runner, filters.get("global_practice"), filters.get("region"),
                                         filters.get("country_iso2"), filters.get("instrument"), SIMILAR_MAX_ROWS,
                                         as_of_fy, state.get("exclude_project_id"))
    if not result.ok:
        return {"similar_projects": [], "tool_errors": (state.get("tool_errors") or []) + [f"find_similar: {result.error}"],
                "events": [event("find_similar", "error", result.error)]}
    rows = result.rows
    n_close = result.data["n_close"]
    update: dict[str, Any] = {"similar_projects": rows}
    relax = n_close < MIN_CLOSE_MATCHES and not state.get("relaxed") and any(filters.get(k) for k in RELAX_DROPS)
    if relax:
        for key in RELAX_DROPS:
            filters.pop(key, None)
        update.update({"relaxed": True, "filters": filters})
        detail = f"{len(rows)} projects, {n_close} close matches (< {MIN_CLOSE_MATCHES}): relaxing once, dropping country"
    else:
        detail = f"{len(rows)} similar projects, {n_close} close matches" + (" (after relaxing)" if state.get("relaxed") else "")
    breakdown = tools.rating_breakdown(box.runner, filters.get("global_practice"), filters.get("region"), as_of_fy,
                                       state.get("exclude_project_id"))
    if breakdown.ok:
        by_scope = breakdown.data["by_scope"]
        scoped = by_scope.get(filters.get("region")) or by_scope.get("ALL") or {}
        update["base_rates"] = {"scope": filters.get("region") if filters.get("region") in by_scope else "ALL",
                                "n": _int(scoped.get("n")), "n_successful": _int(scoped.get("n_successful")),
                                "share_successful": _float(scoped.get("share_successful")), "all": by_scope}
        if update["base_rates"]["n"]:
            # the base rate is the first number worth watching while the run streams
            detail += f"; base rate {round(100 * (update['base_rates']['share_successful'] or 0))}% successful of {update['base_rates']['n']} rated"
            detail += f" in {update['base_rates']['scope']}" if update["base_rates"]["scope"] != "ALL" else " overall"
    else:
        update["tool_errors"] = (state.get("tool_errors") or []) + [f"rating_breakdown: {breakdown.error}"]
    update["events"] = [event("find_similar", "relaxing" if relax else "done", detail, n=len(rows), n_close=n_close)]
    return update


def procurement(state: State, box: Toolbox) -> dict:
    as_of_date, _ = _as_of(state)
    filters = state.get("filters") or {}
    project_ids = [p["project_id"] for p in state.get("similar_projects") or []]
    profile = tools.procurement_profile(box.runner, project_ids, as_of_date)
    bench = tools.time_to_contract_benchmark(box.runner, filters.get("global_practice"), filters.get("region"), as_of_date)
    errors = [f"procurement_profile: {profile.error}"] if not profile.ok else []
    errors += [f"time_to_contract_benchmark: {bench.error}"] if not bench.ok else []
    data = {"precedents": {"rows": profile.rows, **{k: v for k, v in profile.data.items()}} if profile.ok else {},
            "benchmark": bench.data if bench.ok else {}, "errors": errors}
    if bench.ok and bench.data.get("by_horizon"):
        detail = (f"{profile.data.get('n_with_contracts', 0)} of {len(project_ids)} similar projects have contract data; "
                  f"benchmark n={bench.data['n']} ({bench.data['n_signed']} signed, {bench.data['n_closed_without']} closed without, "
                  f"{bench.data['n_still_waiting']} waiting); by 12 months {bench.data['by_horizon'].get('12m')}")
    else:
        detail = f"{profile.data.get('n_with_contracts', 0)} of {len(project_ids)} similar projects have contract data; benchmark unavailable"
    return {"procurement": data, "tool_errors": (state.get("tool_errors") or []) + errors,
            "events": [event("procurement", "done" if not errors else "partial", detail)]}


def retrieve(state: State, box: Toolbox) -> dict:
    as_of_date, as_of_fy = _as_of(state)
    similar = state.get("similar_projects") or []
    themes = (state.get("understanding") or {}).get("themes") or []
    query = state["description"] if not themes else f"{state['description']}\nThemes: {', '.join(themes)}"
    result = tools.balanced_evidence(box.index, query, similar, EVIDENCE_PER_SIDE, as_of_fy, state.get("exclude_project_id"))
    if not result.ok and not result.rows:
        return {"evidence_chunks": [], "thin_evidence": True, "evidence_sides": {},
                "tool_errors": (state.get("tool_errors") or []) + [f"retrieve: {result.error}"],
                "events": [event("retrieve", "error", result.error)]}
    sides = {k: v for k, v in result.data.items()}
    # Thin-evidence and contrast counts come from the balanced rows only: open rows are breadth, not comparables.
    thin = sides.get("projects_total", 0) < MIN_PROJECTS_WITH_EVIDENCE
    balanced = [dict(c, retrieval="balanced") for c in result.rows]
    open_rows, open_error = open_evidence(box, query, balanced, OPEN_EVIDENCE_K, as_of_fy, state.get("exclude_project_id"))
    sides["open_passages"] = len(open_rows)
    detail = (f"{len(balanced)} passages from {sides.get('projects_total', 0)} projects "
              f"({sides.get('projects_successful', 0)} successful, {sides.get('projects_unsuccessful', 0)} unsuccessful)"
              + (f"; {len(open_rows)} more from an open search across all projects" if open_rows else "")
              + ("; evidence thin" if thin else ""))
    errors = (state.get("tool_errors") or []) + ([f"retrieve (open search): {open_error}"] if open_error else [])
    return {"evidence_chunks": balanced + open_rows, "evidence_sides": sides, "thin_evidence": thin, "tool_errors": errors,
            "events": [event("retrieve", "thin" if thin else "done", detail, **{k: v for k, v in sides.items() if isinstance(v, int)})]}


def open_evidence(box: Toolbox, query: str, already: list[dict], k: int, as_of_fy: int | None,
                  exclude_project_id: str | None) -> tuple[list[dict], str | None]:
    """Passages from any project, minus the ones the balanced search already returned, tagged retrieval="open".
    A failure here is reported, not fatal: the balanced rows still stand on their own."""
    if k <= 0:
        return [], None
    result = tools.search_evidence(box.index, query, k=k, as_of_fy=as_of_fy, exclude_project_id=exclude_project_id)
    if not result.ok:
        return [], result.error
    seen = {c["chunk_id"] for c in already}
    return [dict(c, retrieval="open") for c in result.rows if c["chunk_id"] not in seen], None


def history(state: State, box: Toolbox) -> dict:
    related = state.get("related_project_ids") or []
    if not related:
        return {"history": [], "events": [event("history", "skipped", "no related projects named")]}
    as_of_date, _ = _as_of(state)
    timelines, errors = [], []
    for project_id in related:
        timeline = tools.get_project_history(box.runner, project_id, as_of_date)
        if not timeline.ok:
            errors.append(f"history {project_id}: {timeline.error}")
            continue
        passages = tools.search_history_evidence(box.index, state["description"], project_id, as_of_date, HISTORY_EVIDENCE_K)
        events_with_ids = []
        for i, e in enumerate(timeline.rows):
            events_with_ids.append({**e, "event_id": f"event:{project_id}:{i}"})
        timelines.append({"project_id": project_id, "timeline": timeline.data["timeline"], "change_events": events_with_ids,
                          "evidence": passages.rows if passages.ok else [], "as_of_date": as_of_date.isoformat() if as_of_date else None,
                          "n_reports": timeline.data["n_reports"]})
    detail = "; ".join(f"{t['project_id']}: {t['n_reports']} reports, {len(t['change_events'])} changes, {len(t['evidence'])} passages" for t in timelines) or "no history data"
    return {"history": timelines, "tool_errors": (state.get("tool_errors") or []) + errors,
            "events": [event("history", "done" if timelines else "empty", detail)]}


# ---------------------------------------------------------------------------------------------
# synthesize: build the context window in a fixed order, call the model, validate
# ---------------------------------------------------------------------------------------------

def _int(value):
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _similar_table(similar: list[dict], as_of_fy: int | None) -> str:
    lines = ["project_id | name | country | instrument | outcome (as of date) | evaluation_fy | match_score"]
    for p in similar[:SIMILAR_MAX_ROWS]:
        outcome = p.get("outcome")
        if as_of_fy and _int(p.get("evaluation_fy")) and _int(p["evaluation_fy"]) >= as_of_fy:
            outcome = "unknown"
        lines.append(f"{p.get('project_id')} | {str(p.get('project_name') or p.get('name') or '')[:50]} | {p.get('country_iso2')} | "
                     f"{p.get('instrument')} | {outcome} | {p.get('evaluation_fy')} | {p.get('match_score')}")
    return "\n".join(lines)


def citable_by_project(state: State) -> dict[str, list[str]]:
    """project id -> every citable id of that project in this run's input (passages, change events, procurement rows),
    for repairing a citation written as a bare project id (verify.normalize_citations)."""
    by_project: dict[str, list[str]] = {}
    def add(project_id, cite_id):
        if project_id and cite_id:
            by_project.setdefault(project_id, []).append(cite_id)
    for c in state.get("evidence_chunks") or []:
        add(c.get("project_id"), c.get("chunk_id"))
    for h in state.get("history") or []:
        for c in h.get("evidence") or []:
            add(c.get("project_id") or h.get("project_id"), c.get("chunk_id"))
        for e in h.get("change_events") or []:
            add(e.get("project_id") or h.get("project_id"), e.get("event_id"))
    for row_id in benchmark_rows_for(state):
        if row_id.startswith("proc:"):
            add(row_id[len("proc:"):], row_id)
    return by_project


def benchmark_rows_for(state: State) -> dict[str, dict]:
    """Citable rows from the procurement node: one benchmark row and one per precedent project."""
    rows: dict[str, dict] = {}
    proc = state.get("procurement") or {}
    bench = proc.get("benchmark") or {}
    if bench.get("n"):
        rows["bench:time_to_first_contract"] = {"row_id": "bench:time_to_first_contract", **{k: v for k, v in bench.items() if k != "curve"}}
    for r in (proc.get("precedents") or {}).get("rows") or []:
        rows[f"proc:{r['project_id']}"] = {"row_id": f"proc:{r['project_id']}", **r}
    return rows


def _procurement_block(state: State) -> str:
    rows = benchmark_rows_for(state)
    if not rows:
        return "Procurement data: none available for these projects."
    lines = ["Procurement rows (cite by id):"]
    for rid, r in rows.items():
        compact = {k: v for k, v in r.items() if k not in ("row_id", "curve") and v not in (None, [], {})}
        lines.append(f"- {rid}: {compact}")
    return "\n".join(lines)


def _history_block(state: State) -> str:
    blocks = []
    for h in state.get("history") or []:
        lines = [f"Related project {h['project_id']} (as of {h.get('as_of_date') or 'today'}):", "ISR timeline: report_date | seq | ratings"]
        for t in h["timeline"]:
            lines.append(f"  {t['report_date']} | {t.get('sequence_number')} | {t.get('ratings')}")
        lines.append("Change events (cite by event_id):")
        for e in h["change_events"]:
            lines.append(f"  {e['event_id']}: {e['field']} {e['previous_value']} -> {e['current_value']} ({e['change_type']}) on {e['current_date']}, doc {e.get('current_doc_id')} p.{e.get('current_page')}")
        for c in h["evidence"]:
            lines.append(f'<evidence id="{c["chunk_id"]}" project="{c.get("project_id")}" outcome="n/a" source="{c.get("source_type")}" '
                         f'section="{c.get("section")}" date="{c.get("doc_date")}">{_as_data(c["text"])}</evidence>')
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) if blocks else "No related-project history was requested."


def _as_data(text: str) -> str:
    """Passage text goes inside <evidence> tags as data; angle brackets in it must not open or close a tag."""
    return str(text).replace("<", "&lt;").replace(">", "&gt;")


def _evidence_block(chunks: list[dict]) -> str:
    return "\n".join(f'<evidence id="{c["chunk_id"]}" project="{c.get("project_id")}" outcome="{c.get("outcome")}" '
                     f'source="{c.get("source_type")}" section="{c.get("section")}" retrieval="{c.get("retrieval") or "balanced"}">'
                     f'{_as_data(c["text"])}</evidence>' for c in chunks)


def known_outcomes(similar: list[dict], chunks: list[dict], as_of_fy: int | None) -> dict[str, str | None]:
    """project_id -> IEG outcome as it was known at the as-of date, or None. Similar projects first (their
    outcome is masked here by evaluation_fy, D24); projects that only appear through evidence passages use the
    passage's outcome, which search_evidence already masked the same way."""
    outcomes: dict[str, str | None] = {}
    for p in similar:
        known = p.get("outcome")
        if as_of_fy and _int(p.get("evaluation_fy")) and _int(p["evaluation_fy"]) >= as_of_fy:
            known = None
        outcomes[p["project_id"]] = known
    for c in chunks:
        pid = c.get("project_id")
        if pid and pid not in outcomes:
            outcome = c.get("outcome")
            outcomes[pid] = None if outcome in (None, "", tools.UNKNOWN) else outcome
    return outcomes


def _outcome_facts(outcomes: dict[str, str | None]) -> str:
    """The copy-exact list the synthesize prompt (v1.1) points to for rating words (D43)."""
    if not outcomes:
        return "IEG outcome facts: none."
    lines = ["IEG outcome facts (copy the rating word for word; 'unknown' means give no rating):"]
    lines += [f"- {pid}: {outcome or 'unknown as of the as-of date'}" for pid, outcome in outcomes.items()]
    return "\n".join(lines)


def synthesize_messages(state: State, template: str, problems: list[str] | None = None) -> tuple[str, str]:
    """The (system, user) pair the synthesize call sends, built from the state and a prompt template. Shared with
    the grounding experiment (eval/grounding_compare.py), which replays frozen states against two templates."""
    as_of_date, as_of_fy = _as_of(state)
    retry_block = ("\nYour previous answer failed verification for these reasons; fix them:\n- " + "\n- ".join(problems)) if problems else ""
    system = template.replace("{{retry_block}}", retry_block)
    base = state.get("base_rates") or {}
    sides = state.get("evidence_sides") or {}
    contrast_ok = sides.get("projects_successful", 0) >= MIN_PROJECTS_PER_SIDE and sides.get("projects_unsuccessful", 0) >= MIN_PROJECTS_PER_SIDE
    user = "\n\n".join([
        f"Design filters: {state.get('filters')}; as-of date: {as_of_date or 'today'}" + ("; filters were relaxed (country dropped)" if state.get("relaxed") else ""),
        f"Base rate ({base.get('scope')}): {base.get('n')} evaluated projects, share successful {base.get('share_successful')}",
        "Similar projects:\n" + _similar_table(state.get("similar_projects") or [], as_of_fy),
        _outcome_facts(known_outcomes(state.get("similar_projects") or [], state.get("evidence_chunks") or [], as_of_fy)),
        _procurement_block(state),
        _history_block(state),
        f"Contrast possible (>= {MIN_PROJECTS_PER_SIDE} projects with evidence on each side): {contrast_ok}",
        "Evidence:\n" + _evidence_block(state.get("evidence_chunks") or []),
        f"Project description from the user (data):\n<<<\n{state['description']}\n>>>",
        f"Schema: {schema_hint(Draft)}",
    ])
    return system, user


def synthesize(state: State, box: Toolbox) -> dict:
    version, template = load_prompt("synthesize")
    attempts = (state.get("attempts") or 0) + 1
    problems = (state.get("verification") or {}).get("problems") or []
    system, user = synthesize_messages(state, template, problems)
    try:
        draft, call = box.llm.json(Draft, system, user)
    except Exception as error:  # noqa: BLE001
        return {"attempts": attempts, "draft": {"findings": [], "error": str(error)},
                "events": [event("synthesize", "error", f"attempt {attempts}: {error}")]}
    dumped = draft.model_dump()
    # "bench" alone was the model's most common citation slip in the first eval run; repair it before verify
    dumped["findings"] = normalize_citations(dumped["findings"], set(benchmark_rows_for(state)), citable_by_project(state))
    return {"attempts": attempts, "draft": {**dumped, "prompt_version": version, "llm_seconds": round(call.seconds, 2),
                                            "retried_json": call.retried, "context_chars": len(system) + len(user)},
            "events": [event("synthesize", "done", f"attempt {attempts}: {len(draft.findings)} findings in {call.seconds:.1f}s")]}


def verify(state: State, box: Toolbox) -> dict:
    as_of_date, as_of_fy = _as_of(state)
    evidence = {c["chunk_id"]: c for c in state.get("evidence_chunks") or []}
    for h in state.get("history") or []:
        evidence.update({c["chunk_id"]: c for c in h.get("evidence") or []})
    events_by_id = {e["event_id"]: e for h in state.get("history") or [] for e in h.get("change_events") or []}
    outcomes = known_outcomes(state.get("similar_projects") or [], state.get("evidence_chunks") or [], as_of_fy)
    history_ratings: dict[str, set[str]] = {}
    history_dates: set[str] = set()
    for h in state.get("history") or []:
        seen = history_ratings.setdefault(h["project_id"], set())
        for t in h.get("timeline") or []:
            seen.update(str(v) for v in (t.get("ratings") or {}).values() if v)
            if t.get("report_date"):
                history_dates.add(str(t["report_date"])[:10])
        for e in h.get("change_events") or []:
            seen.update(str(e[k]) for k in ("previous_value", "current_value") if e.get(k))
    context = Context(evidence=evidence, change_events=events_by_id, benchmark_rows=benchmark_rows_for(state),
                      project_outcomes=outcomes, history_ratings=history_ratings, history_dates=history_dates, base_rates={k: v for k, v in (state.get("base_rates") or {}).items() if k != "all"},
                      as_of_date=as_of_date)
    draft = state.get("draft") or {}
    attempts = state.get("attempts") or 0
    previous = state.get("verification") or {}
    if draft.get("error"):
        # Nothing to verify: the model call failed. Not a pass (first_draft_passed stays None for the eval),
        # and the graph may still retry synthesize once (seen Nov 1 as "verify passed, 0 findings" on a 429).
        problem = f"synthesize failed: {str(draft['error'])[:300]}"
        log = (previous.get("attempt_log") or []) + [{"attempt": attempts, "findings": 0, "failing": 0, "problems": [problem]}]
        return {"verification": {"passed": False, "problems": [problem], "failing": [], "attempts": attempts,
                                 "first_draft_passed": previous.get("first_draft_passed") if attempts > 1 else None,
                                 "attempt_log": log},
                "events": [event("verify", "retry" if attempts < MAX_SYNTHESIZE_ATTEMPTS else "failed", problem,
                                 n_findings=0, n_failing=0, n_problems=1, problems=[problem])]}
    findings = draft.get("findings") or []
    problems, failing = verify_draft(findings, context)
    # The log keeps every attempt's counts and problems, so the UI can show the loop (attempt 1 failed on these,
    # attempt 2 passed) instead of only the last state. Shown in the step list and "How this answer was made".
    entry = {"attempt": attempts, "findings": len(findings), "failing": len(set(failing)), "problems": problems}
    verification = {"passed": not problems, "problems": problems, "failing": failing, "attempts": attempts,
                    "first_draft_passed": previous.get("first_draft_passed") if attempts > 1 else not problems,
                    "attempt_log": (previous.get("attempt_log") or []) + [entry]}
    status = "passed" if not problems else ("retry" if attempts < MAX_SYNTHESIZE_ATTEMPTS else "failed")
    return {"verification": verification,
            "events": [event("verify", status, f"{len(findings)} findings, {len(problems)} problems" + (f": {problems[0]}" if problems else ""),
                             n_findings=len(findings), n_failing=len(set(failing)), n_problems=len(problems), problems=problems[:4])]}


def _contrast_counts_ok(sides: dict) -> bool:
    """The same rule synthesize is told: at least MIN_PROJECTS_PER_SIDE projects with passages on each side."""
    return sides.get("projects_successful", 0) >= MIN_PROJECTS_PER_SIDE and sides.get("projects_unsuccessful", 0) >= MIN_PROJECTS_PER_SIDE


def _no_contrast_message(sides: dict) -> str:
    s, u = sides.get("projects_successful", 0), sides.get("projects_unsuccessful", 0)
    # A caveat, not a claim of absence: the model may still compare projects (live on Nov 2 it contrasted a
    # procurement row against the one unsuccessful project), so the banner says what such a comparison rests on.
    return (f"Thin contrast: {s} successful and {u} unsuccessful projects have passages; a comparison needs at least "
            f"{MIN_PROJECTS_PER_SIDE} on each side, so any difference drawn between them rests on too few cases.")


def respond(state: State, box: Toolbox) -> dict:
    as_of_date, as_of_fy = _as_of(state)
    draft = state.get("draft") or {}
    verification = state.get("verification") or {}
    findings = draft.get("findings") or []
    dropped = 0
    if verification and not verification.get("passed"):
        failing = set(verification.get("failing") or [])
        kept = [f for i, f in enumerate(findings) if i not in failing]
        dropped = len(findings) - len(kept)
        findings = kept
    errors = state.get("tool_errors") or []
    understand_error = (state.get("understanding") or {}).get("error")
    if understand_error:
        # The model never read the description (rate limit, outage): say that, not "out of scope" (review, Nov 1).
        coverage, message = "unavailable", f"The model call failed before the description could be read, so nothing was run: {str(understand_error)[:200]}"
    elif not state.get("in_scope", True):
        coverage, message = "unavailable", "This request is outside what the copilot covers (World Bank project design in the loaded Global Practices)."
    elif state.get("thin_evidence"):
        coverage, message = "incomplete", "Fewer than 2 comparable projects have evidence for this design; showing what exists."
    elif errors:
        coverage, message = "unavailable" if not findings else "incomplete", "Some tools failed: " + "; ".join(errors)
    elif draft.get("error"):
        coverage, message = "unavailable", f"The model call failed, so there are no findings: {str(draft['error'])[:200]}"
    elif not findings:
        coverage, message = "incomplete", "No verified findings."
    elif dropped:
        coverage, message = "incomplete", f"{dropped} finding(s) dropped because their citations could not be verified."
    elif not _contrast_counts_ok(state.get("evidence_sides") or {}):
        # The banner is written from the retrieval counts, never from the model's notes: on Nov 2 the model's
        # note leaked its own flag name ("contrast_possible is false") into the UI, and once contradicted the counts.
        coverage, message = "incomplete", _no_contrast_message(state.get("evidence_sides") or {})
    else:
        coverage, message = "supported", None
    similar = []
    for p in state.get("similar_projects") or []:
        outcome, score, successful = p.get("outcome"), _int(p.get("outcome_score")), p.get("successful")
        if as_of_fy and _int(p.get("evaluation_fy")) and _int(p["evaluation_fy"]) >= as_of_fy:
            outcome, score, successful = "unknown", None, "unknown"
        similar.append({"project_id": p["project_id"], "name": p.get("project_name") or p.get("name"), "country_iso2": p.get("country_iso2"),
                        "country_name": p.get("country_name"), "region": p.get("region"), "instrument": p.get("instrument"),
                        "outcome": outcome, "outcome_score": score, "successful": successful, "evaluation_fy": _int(p.get("evaluation_fy")),
                        "match_score": _int(p.get("match_score")), "is_close_match": str(p.get("is_close_match")).lower() == "true",
                        "has_lessons": str(p.get("has_lessons")).lower() == "true", "has_docs": str(p.get("has_docs")).lower() == "true"})
    evidence = [{"chunk_id": c["chunk_id"], "retrieval": c.get("retrieval") or "history", "project_id": c.get("project_id"), "source_type": c.get("source_type"), "section": c.get("section"),
                 "text": c["text"], "outcome": None if c.get("outcome") in (None, "unknown") else c.get("outcome"),
                 "successful": c.get("successful"), "evaluation_fy": _int(c.get("evaluation_fy")),
                 "doc_date": str(c.get("doc_date")) if c.get("doc_date") else None, "url": c.get("doc_url")}
                for c in (state.get("evidence_chunks") or []) + [c for h in state.get("history") or [] for c in h.get("evidence") or []]]
    output = {
        "in_scope": state.get("in_scope", True), "filters": state.get("filters") or {}, "relaxed": bool(state.get("relaxed")),
        "similar_projects": similar, "base_rates": {k: v for k, v in (state.get("base_rates") or {}).items() if k != "all"},
        "procurement": {"precedents": {k: v for k, v in ((state.get("procurement") or {}).get("precedents") or {}).items()},
                        "benchmark": (state.get("procurement") or {}).get("benchmark") or {},
                        "errors": (state.get("procurement") or {}).get("errors") or []},
        "history": [{k: v for k, v in h.items() if k != "n_reports"} for h in state.get("history") or []],
        "findings": [Finding(**f).model_dump() for f in findings],
        "coverage": coverage, "evidence": evidence, "thin_evidence": bool(state.get("thin_evidence")),
        "verification": {"passed": bool(verification.get("passed")), "problems": verification.get("problems") or [],
                         "first_draft_passed": verification.get("first_draft_passed"), "attempts": state.get("attempts") or 0,
                         "dropped_findings": dropped, "attempt_log": verification.get("attempt_log") or []},
        # the understand node does not run when the browser sends proposed filters; the version in use is still the loaded one
        "how_made": {"model": box.llm.model, "prompt_versions": {"understand": (state.get("understanding") or {}).get("prompt_version") or load_prompt("understand")[0],
                                                                "synthesize": draft.get("prompt_version")},
                     "as_of_date": as_of_date.isoformat() if as_of_date else None, "as_of_fy": as_of_fy,
                     "exclude_project_id": state.get("exclude_project_id"), "relaxed": bool(state.get("relaxed")),
                     "evidence_sides": state.get("evidence_sides") or {}, "tool_errors": errors,
                     "context_chars": draft.get("context_chars"), "notes": draft.get("notes")},
        "message": message,
    }
    return {"output": output, "events": [event("respond", "done", f"coverage={coverage}, {len(findings)} findings" + (f", {dropped} dropped" if dropped else ""))]}
