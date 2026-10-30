# Databricks notebook source
# MAGIC %md
# MAGIC # 05 Agent: six example runs with tracing
# MAGIC
# MAGIC Phase 05 (`prompts/05_agent.md`). Runs the LangGraph agent from `src/agent` against the real tools
# MAGIC (SQL warehouse functions from 04, the AI Search index from 03, the D12 model) on six descriptions,
# MAGIC prints each output and its trace, and returns everything as the exit value so the laptop can paste
# MAGIC real outputs and latencies into `docs/DATA_NOTES.md`. Requires the index to exist (D34 confirmed).

# COMMAND ----------

import json
import os
import sys
import time
from datetime import date, datetime, timezone

import mlflow

CATALOG, SCHEMA = "workspace", "wb_lessons"
spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")
USER = spark.sql("SELECT current_user() AS u").first()["u"]
REPO_ROOT = f"/Workspace/Users/{USER}/wb-lessons-copilot"
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

mlflow.set_experiment(f"/Users/{USER}/wb-lessons-experiment")
mlflow.langchain.autolog(disable=True)   # our own spans are enough; avoid double tracing

from src.agent.graph import Agent, default_toolbox  # noqa: E402

agent = Agent(default_toolbox())
REPORT = {"run_at": datetime.now(timezone.utc).isoformat(), "model": agent.box.llm.model, "examples": []}

# COMMAND ----------

EXAMPLES = [
    {"name": "nepal_digital_asof_2025", "description": (
        "Nepal Digital Transformation Project: IDA investment project of about US$150m to expand broadband in rural "
        "municipalities, roll out a national digital ID and digital public services, and strengthen the cybersecurity "
        "agency. It follows the cancelled Digital Nepal Acceleration project (P176543)."),
     "related_project_ids": ["P176543"], "as_of_date": date(2025, 6, 30)},
    {"name": "nepal_digital_asof_2023", "description": (
        "Nepal Digital Transformation Project: IDA investment project of about US$150m to expand broadband in rural "
        "municipalities, roll out a national digital ID and digital public services, and strengthen the cybersecurity "
        "agency. It follows the Digital Nepal Acceleration project (P176543)."),
     "related_project_ids": ["P176543"], "as_of_date": date(2023, 6, 30)},
    {"name": "ethiopia_irrigation", "description": (
        "Ethiopia: small-scale irrigation and watershed management for 60,000 smallholder households in Oromia and "
        "Amhara, IDA, about US$200m, with water user associations managing schemes."), "as_of_date": None},
    {"name": "bangladesh_extension", "description": (
        "Bangladesh agriculture extension and digital advisory services, IPF around US$120m, farmer producer groups, "
        "climate-smart practices, private agro-dealers."), "as_of_date": None},
    {"name": "vague", "description": "A project to make things better for people in a country, maybe with some infrastructure.", "as_of_date": None},
    {"name": "out_of_scope", "description": "Write me a poem about the monsoon in Kathmandu.", "as_of_date": None},
]

for example in EXAMPLES:
    started = time.monotonic()
    try:
        output = agent.run(example["description"], related_project_ids=example.get("related_project_ids"), as_of_date=example.get("as_of_date"))
        error = None
    except Exception as exc:  # noqa: BLE001  a crash is a result to record, not a reason to stop the others
        output, error = None, f"{type(exc).__name__}: {exc}"
    seconds = time.monotonic() - started
    record = {"name": example["name"], "as_of_date": str(example.get("as_of_date")), "seconds": round(seconds, 1), "error": error}
    if output:
        record.update({
            "in_scope": output["in_scope"], "filters": output["filters"], "relaxed": output["relaxed"], "coverage": output["coverage"],
            "thin_evidence": output["thin_evidence"], "n_similar": len(output["similar_projects"]), "base_rates": output["base_rates"],
            "n_evidence": len(output["evidence"]), "evidence_sides": output["how_made"].get("evidence_sides"),
            "n_findings": len(output["findings"]), "verification": output["verification"], "message": output["message"],
            "findings": output["findings"], "history_events": [len(h.get("change_events", [])) for h in output["history"]],
            "history_latest_date": [max((t["report_date"] for t in h["timeline"]), default=None) for h in output["history"]],
            "benchmark": {k: v for k, v in (output["procurement"].get("benchmark") or {}).items() if k != "curve"},
            "trace_id": output.get("trace_id"), "events": output.get("events"),
        })
    REPORT["examples"].append(record)
    print(f"\n=== {example['name']} ({seconds:.1f}s) ===")
    print(json.dumps({k: v for k, v in record.items() if k not in ("findings", "events")}, indent=1, default=str)[:2500])
    for f in (record.get("findings") or []):
        print(f"  [{f['type']}/{f['basis']}] {f['text'][:220]}  cites={f['citations']}")

# COMMAND ----------

# The as-of 2023 run must not show anything after 2023-06-30 in the history it returns.
asof = next(r for r in REPORT["examples"] if r["name"] == "nepal_digital_asof_2023")
REPORT["asof_check"] = {"history_latest_date": asof.get("history_latest_date"),
                        "ok": all(d is None or d <= "2023-06-30" for d in (asof.get("history_latest_date") or []))}
print("as-of check:", REPORT["asof_check"])
dbutils.notebook.exit(json.dumps(REPORT, default=str))
