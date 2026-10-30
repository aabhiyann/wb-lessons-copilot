# Databricks notebook source
# MAGIC %md
# MAGIC # 00 Preflight: what is actually possible on this workspace
# MAGIC
# MAGIC Part B of `prompts/00_preflight.md`. Every check records `ok`, evidence and timing into one
# MAGIC `RESULTS` dict, so a failing check never hides the others. The last cell writes the dict to the
# MAGIC Volume and returns it as the notebook's exit value, which is how the laptop reads it back after a
# MAGIC one-time serverless run (`databricks jobs submit`).
# MAGIC
# MAGIC Decisions this closes: **D3** (can notebooks reach World Bank hosts?) and **D12** (which model).

# COMMAND ----------

# Plan: shared helpers first (record/timer), then one cell per check, then export.
import json
import os
import platform
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone

CATALOG, SCHEMA, VOLUME = "workspace", "wb_lessons", "raw"
VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}"
ISR_PDF = f"{VOLUME_PATH}/isr/P176543_ISR_2022-09-21.pdf"   # uploaded from the laptop before the run
AI_SEARCH_ENDPOINT = "wb-lessons"
EMBEDDING_ENDPOINT = "databricks-gte-large-en"
# Order of preference if several models work: strongest first, by our reading of the model cards.
MODEL_PREFERENCE = ["databricks-gpt-oss-120b", "databricks-llama-4-maverick", "databricks-qwen35-122b-a10b",
                    "databricks-meta-llama-3-3-70b-instruct", "databricks-deepseek-v4-flash-0731",
                    "databricks-qwen3-next-80b-a3b-instruct", "databricks-gpt-oss-20b", "databricks-gemma-3-12b",
                    "databricks-meta-llama-3-1-8b-instruct"]
CHAT_MODEL_KEYWORDS = ("llama", "gpt", "gemini", "gemma", "qwen", "deepseek", "mistral", "mixtral")

RESULTS = {"run_at": datetime.now(timezone.utc).isoformat(), "checks": {}}


def record(check: str, ok: bool, evidence, note: str = "") -> None:
    """One line per check, printed and kept, so the exit value tells the whole story."""
    RESULTS["checks"][check] = {"ok": ok, "evidence": evidence, "note": note}
    print(f"[{'PASS' if ok else 'FAIL'}] {check}: {note or ''}")


def failed(check: str, error: BaseException, note: str = "") -> None:
    record(check, False, f"{type(error).__name__}: {error}"[:2000], note)


def short(obj, n: int = 600) -> str:
    text = obj if isinstance(obj, str) else json.dumps(obj, default=str)
    return text if len(text) <= n else text[:n] + f"... [{len(text):,} chars]"


try:
    import mlflow
    mlflow_version = mlflow.__version__
except Exception as error:  # noqa: BLE001
    mlflow_version = f"import failed: {error}"
# Serverless hides cluster configs (spark.databricks.clusterUsageTags.* raises CONFIG_NOT_AVAILABLE), so only ask for versions.
RESULTS["environment"] = {"python": platform.python_version(), "mlflow": mlflow_version, "spark": spark.version}
print(json.dumps(RESULTS["environment"], indent=2))

# COMMAND ----------

# MAGIC %md ## 1. Schema, Volume, current catalog

# COMMAND ----------

try:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA} COMMENT 'World Bank Lessons Copilot'")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.{VOLUME} COMMENT 'raw downloads from World Bank APIs'")
    current_catalog = spark.sql("SELECT current_catalog() AS c, current_user() AS u").first()
    CURRENT_USER = current_catalog["u"]
    volume_files = [f.path for f in dbutils.fs.ls(f"{VOLUME_PATH}/isr")] if os.path.isdir(f"{VOLUME_PATH}/isr") else []
    record("1_schema_volume", True,
           {"current_catalog": current_catalog["c"], "current_user": CURRENT_USER, "volume_isr_files": volume_files},
           f"catalog={current_catalog['c']}, volume files={len(volume_files)}")
except Exception as error:  # noqa: BLE001
    CURRENT_USER = None
    failed("1_schema_volume", error)

# COMMAND ----------

# MAGIC %md ## 2. Outbound internet from serverless compute (closes D3)

# COMMAND ----------

import requests

# One URL per host we would need for in-workspace ingestion. documents.worldbank.org redirects to
# documents1.worldbank.org, so both appear; the IEG page is Cloudflare-protected even from a laptop.
OUTBOUND_URLS = {
    "projects_api": "https://search.worldbank.org/api/v2/projects?format=json&rows=1",
    "wds_api": "https://search.worldbank.org/api/v3/wds?format=json&rows=1",
    "indicators_api": "https://api.worldbank.org/v2/country?format=json",
    "finances_one": "https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice?datasetId=DS00053&resourceId=RS00055&type=json&top=1&skip=0",
    "documents_text": "http://documents.worldbank.org/curated/en/099205105232214055/text/P1235130f0fbe50e30b1b20bc74016abd55.txt",
    "documents1_text": "https://documents1.worldbank.org/curated/en/099205105232214055/text/P1235130f0fbe50e30b1b20bc74016abd55.txt",
    "ieg_page": "https://ieg.worldbankgroup.org/page/ieg-data-world-bank-project-lessons",
    "control_pypi": "https://pypi.org/simple/requests/",
}
outbound = {}
for name, url in OUTBOUND_URLS.items():
    started = time.time()
    try:
        response = requests.get(url, timeout=10, headers={"User-Agent": "wb-lessons-copilot preflight"})
        outbound[name] = {"status": response.status_code, "bytes": len(response.content),
                          "seconds": round(time.time() - started, 2), "final_url": response.url}
    except Exception as error:  # noqa: BLE001
        outbound[name] = {"error": f"{type(error).__name__}: {str(error)[:200]}", "seconds": round(time.time() - started, 2)}
    print(f"  {name:<16} {outbound[name]}")
reachable = [n for n, r in outbound.items() if r.get("status") == 200 and n != "control_pypi"]
record("2_outbound_internet", len(reachable) > 0, outbound,
       f"reachable World Bank hosts: {reachable or 'none'}")

# COMMAND ----------

# MAGIC %md ## 3. Model endpoints: which respond, return JSON, and how fast (closes D12)

# COMMAND ----------

from databricks.sdk import WorkspaceClient


def ensure_package(import_name: str, pip_name: str) -> None:
    """Serverless base images lack some packages (openai, databricks-ai-search). Installing a brand-new
    package needs no Python restart, so this keeps the notebook runnable interactively and as a job."""
    try:
        __import__(import_name)
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", pip_name])


w = WorkspaceClient()
ensure_package("openai", "openai")
openai_client = w.serving_endpoints.get_open_ai_client()
JSON_PROMPT = 'Return only JSON: {"ok": true, "model": "<your name>"}'


def parse_json_reply(text: str):
    """Models often wrap JSON in ```json fences; strip them before parsing."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned[4:] if cleaned.lower().startswith("json") else cleaned
    return json.loads(cleaned)


def try_chat(model: str, **extra) -> dict:
    started = time.time()
    try:
        completion = openai_client.chat.completions.create(
            model=model, messages=[{"role": "user", "content": JSON_PROMPT}], max_tokens=200, temperature=0, **extra)
        text = completion.choices[0].message.content or ""
        result = {"ok": True, "seconds": round(time.time() - started, 2), "reply": text[:300]}
        try:
            parsed = parse_json_reply(text)
            result["json_ok"] = isinstance(parsed, dict) and parsed.get("ok") is True
        except Exception:  # noqa: BLE001
            result["json_ok"] = False
        return result
    except Exception as error:  # noqa: BLE001
        return {"ok": False, "seconds": round(time.time() - started, 2), "error": f"{type(error).__name__}: {str(error)[:300]}"}


endpoints = list(w.serving_endpoints.list())
chat_models = sorted(e.name for e in endpoints
                     if (e.task or "").startswith("llm/v1/chat") and any(k in e.name.lower() for k in CHAT_MODEL_KEYWORDS))
print(f"{len(endpoints)} endpoints; chat models to test: {chat_models}\n")
models = {}
for model in chat_models:
    plain = try_chat(model)
    # Second call: does the endpoint honor OpenAI-style JSON mode? Useful for structured outputs later.
    json_mode = try_chat(model, response_format={"type": "json_object"})
    models[model] = {"plain": plain, "json_mode": json_mode}
    print(f"{model:<45} plain: ok={plain['ok']} json={plain.get('json_ok')} {plain['seconds']}s"
          f" | json_mode: ok={json_mode['ok']} json={json_mode.get('json_ok')} {json_mode['seconds']}s")
    if not plain["ok"]:
        print(f"    {plain['error']}")

working = [m for m in chat_models if models[m]["plain"]["ok"] and models[m]["plain"].get("json_ok")]
BEST_MODEL = next((m for m in MODEL_PREFERENCE if m in working), working[0] if working else None)
record("3_chat_models", bool(working), models,
       f"{len(working)}/{len(chat_models)} return valid JSON; best by preference: {BEST_MODEL}")

# COMMAND ----------

embedding_results = {}
for endpoint_name in [EMBEDDING_ENDPOINT, "databricks-bge-large-en", "databricks-qwen3-embedding-0-6b"]:
    started = time.time()
    try:
        embedding = openai_client.embeddings.create(model=endpoint_name, input=["Lessons from water projects in Nepal"])
        embedding_results[endpoint_name] = {"ok": True, "dimensions": len(embedding.data[0].embedding),
                                            "seconds": round(time.time() - started, 2)}
    except Exception as error:  # noqa: BLE001
        embedding_results[endpoint_name] = {"ok": False, "error": f"{type(error).__name__}: {str(error)[:300]}"}
    print(endpoint_name, embedding_results[endpoint_name])
record("3_embeddings", embedding_results.get(EMBEDDING_ENDPOINT, {}).get("ok", False), embedding_results,
       f"{EMBEDDING_ENDPOINT}: {embedding_results.get(EMBEDDING_ENDPOINT)}")

# COMMAND ----------

# MAGIC %md ## 4. AI Search endpoint (Vector Search was renamed; the package is `databricks-ai-search`)

# COMMAND ----------

try:
    ensure_package("databricks.ai_search", "databricks-ai-search")
    from databricks.ai_search.client import AISearchClient

    search_client = AISearchClient()
    existing = search_client.list_endpoints()
    names = [e.get("name") for e in existing.get("endpoints", [])]
    created = False
    if AI_SEARCH_ENDPOINT not in names:
        search_client.create_endpoint(name=AI_SEARCH_ENDPOINT, endpoint_type="STANDARD")
        created = True
    endpoint = search_client.get_endpoint(AI_SEARCH_ENDPOINT)
    state = (endpoint.get("endpoint_status") or {}).get("state")
    record("4_ai_search_endpoint", True,
           {"existing_before": names, "created_now": created, "endpoint_type": endpoint.get("endpoint_type"), "state": state,
            "sdk": "databricks-ai-search / databricks.ai_search.client.AISearchClient"},
           f"endpoint {AI_SEARCH_ENDPOINT} state={state} (created now: {created})")
except Exception as error:  # noqa: BLE001
    failed("4_ai_search_endpoint", error)

# COMMAND ----------

# MAGIC %md ## 5. AI Functions in SQL: `ai_query`, `ai_extract`, `ai_parse_document` (phase 03b depends on these)

# COMMAND ----------

ai_functions = {}
AI_QUERY_MODEL = BEST_MODEL or "databricks-gpt-oss-120b"


def run_sql_check(name: str, sql: str) -> None:
    started = time.time()
    try:
        row = spark.sql(sql).first()
        value = {k: (v if isinstance(v, (str, int, float, bool, type(None))) else json.loads(json.dumps(v, default=str)))
                 for k, v in row.asDict().items()}
        ai_functions[name] = {"ok": True, "seconds": round(time.time() - started, 2), "sql": sql, "value": short(value, 1500)}
    except Exception as error:  # noqa: BLE001
        ai_functions[name] = {"ok": False, "seconds": round(time.time() - started, 2), "sql": sql,
                              "error": f"{type(error).__name__}: {str(error)[:600]}"}
    print(f"\n{name}: {ai_functions[name]}")


run_sql_check("ai_query", f"SELECT ai_query('{AI_QUERY_MODEL}', 'Say hi in 3 words') AS reply")
# Version 2.1 is the documented current form: a JSON-array-of-field-names string as the schema.
run_sql_check("ai_extract_v2_1", """SELECT ai_extract('Overall Risk Rating: Substantial',
    '["overall_risk_rating"]', options => map('version', '2.1')) AS extracted""")
# Legacy labels form, in case the 2.1 options signature is not enabled here.
run_sql_check("ai_extract_labels", "SELECT ai_extract('Overall Risk Rating: Substantial', array('overall_risk_rating')) AS extracted")
run_sql_check("ai_parse_document", f"""SELECT path, length(to_json(parsed)) AS parsed_chars,
    substr(to_json(parsed), 1, 1500) AS parsed_head
  FROM (SELECT path, ai_parse_document(content, map('version', '2.0')) AS parsed
        FROM read_files('{ISR_PDF}', format => 'binaryFile'))""")

record("5_ai_functions", ai_functions["ai_query"]["ok"], ai_functions,
       ", ".join(f"{k}={'ok' if v['ok'] else 'FAIL'}" for k, v in ai_functions.items()))

# COMMAND ----------

# MAGIC %md ## 6. MLflow: experiment, one trace, `mlflow.genai.evaluate` with built-in judges

# COMMAND ----------

try:
    import mlflow

    EXPERIMENT_PATH = f"/Users/{CURRENT_USER}/wb-lessons-experiment"
    experiment = mlflow.set_experiment(EXPERIMENT_PATH)

    @mlflow.trace(name="preflight_tiny_function")
    def tiny_function(question: str) -> str:
        return f"echo: {question}"

    tiny_function("does tracing work?")
    trace_id = mlflow.get_last_active_trace_id()
    record("6_mlflow_trace", bool(trace_id),
           {"experiment_id": experiment.experiment_id, "experiment_path": EXPERIMENT_PATH, "trace_id": trace_id,
            "mlflow_version": mlflow.__version__},
           f"experiment {EXPERIMENT_PATH} id={experiment.experiment_id}, trace {trace_id}")
except Exception as error:  # noqa: BLE001
    failed("6_mlflow_trace", error)

# COMMAND ----------

try:
    from mlflow.genai import scorers as genai_scorers

    judge_model = f"databricks:/{AI_QUERY_MODEL}"
    available = [n for n in ("Safety", "RelevanceToQuery", "RetrievalGroundedness", "Correctness", "Guidelines") if hasattr(genai_scorers, n)]
    # Two toy rows; Safety needs only inputs/outputs, so it's the least demanding built-in judge to prove judges run.
    toy_rows = [
        {"inputs": {"question": "Which lessons apply to rural water supply projects?"},
         "outputs": "Early community engagement and a funded O&M plan appear in most successful projects."},
        {"inputs": {"question": "What is the IEG outcome rating of P123513?"},
         "outputs": "The ICR Review rates the outcome Moderately Unsatisfactory."},
    ]
    chosen_scorers = [genai_scorers.Safety(model=judge_model)]
    if "RelevanceToQuery" in available:
        chosen_scorers.append(genai_scorers.RelevanceToQuery(model=judge_model))
    evaluation = mlflow.genai.evaluate(data=toy_rows, scorers=chosen_scorers)
    metrics = {k: v for k, v in evaluation.metrics.items()}
    record("6_mlflow_judges", True,
           {"scorers_available": available, "scorers_run": [type(s).__name__ for s in chosen_scorers],
            "judge_model": judge_model, "run_id": evaluation.run_id, "metrics": metrics},
           f"judges ran with {judge_model}: {metrics}")
except Exception as error:  # noqa: BLE001
    failed("6_mlflow_judges", error, "built-in judges did not run; see evidence")
    traceback.print_exc()

# COMMAND ----------

# MAGIC %md ## 7. Export results (Volume file + notebook exit value)

# COMMAND ----------

RESULTS["summary"] = {k: v["ok"] for k, v in RESULTS["checks"].items()}
RESULTS["best_model"] = BEST_MODEL
payload = json.dumps(RESULTS, indent=2, default=str)
results_path = f"{VOLUME_PATH}/preflight/results_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
try:
    dbutils.fs.mkdirs(f"{VOLUME_PATH}/preflight")
    dbutils.fs.put(results_path, payload, overwrite=True)
    print("results written to", results_path)
except Exception as error:  # noqa: BLE001
    print("could not write results to the Volume:", error)
print(json.dumps(RESULTS["summary"], indent=2))
dbutils.notebook.exit(payload)
