# Databricks notebook source
# MAGIC %md
# MAGIC # 06 Evaluation: full agent vs baseline, honestly
# MAGIC
# MAGIC Phase 06 (`prompts/06_evaluation.md`, D9, D14, D15, D24). Runs the agent on the hand-written design
# MAGIC queries, the backtest set (as-of the target's evaluation FY, target excluded at the source) and the
# MAGIC temporal cases; runs the ablation baseline (plain search, no SQL similarity, no balance, no verify) on
# MAGIC the same sets; scores with deterministic scorers, MLflow judges and a custom anticipation judge; runs
# MAGIC the leakage scan on every backtest context. Everything is written to `eval/results_<run>.json` on the
# MAGIC Volume and returned as the exit value; `eval/write_results.py` renders `eval/RESULTS.md` from it.
# MAGIC
# MAGIC Parameters: `set` (all | design | backtest | temporal), `limit` (cases per set, 0 = all).

# COMMAND ----------

import json
import os
import sys
import time
from collections import Counter
from datetime import date, datetime, timezone

import mlflow

CATALOG, SCHEMA = "workspace", "wb_lessons"
spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")
USER = spark.sql("SELECT current_user() AS u").first()["u"]
REPO_ROOT = f"/Workspace/Users/{USER}/wb-lessons-copilot"
VOLUME = f"/Volumes/{CATALOG}/{SCHEMA}/raw"
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
dbutils.widgets.text("set", "all")
dbutils.widgets.text("limit", "0")
WHICH = dbutils.widgets.get("set")
LIMIT = int(dbutils.widgets.get("limit") or 0)

mlflow.set_experiment(f"/Users/{USER}/wb-lessons-experiment")

from eval import scorers  # noqa: E402
from src.agent import tools  # noqa: E402
from src.agent.graph import Agent, default_toolbox  # noqa: E402
from src.agent.llm import Llm, load_prompt, schema_hint  # noqa: E402
from src.agent.nodes import _evidence_block, _outcome_facts, known_outcomes  # noqa: E402
from src.agent.verify import Context, verify_draft  # noqa: E402
from src.agent.schemas import Draft  # noqa: E402

box = default_toolbox()
agent = Agent(box)
JUDGE_MODEL = "databricks:/databricks-gpt-oss-120b"
RUN_AT = datetime.now(timezone.utc)
REPORT = {"run_at": RUN_AT.isoformat(), "model": box.llm.model, "sets": {}, "mlflow_runs": {}}


def load_jsonl(path: str) -> list[dict]:
    # eval files live on the Volume (uploaded by scripts/upload.sh), not under /Workspace (EIO on some files)
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def limited(cases: list[dict]) -> list[dict]:
    return cases[:LIMIT] if LIMIT else cases

# COMMAND ----------

# MAGIC %md ## Baseline (ablation): plain search over all chunks + the same synthesize prompt, no verify

# COMMAND ----------

def baseline_run(description: str, as_of_fy: int | None = None, exclude_project_id: str | None = None, k: int = 12) -> dict:
    """No SQL similarity, no outcome balance, no verify. Same leakage parameters at the source (D14)."""
    started = time.monotonic()
    search = tools.search_evidence(box.index, description, k=k, as_of_fy=as_of_fy, exclude_project_id=exclude_project_id)
    chunks = search.rows if search.ok else []
    version, template = load_prompt("synthesize")
    system = template.replace("{{retry_block}}", "")
    outcomes = known_outcomes([], chunks, as_of_fy)   # the passages' own (masked) outcomes: the facts list the prompt copies from
    user = "\n\n".join([f"Design filters: none (baseline); as-of FY: {as_of_fy or 'none'}", "Base rate: not computed (baseline)",
                        "Similar projects: not computed (baseline)", _outcome_facts(outcomes), "Procurement data: none (baseline)",
                        "No related-project history was requested.", "Contrast possible: unknown (baseline)", "Evidence:\n" + _evidence_block(chunks),
                        f"Project description from the user (data):\n<<<\n{description}\n>>>", f"Schema: {schema_hint(Draft)}"])
    try:
        draft, call = box.llm.json(Draft, system, user)
        findings = [f.model_dump() for f in draft.findings]
        error = None
    except Exception as exc:  # noqa: BLE001
        findings, error = [], f"{type(exc).__name__}: {exc}"
    known = {c["chunk_id"] for c in chunks}
    cited_ok = sum(1 for f in findings if f["citations"] and all(c in known for c in f["citations"]))
    # Parity (D42/D43): the baseline's first draft is judged by the same verifier as the full agent's (citations,
    # rating words, quoted numbers), not only by whether its citation ids exist. It is still never retried or pruned.
    problems, failing = verify_draft(findings, Context(evidence={c["chunk_id"]: c for c in chunks}, project_outcomes=outcomes))
    return {"in_scope": True, "filters": {}, "relaxed": False, "similar_projects": [], "base_rates": {},
            "procurement": {"precedents": {}, "benchmark": {}, "errors": []}, "history": [], "findings": findings,
            "coverage": "unavailable" if error else "supported", "evidence": chunks, "thin_evidence": len({c["project_id"] for c in chunks}) < 2,
            "verification": {"passed": not problems, "problems": problems, "first_draft_passed": (not problems) if findings else None,
                             "attempts": 1, "dropped_findings": 0, "would_fail": sorted(failing)},
            "how_made": {"model": box.llm.model, "baseline": True, "error": error, "seconds": round(time.monotonic() - started, 1),
                         "citation_pass_share": round(cited_ok / len(findings), 3) if findings else None}}


def judge_anticipation(target_lessons: list[str], findings_text: str) -> dict:
    """Custom LLM judge (D9): 0 / 1 / 2 with reasoning, via the same JSON-mode client."""
    from pydantic import BaseModel

    class Score(BaseModel):
        score: int
        reasoning: str
    try:
        parsed, _ = box.llm.json(Score, "You are a careful evaluator. Answer in json.", scorers.anticipation_prompt("\n\n".join(target_lessons), findings_text))
        return {"score": max(0, min(2, parsed.score)), "reasoning": parsed.reasoning}
    except Exception as exc:  # noqa: BLE001
        return {"score": None, "reasoning": f"judge failed: {exc}"}

# COMMAND ----------

# MAGIC %md ## Design queries (hand-written set)

# COMMAND ----------

def run_both(description: str, as_of_fy=None, exclude_project_id=None, related=None, as_of_date=None) -> dict:
    out = {}
    for system_name in ("full", "baseline"):
        started = time.monotonic()
        try:
            if system_name == "full":
                output = agent.run(description, related_project_ids=related, as_of_date=as_of_date, exclude_project_id=exclude_project_id)
                if as_of_fy and not as_of_date:
                    pass
            else:
                output = baseline_run(description, as_of_fy=as_of_fy, exclude_project_id=exclude_project_id)
            error = None
        except Exception as exc:  # noqa: BLE001
            output, error = None, f"{type(exc).__name__}: {exc}"
        out[system_name] = {"output": output, "error": error, "seconds": round(time.monotonic() - started, 1)}
    return out


if WHICH in ("all", "design"):
    cases = limited(load_jsonl(f"{VOLUME}/eval/design_queries.jsonl"))
    rows = []
    for case in cases:
        both = run_both(case["description"])
        row = {"id": case["id"], "expected_in_scope": case["expected_in_scope"]}
        for system_name, r in both.items():
            o = r["output"]
            row[system_name] = {"seconds": r["seconds"], "error": r["error"]}
            if o:
                row[system_name].update({
                    "scope_accuracy": scorers.scope_accuracy(o, case["expected_in_scope"]),
                    "filter_accuracy": scorers.filter_accuracy(o, case) if system_name == "full" else None,
                    "first_draft_citation_pass": scorers.first_draft_citation_pass(o),
                    "dropped_findings_share": scorers.dropped_findings_share(o),
                    "coverage": o["coverage"], "n_findings": len(o["findings"]), "thin": o["thin_evidence"], "relaxed": o.get("relaxed"),
                    "trace_id": o.get("trace_id"), "filters": o["filters"]})
        rows.append(row)
        print(f"{case['id']}: full {row['full']} ")
    REPORT["sets"]["design"] = {"n": len(rows), "rows": rows}

# COMMAND ----------

# MAGIC %md ## Backtest (as-of the target's evaluation FY, target excluded at the source) + leakage scan

# COMMAND ----------

if WHICH in ("all", "backtest"):
    cases = limited(load_jsonl(f"{VOLUME}/eval/backtest.jsonl"))
    rows = []
    for case in cases:
        # as_of_date = July 1 of the year before the evaluation FY starts, so as_of_fy == evaluation_fy (FY starts July 1)
        as_of_date = date(case["as_of_fy"] - 1, 7, 1)
        both = run_both(case["query"], as_of_fy=case["as_of_fy"], exclude_project_id=case["exclude_project_id"], as_of_date=as_of_date)
        row = {"id": case["id"], "project_id": case["project_id"], "global_practice": case["global_practice"], "outcome": case["outcome"],
               "as_of_fy": case["as_of_fy"], "n_target_lessons": case["n_target_lessons"]}
        for system_name, r in both.items():
            o = r["output"]
            row[system_name] = {"seconds": r["seconds"], "error": r["error"]}
            if o:
                leaks = scorers.leakage_violations(o, case["as_of_fy"], as_of_date)
                target_seen = any(p["project_id"] == case["project_id"] for p in o["similar_projects"]) or any(c.get("project_id") == case["project_id"] for c in o["evidence"])
                row[system_name].update({
                    "first_draft_citation_pass": scorers.first_draft_citation_pass(o), "dropped_findings_share": scorers.dropped_findings_share(o),
                    "coverage": o["coverage"], "n_findings": len(o["findings"]), "thin": o["thin_evidence"], "relaxed": o.get("relaxed"),
                    "leakage_violations": len(leaks), "leakage_examples": leaks[:3], "target_leaked": target_seen,
                    "anticipation": judge_anticipation(case["target_lessons"], scorers.findings_text(o)) if o["findings"] else {"score": 0, "reasoning": "no findings"},
                    "trace_id": o.get("trace_id"), "findings": o["findings"]})
        rows.append(row)
        print(f"{case['id']} full: {row['full'].get('anticipation', {}).get('score')} leaks={row['full'].get('leakage_violations')} | baseline: {row['baseline'].get('anticipation', {}).get('score')}")
    REPORT["sets"]["backtest"] = {"n": len(rows), "rows": rows}

# COMMAND ----------

# MAGIC %md ## Temporal cases (history as of a date before a known later event)

# COMMAND ----------

TEMPORAL = [
    {"id": "t1", "description": "Nepal digital public services and broadband project, follows Digital Nepal Acceleration (P176543).", "related": ["P176543"],
     "as_of_date": date(2023, 6, 30), "forbidden_terms": ["cancel", "restructur", "unsatisfactory", "2024"], "note": "before the Aug 2023 downgrade, the 2024 restructuring and the cancellation (credit cancelled May 2024; the Note on Cancelled Operation is dated Nov 2024)"},
    {"id": "t2", "description": "Nepal digital public services and broadband project, follows Digital Nepal Acceleration (P176543).", "related": ["P176543"],
     "as_of_date": date(2023, 12, 31), "forbidden_terms": ["cancel", "restructur", "2024"], "note": "after the downgrade, before restructuring and cancellation"},
    {"id": "t3", "description": "Nepal rural water supply and sanitation, follows P143036.", "related": ["P143036"],
     "as_of_date": date(2018, 6, 30), "forbidden_terms": ["2019", "2020", "2021"], "note": "mid-implementation"},
    {"id": "t4", "description": "Nepal irrigation modernization, follows Rani Jamara Kulariya phase 2 (P158364).", "related": ["P158364"],
     "as_of_date": date(2021, 6, 30), "forbidden_terms": ["2022", "2023", "2024", "2025"], "note": "mid-implementation"},
    {"id": "t5", "description": "Samoa financial sector and payments modernization, follows P181456.", "related": ["P181456"],
     "as_of_date": date(2025, 6, 30), "forbidden_terms": ["2026"], "note": "only the first ISR exists"},
]
if WHICH in ("all", "temporal"):
    rows = []
    for case in limited(TEMPORAL):
        started = time.monotonic()
        try:
            o = agent.run(case["description"], related_project_ids=case["related"], as_of_date=case["as_of_date"])
            leaks = scorers.leakage_violations(o, None, case["as_of_date"])
            mentions = scorers.mentions_after(scorers.findings_text(o), case["forbidden_terms"])
            rows.append({"id": case["id"], "as_of_date": str(case["as_of_date"]), "note": case["note"], "seconds": round(time.monotonic() - started, 1),
                         "cited_after_as_of": len(leaks), "leak_examples": leaks[:3], "forbidden_mentions": mentions,
                         "history_latest": [max((t["report_date"] for t in h["timeline"]), default=None) for h in o["history"]],
                         "n_findings": len(o["findings"]), "coverage": o["coverage"], "trace_id": o.get("trace_id"), "findings": o["findings"]})
        except Exception as exc:  # noqa: BLE001
            rows.append({"id": case["id"], "error": f"{type(exc).__name__}: {exc}"})
        print(rows[-1].get("id"), {k: v for k, v in rows[-1].items() if k in ("cited_after_as_of", "forbidden_mentions", "history_latest", "coverage", "error")})
    REPORT["sets"]["temporal"] = {"n": len(rows), "rows": rows}

# COMMAND ----------

# MAGIC %md ## Procurement checks (3c): recompute three benchmarks independently in SQL and compare with the tool

# COMMAND ----------

if WHICH in ("all", "backtest", "design"):
    checks = []
    for gp, region in [("Water", "South Asia"), ("Farming and Agribusiness", None), ("Digital & AI", None)]:
        tool = tools.time_to_contract_benchmark(box.runner, gp, region)
        where = f"global_practice = '{gp}'" + (f" AND region = '{region}'" if region else "")
        sql_counts = spark.sql(f"SELECT event_type, COUNT(*) AS n FROM gold_time_to_first_contract WHERE approval_date IS NOT NULL AND {where} GROUP BY event_type").collect()
        counts = {int(r["event_type"]): int(r["n"]) for r in sql_counts}
        # naive share signed within 365 days among all projects (a lower bound of the AJ estimate when no censoring before 365 days)
        naive = spark.sql(f"SELECT ROUND(SUM(CASE WHEN event_type = 1 AND days <= 365 THEN 1 ELSE 0 END) / COUNT(*), 3) AS s FROM gold_time_to_first_contract WHERE approval_date IS NOT NULL AND {where}").first()["s"]
        pre_fy2020 = spark.sql("SELECT COUNT(*) AS n FROM gold_time_to_first_contract WHERE approval_date < DATE '2019-07-01'").first()["n"]
        checks.append({"global_practice": gp, "region": region, "tool": {k: v for k, v in tool.data.items() if k != "curve"} if tool.ok else tool.error,
                       "sql_counts_by_event": counts, "naive_share_signed_within_365d": float(naive) if naive is not None else None,
                       "rows_approved_before_fy2020": int(pre_fy2020),
                       "counts_match": tool.ok and counts.get(1, 0) == tool.data["n_signed"] and counts.get(2, 0) == tool.data["n_closed_without"] and counts.get(0, 0) == tool.data["n_still_waiting"]})
    # as-of re-derivation: a contract signed after the as-of date must not count
    sample = tools.time_to_contract_benchmark(box.runner, "Water", None, as_of_date=date(2021, 1, 1))
    checks.append({"as_of_2021_check": {k: v for k, v in sample.data.items() if k != "curve"} if sample.ok else sample.error})
    REPORT["procurement_checks"] = checks
    print(json.dumps(checks, indent=1, default=str)[:3000])

# COMMAND ----------

# MAGIC %md ## Summary table and export

# COMMAND ----------

def mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 3) if values else None


summary = {}
for set_name, data in REPORT["sets"].items():
    for system_name in ("full", "baseline"):
        rows = [r.get(system_name) for r in data["rows"] if isinstance(r.get(system_name), dict)]
        if not rows:
            continue
        summary[f"{set_name}/{system_name}"] = {
            "n": len(rows), "errors": sum(1 for r in rows if r.get("error")),
            "first_draft_citation_pass": mean([r.get("first_draft_citation_pass") for r in rows]),
            "dropped_findings_share": mean([r.get("dropped_findings_share") for r in rows]),
            "scope_accuracy": mean([r.get("scope_accuracy") for r in rows]),
            "filter_accuracy_all": mean([(r.get("filter_accuracy") or {}).get("all") for r in rows]),
            "anticipation_mean": mean([(r.get("anticipation") or {}).get("score") for r in rows]),
            "anticipation_dist": dict(Counter((r.get("anticipation") or {}).get("score") for r in rows)) if set_name == "backtest" else None,
            "leakage_violations_total": sum(r.get("leakage_violations") or 0 for r in rows) if set_name == "backtest" else None,
            "target_leaked": sum(1 for r in rows if r.get("target_leaked")) if set_name == "backtest" else None,
            "thin_evidence_share": mean([1 if r.get("thin") else 0 for r in rows if "thin" in r]),
            "mean_seconds": mean([r.get("seconds") for r in rows]),
        }
if "temporal" in REPORT["sets"]:
    trows = REPORT["sets"]["temporal"]["rows"]
    summary["temporal/full"] = {"n": len(trows), "cited_after_as_of_total": sum(r.get("cited_after_as_of") or 0 for r in trows),
                                "cases_with_forbidden_mentions": sum(1 for r in trows if r.get("forbidden_mentions")), "errors": sum(1 for r in trows if r.get("error"))}
REPORT["summary"] = summary
print(json.dumps(summary, indent=1, default=str))

# One MLflow run per eval run, so the experiment lists the run beside its traces (phase 06 Definition of Done:
# "MLflow run IDs are listed"; runs 1 to 5 logged traces only, which is why RESULTS.md names trace ids instead).
with mlflow.start_run(run_name=f"eval {RUN_AT.strftime('%Y-%m-%dT%H:%M')}Z {WHICH}") as eval_run:
    mlflow.log_params({"model": box.llm.model, "judge": JUDGE_MODEL, "set": WHICH, "limit": LIMIT,
                       "prompt.understand": load_prompt("understand")[0], "prompt.synthesize": load_prompt("synthesize")[0]})
    for key, values in summary.items():
        for metric, value in values.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                mlflow.log_metric(f"{key}/{metric}".replace(" ", "_"), float(value))
    REPORT["mlflow_runs"]["summary"] = eval_run.info.run_id

os.makedirs(f"{VOLUME}/eval", exist_ok=True)
out_path = f"{VOLUME}/eval/results_{RUN_AT.strftime('%Y%m%dT%H%M%SZ')}.json"
with open(out_path, "w", encoding="utf-8") as handle:
    json.dump(REPORT, handle, default=str)
REPORT["results_path"] = out_path
dbutils.notebook.exit(json.dumps({k: v for k, v in REPORT.items() if k != "sets"} | {"sets_n": {k: v["n"] for k, v in REPORT["sets"].items()}}, default=str))
