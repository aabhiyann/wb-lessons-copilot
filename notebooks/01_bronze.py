# Databricks notebook source
# MAGIC %md
# MAGIC # 01 Bronze: raw files from the Volume into Delta tables, as-is
# MAGIC
# MAGIC Phase 02 step 1 (`prompts/02_lakehouse.md`). Each raw file in `/Volumes/workspace/wb_lessons/raw/`
# MAGIC becomes one `bronze_*` table with every column kept as loaded (strings stay strings) plus
# MAGIC `_source_file` and `_ingested_at`. Cleaning happens in `02_silver_gold`; bronze exists so a
# MAGIC cleaning bug can be fixed by re-running silver, not by re-downloading.
# MAGIC
# MAGIC Row counts are compared with `data/raw/MANIFEST.json` and returned as the notebook's exit value.

# COMMAND ----------

# Plan: one small loader per file type (JSONL, CSV), one table per source, then a count report.
import json
from datetime import datetime, timezone

from pyspark.sql import functions as F

CATALOG, SCHEMA, VOLUME = "workspace", "wb_lessons", "raw"
RAW = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}"
INGESTED_AT = datetime.now(timezone.utc)

spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
spark.sql(f"USE SCHEMA {SCHEMA}")

manifest = json.load(open(f"{RAW}/MANIFEST.json"))
print("MANIFEST written at", manifest["written_at"])
for source, facts in manifest["sources"].items():
    print(f"  {source:<10} rows={facts.get('rows', '-'):>7}  failures={facts.get('failures', '-')}")


def with_lineage(df, source_file: str):
    return df.withColumn("_source_file", F.lit(source_file)).withColumn("_ingested_at", F.lit(INGESTED_AT))


def load_jsonl(relative_path: str):
    # Every value stays a string where the API sent a string ("280,000,000", "2010"); nested
    # arrays/structs (sector, theme_list, countrycode) are kept as Spark structs for silver to unpack.
    return with_lineage(spark.read.json(f"{RAW}/{relative_path}"), relative_path)


def load_csv(relative_path: str):
    # multiLine for safety: lesson text is quoted and can hold commas and quotes (no line breaks seen).
    df = spark.read.csv(f"{RAW}/{relative_path}", header=True, multiLine=True, escape='"', inferSchema=False)
    return with_lineage(df, relative_path)


def save(df, table: str) -> int:
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table)
    count = spark.table(table).count()
    print(f"{table}: {count:,} rows")
    return count


COUNTS = {}

# COMMAND ----------

# MAGIC %md ## Projects, ratings, lessons, contracts

# COMMAND ----------

COUNTS["bronze_projects"] = save(load_jsonl("projects/projects.jsonl"), "bronze_projects")
COUNTS["bronze_ratings"] = save(load_jsonl("ratings/ieg_ratings.jsonl"), "bronze_ratings")
COUNTS["bronze_lessons"] = save(load_csv("lessons/ieg_lessons.csv"), "bronze_lessons")
COUNTS["bronze_contracts"] = save(load_jsonl("contracts/contract_awards.jsonl"), "bronze_contracts")

# COMMAND ----------

# MAGIC %md ## Completion documents and history documents (metadata + full text)
# MAGIC
# MAGIC Metadata rows come from the JSONL files; the text comes from one `.txt` per document, joined on
# MAGIC the file name (`<project_id>__<doc_id>.txt`). Reading with `wholetext` keeps each file as one row.

# COMMAND ----------

def load_text_files(relative_dir: str):
    # binaryFile gives one row per file with its path; the text reader's `wholetext` option was ignored
    # on serverless (first run produced one row per line), and input_file_name() is not allowed on UC.
    files = spark.read.format("binaryFile").load(f"{RAW}/{relative_dir}/*.txt")
    return files.select(F.regexp_extract("path", r"([^/]+)\.txt$", 1).alias("_file_stem"),
                        F.decode(F.col("content"), "UTF-8").alias("text"))


def with_text(meta, id_column: str, relative_dir: str):
    texts = load_text_files(relative_dir)
    meta = meta.withColumn("_file_stem", F.concat_ws("__", F.col("project_id"), F.col(id_column)))
    joined = meta.join(texts, "_file_stem", "left").drop("_file_stem")
    missing = joined.filter(F.col("text").isNull()).count()
    if missing:
        print(f"WARNING {relative_dir}: {missing} metadata rows have no text file")
    return joined


COUNTS["bronze_documents"] = save(with_text(load_jsonl("documents/documents.jsonl"), "id", "documents/text"), "bronze_documents")
COUNTS["bronze_history_documents"] = save(with_text(load_jsonl("history/history_documents.jsonl"), "doc_id", "history/text"),
                                          "bronze_history_documents")

# COMMAND ----------

# MAGIC %md ## Count check against the manifest

# COMMAND ----------

EXPECTED = {"bronze_projects": "projects", "bronze_ratings": "ratings", "bronze_lessons": "lessons",
            "bronze_contracts": "contracts", "bronze_documents": "documents", "bronze_history_documents": "history"}
report = {}
all_ok = True
for table, source in EXPECTED.items():
    expected = manifest["sources"].get(source, {}).get("rows")
    actual = COUNTS[table]
    ok = expected == actual
    all_ok &= ok
    report[table] = {"manifest_rows": expected, "table_rows": actual, "ok": ok}
    print(f"[{'OK ' if ok else 'DIFF'}] {table:<26} manifest={expected} table={actual}")

payload = {"run_at": INGESTED_AT.isoformat(), "all_counts_match": all_ok, "tables": report}
dbutils.notebook.exit(json.dumps(payload))
