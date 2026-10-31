# Databricks notebook source
# MAGIC %md
# MAGIC # 03 Knowledge chunks and the AI Search index
# MAGIC
# MAGIC Phase 03 (`prompts/03_chunking_index.md`). Builds `gold_knowledge_chunks` from the IEG lesson rows
# MAGIC (one lesson = one chunk) and the scoped completion documents (sections kept per D34, chunked by
# MAGIC `src/etl/chunking.py`), then, only when the `create_index` parameter is `true`, creates or syncs the
# MAGIC Delta Sync index `gold_knowledge_chunks_index` on the `wb-lessons` endpoint and runs smoke queries.
# MAGIC
# MAGIC The table build is cheap and prints the real chunk counts; embedding is the expensive step, so it is
# MAGIC gated behind the parameter until the D34 plan is confirmed.

# COMMAND ----------

# Plan: parameters and imports; lesson chunks; document chunks (driver loop, dedupe against lessons);
# union with outcome metadata; write with Change Data Feed; counts; optional index create/sync; smoke tests.
import json
import sys
import time
from datetime import datetime, timezone

import pandas as pd
from pyspark.sql import functions as F
from pyspark.sql import types as T

CATALOG, SCHEMA = "workspace", "wb_lessons"
ENDPOINT = "wb-lessons"
INDEX = f"{CATALOG}.{SCHEMA}.gold_knowledge_chunks_index"
TABLE = f"{CATALOG}.{SCHEMA}.gold_knowledge_chunks"
EMBEDDING_ENDPOINT = "databricks-gte-large-en"
MAX_CHUNKS = 50_000          # D34: stop before embedding if the table is bigger than planned

dbutils.widgets.text("create_index", "false")
CREATE_INDEX = dbutils.widgets.get("create_index").strip().lower() == "true"
# rebuild_table=false keeps gold_knowledge_chunks as it is. An overwrite rewrites every row, and the
# Delta Sync index would then re-embed all of them (Change Data Feed sees delete + insert), so once the
# index exists the table is only rebuilt on purpose.
dbutils.widgets.text("rebuild_table", "true")
REBUILD_TABLE = dbutils.widgets.get("rebuild_table").strip().lower() == "true"
# How long to wait for the index to finish syncing before giving up on the smoke tests. The first sync of
# 43k chunks took hours on Free Edition (about 60 rows a minute), longer than a job is allowed to run, so
# the default is to report the sync state and exit rather than block.
dbutils.widgets.text("wait_minutes", "0")
WAIT_MINUTES = int(dbutils.widgets.get("wait_minutes").strip() or "0")

spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")
REPO_ROOT = f"/Workspace/Users/{spark.sql('SELECT current_user() AS u').first()['u']}/wb-lessons-copilot"
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from src.etl import chunking as ch  # noqa: E402

REPORT = {"run_at": datetime.now(timezone.utc).isoformat(), "create_index": CREATE_INDEX}

# COMMAND ----------

# MAGIC %md ## Lesson chunks
# MAGIC One lesson = one chunk. `evaluation_fy` is the lesson's own; outcome fields and `rating_evaluation_fy`
# MAGIC come from `gold_project_profile` (D24: tools mask them when the rating postdates the as-of year).

# COMMAND ----------

# Prefixed names: silver_lessons has its own outcome columns (from the lessons file), and the profile's win.
profile = spark.table("gold_project_profile").select(
    "project_id", F.col("outcome").alias("profile_outcome"), F.col("outcome_score").alias("profile_outcome_score"),
    F.col("successful").alias("profile_successful"), F.col("evaluation_fy").alias("rating_evaluation_fy"),
    F.col("global_practice").alias("profile_gp"), F.col("region").alias("profile_region"),
    F.col("country_iso2").alias("profile_iso2"))

lessons = spark.table("silver_lessons")
lesson_chunks = (lessons.join(profile, "project_id", "left").select(
    F.concat(F.lit("lesson:"), F.col("lesson_id"), F.lit(":0")).alias("chunk_id"),
    "project_id", F.lit("lesson").alias("source_type"), F.lit("lessons").alias("section"), "text",
    F.coalesce("profile_outcome", "outcome").alias("outcome"),
    F.coalesce("profile_outcome_score", "outcome_score").alias("outcome_score"),
    F.coalesce("profile_successful", F.col("outcome_score") >= 4).alias("successful"), "rating_evaluation_fy",
    F.coalesce("profile_gp", "global_practice").alias("global_practice"),
    F.coalesce("profile_region", "region").alias("region"),
    F.coalesce("profile_iso2", "country_iso2").alias("country_iso2"),
    "evaluation_fy", F.col("text_url").alias("doc_url"), F.lit(None).cast("string").alias("doc_id"),
    F.lit(None).cast("date").alias("doc_date"),
    F.ceil(F.length("text") / 4).cast("int").alias("n_tokens")))
if REBUILD_TABLE:
    print("lesson chunks:", lesson_chunks.count())

# COMMAND ----------

# MAGIC %md ## Document chunks
# MAGIC Sections kept: `ch.ICR_KEEP` for ICRs, `ch.ICRR_KEEP` for Reviews (D34). Review "Lessons" chunks that
# MAGIC repeat the project's IEG lesson rows are dropped (character-shingle containment >= 0.6).
# MAGIC The loop runs on the driver: 1,126 documents, about 166M characters, a couple of minutes.

# COMMAND ----------

lesson_texts_by_project: dict[str, list[str]] = {}
for row in lessons.select("project_id", "text").toLocalIterator():
    lesson_texts_by_project.setdefault(row["project_id"], []).append(row["text"])

docs = spark.table("silver_documents").select("doc_id", "project_id", "doc_type", "doc_date", "doc_fy", "pdf_url", "text")
rows, dropped_total, docs_without_chunks = [], 0, []
started = time.monotonic()
for doc in (docs.toLocalIterator() if REBUILD_TABLE else []):  # skipped when the table is kept
    if doc["doc_type"] not in ("icr", "icrr") or not doc["text"]:
        continue
    chunks = ch.chunk_document(doc["doc_id"], doc["doc_type"], doc["text"])
    if doc["doc_type"] == "icrr":
        chunks, dropped = ch.drop_duplicate_lesson_chunks(chunks, lesson_texts_by_project.get(doc["project_id"], []))
        dropped_total += len(dropped)
    if not chunks:
        docs_without_chunks.append(doc["doc_id"])
    for c in chunks:
        rows.append({"chunk_id": c.chunk_id, "project_id": doc["project_id"], "source_type": doc["doc_type"],
                     "section": c.section, "text": c.text, "n_tokens": c.n_tokens, "doc_id": doc["doc_id"],
                     "doc_date": doc["doc_date"], "evaluation_fy": doc["doc_fy"], "doc_url": doc["pdf_url"]})
print(f"document chunks: {len(rows):,} in {time.monotonic() - started:.0f}s; review lesson chunks dropped as duplicates: "
      f"{dropped_total}; documents with no chunks: {len(docs_without_chunks)} {docs_without_chunks[:10]}")
REPORT["dedupe_dropped"] = dropped_total
REPORT["documents_without_chunks"] = docs_without_chunks

DOC_SCHEMA = T.StructType([
    T.StructField("chunk_id", T.StringType()), T.StructField("project_id", T.StringType()),
    T.StructField("source_type", T.StringType()), T.StructField("section", T.StringType()),
    T.StructField("text", T.StringType()), T.StructField("n_tokens", T.IntegerType()),
    T.StructField("doc_id", T.StringType()), T.StructField("doc_date", T.DateType()),
    T.StructField("evaluation_fy", T.IntegerType()), T.StructField("doc_url", T.StringType()),
])
doc_chunks = (spark.createDataFrame(rows, schema=DOC_SCHEMA).join(profile, "project_id", "left")
              .select("chunk_id", "project_id", "source_type", "section", "text",
                      F.col("profile_outcome").alias("outcome"), F.col("profile_outcome_score").alias("outcome_score"),
                      F.col("profile_successful").alias("successful"),
                      "rating_evaluation_fy", F.col("profile_gp").alias("global_practice"),
                      F.col("profile_region").alias("region"), F.col("profile_iso2").alias("country_iso2"),
                      "evaluation_fy", "doc_url", "doc_id", "doc_date", "n_tokens"))

# COMMAND ----------

# MAGIC %md ## gold_knowledge_chunks (Change Data Feed on)
# MAGIC Phase 03b appends ISR / restructuring / cancellation-note chunks to this table, so lesson and
# MAGIC document rows are replaced here while any history rows already present are kept.

# COMMAND ----------

if REBUILD_TABLE:
    new_rows = lesson_chunks.unionByName(doc_chunks)
    if spark.catalog.tableExists(TABLE):
        history_rows = spark.table(TABLE).filter(~F.col("source_type").isin("lesson", "icr", "icrr"))
        new_rows = new_rows.unionByName(history_rows.select(new_rows.columns))
    (new_rows.write.mode("overwrite").option("overwriteSchema", "true")
     .option("delta.enableChangeDataFeed", "true").saveAsTable(TABLE))
    spark.sql(f"ALTER TABLE {TABLE} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")
else:
    print("rebuild_table is false: existing gold_knowledge_chunks kept")
REPORT["rebuilt_table"] = REBUILD_TABLE

table = spark.table(TABLE)
by_source = {r["source_type"]: {"chunks": r["chunks"], "avg_tokens": round(r["avg_tokens"]), "tokens": r["tokens"]}
             for r in table.groupBy("source_type").agg(F.count(F.lit(1)).alias("chunks"), F.avg("n_tokens").alias("avg_tokens"),
                                                        F.sum("n_tokens").alias("tokens")).collect()}
by_section = {f"{r['source_type']}/{r['section']}": r["n"] for r in
              table.groupBy("source_type", "section").agg(F.count(F.lit(1)).alias("n")).orderBy("source_type", "section").collect()}
total = table.count()
duplicates = table.groupBy("chunk_id").count().filter("count > 1").count()
REPORT.update({"total_chunks": total, "by_source_type": by_source, "by_section": by_section, "duplicate_chunk_ids": duplicates})
print(json.dumps({"total_chunks": total, "by_source_type": by_source, "duplicate_chunk_ids": duplicates}, indent=2))
if duplicates:
    raise RuntimeError(f"{duplicates} duplicate chunk_id values")
if total > MAX_CHUNKS:
    dbutils.notebook.exit(json.dumps({**REPORT, "stopped": f"{total:,} chunks is over the {MAX_CHUNKS:,} limit (D34)"}, default=str))

# COMMAND ----------

# MAGIC %md ## Index: create or sync (only with create_index = true)
# MAGIC Delta Sync, TRIGGERED pipeline (Free Edition: one active pipeline), managed embeddings from
# MAGIC `databricks-gte-large-en` on `text`, primary key `chunk_id`, metadata columns synced for filtering.

# COMMAND ----------

SYNC_COLUMNS = ["chunk_id", "project_id", "source_type", "section", "text", "outcome", "outcome_score", "successful",
                "rating_evaluation_fy", "global_practice", "region", "country_iso2", "evaluation_fy", "doc_url", "doc_id",
                "doc_date", "n_tokens"]
index = None
if CREATE_INDEX:
    from databricks.ai_search.client import AISearchClient
    client = AISearchClient(disable_notice=True)
    if not client.endpoint_exists(ENDPOINT):
        client.create_endpoint_and_wait(ENDPOINT, endpoint_type="STANDARD")
    started = time.monotonic()

    def index_status(idx):
        status = idx.describe().get("status") or {}
        return status.get("ready", False), status.get("indexed_row_count"), status.get("detailed_state") or status.get("message")

    if client.index_exists(index_name=INDEX):
        index = client.get_index(endpoint_name=ENDPOINT, index_name=INDEX)
        ready, _, _ = index_status(index)
        # A sync request while the initial sync is still running is refused, so only ask for one when the
        # table was rebuilt on a ready index (new rows to pick up).
        if ready and REBUILD_TABLE:
            index.sync()
            print("index exists and is ready: sync triggered for the rebuilt table")
        else:
            print("index exists:", "ready, table not rebuilt, nothing to sync" if ready else "initial sync still running")
    else:
        index = client.create_delta_sync_index(
            endpoint_name=ENDPOINT, index_name=INDEX, primary_key="chunk_id", source_table_name=TABLE,
            pipeline_type="TRIGGERED", embedding_source_column="text", embedding_model_endpoint_name=EMBEDDING_ENDPOINT,
            columns_to_sync=SYNC_COLUMNS)
        print("index created")

    # Poll instead of wait_until_ready(): that call blocked past the job timeout on the first build.
    ready, indexed_rows, state = index_status(index)
    while not ready and time.monotonic() - started < WAIT_MINUTES * 60:
        time.sleep(60)
        ready, indexed_rows, state = index_status(index)
        print(f"  {round(time.monotonic() - started)}s: {indexed_rows} rows indexed, {state}")
    REPORT["index"] = {"ready": ready, "seconds_waited": round(time.monotonic() - started), "indexed_row_count": indexed_rows,
                       "table_rows": total, "status": state}
    print(json.dumps(REPORT["index"], indent=2, default=str))
    if not ready:
        index = None   # no smoke tests against a half-built index
else:
    print("create_index is false: table built, index not touched")

# COMMAND ----------

# MAGIC %md ## Smoke tests (hybrid search, with and without filters)

# COMMAND ----------

QUERIES = [
    "community management of rural water schemes operation and maintenance",
    "procurement delays project implementation unit capacity",
    "irrigation water user associations cost recovery",
    "digital identification system privacy legal framework",
    "counterpart funding shortfalls delayed civil works",
    "monitoring and evaluation indicators poorly defined at appraisal",
    "political instability change of government slowed implementation",
    "farmer cooperatives market access value chain",
]
SHOW = ["chunk_id", "project_id", "source_type", "section", "successful", "evaluation_fy", "text"]


def search(query, filters=None, k=5):
    started = time.monotonic()
    result = index.similarity_search(columns=SHOW, query_text=query, num_results=k, query_type="HYBRID", filters=filters)
    seconds = time.monotonic() - started
    columns = [c["name"] for c in result["manifest"]["columns"]]
    hits = [dict(zip(columns, row)) for row in result["result"]["data_array"]]
    return hits, seconds


smoke = []
if index is not None and REPORT.get("index", {}).get("indexed_row_count"):
    for query in QUERIES:
        for label, filters in [("no filter", None), ("successful only", {"successful": True}),
                               ("before FY2020", {"evaluation_fy <": 2020})]:
            hits, seconds = search(query, filters)
            smoke.append({"query": query, "filters": label, "seconds": round(seconds, 2),
                          "hits": [{k: (v[:160] if k == "text" and v else v) for k, v in h.items() if k != "score"} for h in hits]})
            print(f"\n[{seconds:.2f}s] {query!r} ({label})")
            for h in hits:
                print(f"   {h['project_id']} {h['source_type']:<6} {h['section']:<18} succ={h['successful']} fy={h['evaluation_fy']}  {h['text'][:110]!r}")
    REPORT["smoke_tests"] = smoke
else:
    print("no ready index to query")

# COMMAND ----------

dbutils.notebook.exit(json.dumps(REPORT, default=str))
