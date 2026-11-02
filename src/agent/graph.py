"""The LangGraph state graph (phase 05, D5): fixed nodes, two bounded loops, conditional entry.

    [understand] -> find_similar -> (relax once) -> procurement -> retrieve -> history -> synthesize -> verify -> respond
                 \\-> respond (out of scope)                         \\-> respond (thin evidence)   \\-> synthesize (one retry)

`build_graph(toolbox)` compiles the graph with the toolbox bound into each node. `run` / `stream` /
`understand_only` are the entry points the API uses (D13: the agent lives inside the FastAPI app).
"""

from __future__ import annotations

import logging
from datetime import date
from functools import partial
from typing import Iterator

import time

import mlflow
from langgraph.graph import END, START, StateGraph

from src.agent import nodes, tools
from src.agent.nodes import MAX_SYNTHESIZE_ATTEMPTS, Toolbox
from src.agent.schemas import State
from src.etl.clean import fiscal_year

log = logging.getLogger("agent.graph")
RECURSION_LIMIT = 12


def _entry(state: State) -> str:
    return "find_similar" if state.get("filters_provided") else "understand"


def _after_understand(state: State) -> str:
    return "find_similar" if state.get("in_scope") else "respond"


def _after_find_similar(state: State) -> str:
    # relaxed flips to True in the node on the first short result; the second pass goes on regardless
    events = state.get("events") or []
    last = events[-1] if events else {}
    return "find_similar" if last.get("step") == "find_similar" and last.get("status") == "relaxing" else "procurement"


def _after_retrieve(state: State) -> str:
    return "respond" if state.get("thin_evidence") else "history"


def _after_verify(state: State) -> str:
    verification = state.get("verification") or {}
    if verification.get("passed") or (state.get("attempts") or 0) >= MAX_SYNTHESIZE_ATTEMPTS:
        return "respond"
    return "synthesize"


def build_graph(box: Toolbox):
    graph = StateGraph(State)
    for name in ("understand", "find_similar", "procurement", "retrieve", "history", "synthesize", "verify", "respond"):
        graph.add_node(name, partial(getattr(nodes, name), box=box))
    graph.add_conditional_edges(START, _entry, {"understand": "understand", "find_similar": "find_similar"})
    graph.add_conditional_edges("understand", _after_understand, {"find_similar": "find_similar", "respond": "respond"})
    graph.add_conditional_edges("find_similar", _after_find_similar, {"find_similar": "find_similar", "procurement": "procurement"})
    graph.add_edge("procurement", "retrieve")
    graph.add_conditional_edges("retrieve", _after_retrieve, {"history": "history", "respond": "respond"})
    graph.add_edge("history", "synthesize")
    graph.add_edge("synthesize", "verify")
    graph.add_conditional_edges("verify", _after_verify, {"synthesize": "synthesize", "respond": "respond"})
    graph.add_edge("respond", END)
    return graph.compile()


def initial_state(description: str, filters: dict | None = None, related_project_ids: list[str] | None = None,
                  as_of_date: date | None = None, exclude_project_id: str | None = None) -> State:
    return {
        "description": description, "filters": dict(filters or {}), "filters_provided": bool(filters),
        "in_scope": True, "relaxed": False, "related_project_ids": list(related_project_ids or []),
        "as_of_date": as_of_date, "as_of_fy": fiscal_year(as_of_date) if as_of_date else None,
        "exclude_project_id": exclude_project_id, "attempts": 0, "tool_errors": [], "events": [],
    }


class Agent:
    def __init__(self, box: Toolbox):
        self.box = box
        self.graph = build_graph(box)

    @mlflow.trace(name="lessons_copilot.run", span_type="AGENT")
    def run(self, description: str, filters: dict | None = None, related_project_ids: list[str] | None = None,
            as_of_date: date | None = None, exclude_project_id: str | None = None) -> dict:
        state = initial_state(description, filters, related_project_ids, as_of_date, exclude_project_id)
        _tag_trace(self.box)
        final = self.graph.invoke(state, config={"recursion_limit": RECURSION_LIMIT})
        output = final["output"]
        output["events"] = final.get("events", [])
        output["trace_id"] = _active_trace_id()
        return output

    def stream(self, description: str, filters: dict | None = None, related_project_ids: list[str] | None = None,
               as_of_date: date | None = None, exclude_project_id: str | None = None) -> Iterator[dict]:
        """Yield {"type": "step", ...} per node event as it happens, then {"type": "result", "output": ...}."""
        state = initial_state(description, filters, related_project_ids, as_of_date, exclude_project_id)
        started = time.monotonic()  # each step event carries the seconds since the run began (Nov 2: node timings)
        with mlflow.start_span(name="lessons_copilot.stream", span_type="AGENT") as span:
            span.set_inputs({"description": description, "filters": filters, "as_of_date": str(as_of_date)})
            _tag_trace(self.box)
            final_output = None
            for update in self.graph.stream(state, config={"recursion_limit": RECURSION_LIMIT}, stream_mode="updates"):
                for node_name, partial_state in update.items():
                    for ev in partial_state.get("events") or []:
                        yield {"type": "step", "node": node_name, "elapsed_s": round(time.monotonic() - started, 1), **ev}
                    if node_name == "respond":
                        final_output = partial_state["output"]
            if final_output is not None:
                final_output["trace_id"] = _active_trace_id()
                span.set_outputs({"coverage": final_output.get("coverage"), "findings": len(final_output.get("findings", []))})
                yield {"type": "result", "output": final_output}

    def understand_only(self, description: str) -> dict:
        """For the UI's filter-editing step: filters plus suggested related projects."""
        state = initial_state(description)
        update = nodes.understand(state, self.box)
        filters = update.get("filters") or {}
        suggestions = []
        if filters.get("country_iso2"):
            related = tools.find_related_projects(self.box.runner, filters["country_iso2"], filters.get("global_practice"))
            suggestions = related.rows if related.ok else []
        return {"in_scope": update.get("in_scope"), "filters": filters, "understanding": update.get("understanding"),
                "related_project_ids": update.get("related_project_ids") or [], "suggested_related_projects": suggestions[:10]}


def _active_trace_id() -> str | None:
    try:
        span = mlflow.get_current_active_span()
        return span.trace_id if span else mlflow.get_last_active_trace_id()
    except Exception:  # noqa: BLE001
        return None


def _tag_trace(box: Toolbox) -> None:
    """Tag the active trace with the model and prompt versions, so a trace can be tied to what produced it
    without opening the how_made payload. Best effort: tracing is observability, not the product."""
    try:
        from src.agent.llm import load_prompt
        tags = {"model": box.llm.model, "prompt.understand": load_prompt("understand")[0], "prompt.synthesize": load_prompt("synthesize")[0]}
        mlflow.update_current_trace(tags=tags)
    except Exception:  # noqa: BLE001
        pass


def default_toolbox(llm=None) -> Toolbox:
    """Real toolbox: warehouse, AI Search index, model, filter values loaded from gold_filter_values."""
    from src.agent.filters import FilterValues
    from src.agent.llm import Llm
    runner = tools.SqlRunner()
    rows = runner.run("SELECT field, value, label, n_projects FROM gold_filter_values")
    return Toolbox(runner=runner, index=tools.EvidenceIndex(), llm=llm or Llm(), filter_values=FilterValues(rows))
