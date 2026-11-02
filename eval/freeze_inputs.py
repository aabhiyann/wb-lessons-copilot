"""Freeze the synthesize inputs of the run-4 backtest cases (step 3a of Abhiyan's Nov 2 brief).

For each case the run-4 trace holds the understand call's output (filters, related ids, themes) and the exact user
message the synthesize call received. The graph is replayed up to synthesize with those understand outputs (SQL
functions and searches are deterministic against the unchanged tables and index), the replayed prompt is compared
with the trace's, and the pre-synthesize state is saved so the grounding experiment can run any synthesize prompt
against it and verify the draft with the same context.

    .venv/bin/python eval/freeze_inputs.py data/logs/results_20261101T212926Z.json

Writes data/logs/frozen_states_run4.json (one entry per case: the state, the trace's user message, the match ratio).
"""
from __future__ import annotations

import difflib
import json
import sys
import time
from datetime import date
from pathlib import Path

import mlflow

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from src.agent import nodes  # noqa: E402
from src.agent.graph import default_toolbox, initial_state  # noqa: E402
from src.agent.llm import load_prompt  # noqa: E402

UNDERSTAND_START = "You turn a World Bank team leader"
SYNTHESIZE_START = "You help a World Bank team leader"


def llm_spans(trace) -> list:
    return [s for s in trace.data.spans if s.name == "llm_json"]


def replay(box, case: dict, understanding: dict, as_of_date: date) -> dict:
    """Run find_similar (with its one relaxation), procurement, retrieve and history on the frozen understanding."""
    # the understand node maps the model's filter words onto the allowed lists before find_similar runs; do the same
    normalized = nodes.normalize_filters(dict(understanding.get("filters") or {}), box.filter_values)
    filters = {k: v for k, v in normalized.filters.items() if v}
    state = initial_state(case["query"], filters=filters, related_project_ids=understanding.get("related_project_ids") or [],
                          as_of_date=as_of_date, exclude_project_id=case["exclude_project_id"])
    state["understanding"] = understanding
    state["in_scope"] = True
    for _ in range(2):
        update = nodes.find_similar(state, box)
        state.update(update)
        last = (update.get("events") or [{}])[-1]
        if last.get("status") != "relaxing":
            break
    for node in (nodes.procurement, nodes.retrieve, nodes.history):
        state.update(node(state, box))
        if state.get("thin_evidence") and node is nodes.retrieve:
            break
    return state


def main() -> None:
    results = json.loads(Path(sys.argv[1]).read_text())
    cases = {json.loads(l)["id"]: json.loads(l) for l in (REPO / "eval" / "backtest.jsonl").read_text().splitlines() if l.strip()}
    mlflow.set_tracking_uri("databricks")
    box = default_toolbox()
    _, template = load_prompt("synthesize")
    frozen = []
    started = time.monotonic()
    for row in results["sets"]["backtest"]["rows"]:
        case = cases[row["id"]]
        trace_id = row["full"].get("trace_id")
        trace = mlflow.get_trace(trace_id)
        spans = llm_spans(trace)
        understand = next((s for s in spans if str(s.inputs.get("system", "")).startswith(UNDERSTAND_START)), None)
        synth = next((s for s in spans if str(s.inputs.get("system", "")).startswith(SYNTHESIZE_START)), None)
        if understand is None or synth is None:
            frozen.append({"id": row["id"], "error": f"spans missing (understand {bool(understand)}, synthesize {bool(synth)})"})
            print(row["id"], "missing spans", flush=True)
            continue
        understanding = understand.outputs[0] if isinstance(understand.outputs, list) else understand.outputs
        as_of_date = date(case["as_of_fy"] - 1, 7, 1)
        state = replay(box, case, understanding, as_of_date)
        system, user = nodes.synthesize_messages(state, template, [])
        trace_user = str(synth.inputs.get("user", ""))
        ratio = difflib.SequenceMatcher(None, user, trace_user, autojunk=False).quick_ratio() if user != trace_user else 1.0
        frozen.append({"id": row["id"], "trace_id": trace_id, "target_lessons": case["target_lessons"], "as_of_fy": case["as_of_fy"],
                       "state": state, "trace_user": trace_user, "replayed_user": user, "exact_match": user == trace_user, "match_ratio": round(ratio, 4),
                       "trace_first_draft": synth.outputs[0] if isinstance(synth.outputs, list) else synth.outputs})
        print(f"{row['id']}: exact={user == trace_user} ratio={ratio:.4f} chunks={len(state.get('evidence_chunks') or [])} {time.monotonic() - started:.0f}s", flush=True)
    out = REPO / "data" / "logs" / "frozen_states_run4.json"
    out.write_text(json.dumps({"source": sys.argv[1], "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cases": frozen}, default=str))
    exact = sum(1 for f in frozen if f.get("exact_match"))
    print(f"wrote {out}: {len(frozen)} cases, {exact} exact prompt matches, mean ratio {sum(f.get('match_ratio', 0) for f in frozen) / max(1, len(frozen)):.4f}")


if __name__ == "__main__":
    main()
