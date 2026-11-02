"""Per-node latency from the step events of live runs, and the model/search split from MLflow trace spans.

    .venv/bin/python eval/node_timings.py data/logs/nepal_run_1.sse data/logs/nepal_run_2.sse ... [--traces tr-...,tr-...]

Each step event carries `elapsed_s` (seconds since the run began, stamped in Agent.stream). A node's time is the
gap between the previous event and its own; synthesize and verify can appear twice (the retry). Trace spans give
the share spent in model calls (`llm_json`) and searches (`search_evidence`); the rest is SQL tools and glue.
"""
from __future__ import annotations

import json
import sys
from collections import OrderedDict
from pathlib import Path


def parse_sse(path: Path) -> tuple[list[dict], dict | None]:
    steps, result, event = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("event: "):
            event = line[7:].strip()
        elif line.startswith("data: ") and event:
            data = json.loads(line[6:])
            if event == "step":
                steps.append(data)
            elif event == "result":
                result = data
            event = None
    return steps, result


def node_durations(steps: list[dict]) -> OrderedDict:
    """Ordered {label: seconds}; a repeated step (retry) gets a numbered label."""
    out: OrderedDict = OrderedDict()
    previous = 0.0
    seen: dict[str, int] = {}
    for s in steps:
        if "elapsed_s" not in s:
            continue
        seen[s["step"]] = seen.get(s["step"], 0) + 1
        label = s["step"] if seen[s["step"]] == 1 else f"{s['step']} (attempt {seen[s['step']]})"
        # relaxing emits two find_similar events; keep the gap on the second so the node is counted once
        if s["step"] == "find_similar" and s.get("status") == "relaxing":
            seen[s["step"]] -= 1
            continue
        out[label] = round(s["elapsed_s"] - previous, 1)
        previous = s["elapsed_s"]
    out["total"] = round(previous, 1)
    return out


def trace_split(trace_ids: list[str]) -> list[dict]:
    import mlflow
    mlflow.set_tracking_uri("databricks")
    rows = []
    for tid in trace_ids:
        try:
            t = mlflow.get_trace(tid)
        except Exception as exc:  # noqa: BLE001
            rows.append({"trace": tid, "error": str(exc)[:120]})
            continue
        spans = t.data.spans if t and t.data else []
        total = max((s.end_time_ns - s.start_time_ns) for s in spans if s.parent_id is None) / 1e9 if spans else None
        llm = sum((s.end_time_ns - s.start_time_ns) for s in spans if s.name == "llm_json") / 1e9
        search = sum((s.end_time_ns - s.start_time_ns) for s in spans if s.name == "search_evidence") / 1e9
        rows.append({"trace": tid, "total_s": round(total, 1) if total else None, "model_s": round(llm, 1), "search_s": round(search, 1),
                     "other_s": round(total - llm - search, 1) if total else None, "llm_calls": sum(1 for s in spans if s.name == "llm_json")})
    return rows


def main() -> None:
    args = sys.argv[1:]
    traces = []
    if "--traces" in args:
        i = args.index("--traces")
        traces = args[i + 1].split(",")
        args = args[:i] + args[i + 2:]
    tables = []
    for path in args:
        steps, result = parse_sse(Path(path))
        durations = node_durations(steps)
        verification = (result or {}).get("verification") or {}
        tables.append({"run": Path(path).name, "durations": durations, "attempts": verification.get("attempts"),
                       "first_draft_passed": verification.get("first_draft_passed"), "findings": len((result or {}).get("findings") or [])})
    labels: list[str] = []
    for t in tables:
        for k in t["durations"]:
            if k not in labels:
                labels.append(k)
    print("| node | " + " | ".join(t["run"] for t in tables) + " |")
    print("|---|" + "---:|" * len(tables))
    for label in labels:
        print(f"| {label} | " + " | ".join(str(t["durations"].get(label, "")) for t in tables) + " |")
    print("| attempts / first draft passed / findings | " + " | ".join(f"{t['attempts']} / {t['first_draft_passed']} / {t['findings']}" for t in tables) + " |")
    if traces:
        print()
        print("| trace | total s | model s | search s | other s | model calls |")
        print("|---|---:|---:|---:|---:|---:|")
        for r in trace_split(traces):
            if "error" in r:
                print(f"| {r['trace']} | error: {r['error']} | | | | |")
            else:
                print(f"| {r['trace']} | {r['total_s']} | {r['model_s']} | {r['search_s']} | {r['other_s']} | {r['llm_calls']} |")


if __name__ == "__main__":
    main()
