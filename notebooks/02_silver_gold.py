# Databricks notebook source
# MAGIC %md
# MAGIC # 02 Silver and gold: typed, joined tables with a data-quality report
# MAGIC
# MAGIC Phase 02 step 2 (`prompts/02_lakehouse.md`). Cleaning rules live in `src/etl/clean.py` (pure
# MAGIC functions, unit-tested on the laptop); this notebook applies them to the bronze tables and builds
# MAGIC the gold tables the SQL tools will use. Table and column names follow `docs/ARCHITECTURE.md` "Naming".
# MAGIC
# MAGIC The small tables (projects, ratings, lessons, contracts: at most 300k rows) are cleaned in pandas so
# MAGIC the laptop-tested functions run unchanged; documents (hundreds of MB of text) stay in Spark.

# COMMAND ----------

# Plan: imports and helpers; silver_projects; silver_ratings; silver_lessons; silver_documents;
# silver_contracts; gold_procurement_profile; gold_time_to_first_contract; gold_project_profile;
# gold_filter_values; data-quality report; exit payload with the DQ numbers and 5 sample rows.
import json
import os
import re
import sys
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
from pyspark.sql import functions as F
from pyspark.sql import types as T

CATALOG, SCHEMA = "workspace", "wb_lessons"
spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")

# The synced repo root, so `src.etl` imports exactly the code the laptop tests cover.
REPO_ROOT = f"/Workspace/Users/{spark.sql('SELECT current_user() AS u').first()['u']}/wb-lessons-copilot"
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
from src.etl import clean  # noqa: E402
from src.etl.parsers import parse_date  # noqa: E402

TODAY = date.today()
RUN_AT = datetime.now(timezone.utc)
REPORT = {"run_at": RUN_AT.isoformat(), "counts": {}, "dq": {}, "hard_errors": []}


def plain(value):
    """Spark Row -> dict and numpy array -> list, recursively, so the pure functions see the same
    shapes as the JSON files (toPandas() returns array columns as numpy arrays, whose truth value is
    ambiguous in an `if not items` test)."""
    if hasattr(value, "asDict"):
        return {k: plain(v) for k, v in value.asDict().items()}
    if isinstance(value, np.ndarray):
        return [plain(v) for v in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value


def bronze_pandas(table: str) -> pd.DataFrame:
    frame = spark.table(table).drop("_source_file", "_ingested_at").toPandas()
    for column in frame.columns:
        if frame[column].map(lambda v: hasattr(v, "asDict") or isinstance(v, (list, np.ndarray))).any():
            frame[column] = frame[column].map(plain)
    return frame


def save(df, table: str) -> int:
    df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table)
    count = spark.table(table).count()
    REPORT["counts"][table] = count
    print(f"{table}: {count:,} rows")
    return count


_CASTS = {T.IntegerType(): int, T.LongType(): int, T.DoubleType(): float, T.BooleanType(): bool}


def save_pandas(frame: pd.DataFrame, table: str, schema: T.StructType) -> int:
    """pandas -> Spark with an explicit schema. A column with None in it becomes float64 in pandas
    (4 -> 4.0), which Spark's IntegerType rejects, so each value is cast to the schema's Python type."""
    records = frame.astype(object).where(pd.notna(frame), None).to_dict("records")
    casts = {field.name: _CASTS[field.dataType] for field in schema.fields if field.dataType in _CASTS}
    for record in records:
        for name, cast in casts.items():
            if record.get(name) is not None:
                record[name] = cast(record[name])
    return save(spark.createDataFrame(records, schema=schema), table)


def none_if_nan(value):
    return None if value is None or (isinstance(value, float) and pd.isna(value)) else value

# COMMAND ----------

# MAGIC %md ## silver_projects
# MAGIC Amounts in **USD millions**; both date formats parsed; `country_iso2` is the first code and
# MAGIC `is_multi_country` flags projects with several; Global Practice comes from DS00053 by project ID (D26).

# COMMAND ----------

projects = bronze_pandas("bronze_projects")
print(f"bronze_projects: {len(projects):,} rows")


def names(items, key="Name"):
    """[{'Name': 'Water'}, ...] -> ['Water', ...], distinct, order kept; None when empty."""
    if not items:
        return None
    seen = []
    for item in items:
        name = item.get(key) if isinstance(item, dict) else item
        if name and name not in seen:
            seen.append(name)
    return seen or None


def project_row(p: dict) -> dict:
    iso2, multi = clean.first_and_flag(p.get("countrycode"))
    approval = parse_date(p.get("boardapprovaldate"))
    closing = parse_date(p.get("closingdate"))
    country_names = p.get("countryname") if isinstance(p.get("countryname"), list) else [p.get("countryname")]
    return {
        "project_id": p["id"], "project_name": p.get("project_name"), "status": p.get("status"),
        "region": p.get("regionname"), "country_name": p.get("countryshortname") or (country_names[0] if country_names else None),
        "country_iso2": iso2, "is_multi_country": multi, "instrument": p.get("lendinginstr"),
        "product_line": p.get("prodline"), "approval_fy": clean.to_int(p.get("approvalfy")) or clean.fiscal_year(approval),
        "board_approval_date": approval, "closing_date": closing, "closing_fy": clean.fiscal_year(closing),
        "total_commitment_usd_m": clean.usd_millions(p.get("totalcommamt")),
        "ibrd_commitment_usd_m": clean.usd_millions(p.get("ibrdcommamt")),
        "ida_commitment_usd_m": clean.usd_millions(p.get("idacommamt")),
        "pdo": clean.cdata_text(p.get("pdo")), "project_abstract": clean.cdata_text(p.get("project_abstract")),
        "sector_names": names(p.get("sector")), "major_sector_names": names(p.get("mjsector_namecode"), "name"),
        # D41: the major sector with the largest summed share (v3 `major_sectors`); the names list above is unordered
        "dominant_major_sector": clean.dominant_major_sector(p.get("major_sectors"))[0],
        "dominant_sector_percent": clean.dominant_major_sector(p.get("major_sectors"))[1],
        "theme_names": names(p.get("mjtheme_namecode"), "name"),
        "team_lead": None if p.get("teamleadname") in (None, "NIL") else p.get("teamleadname"),
        "env_category": p.get("envassesmentcategorycode"), "url": p.get("url"),
    }


silver_projects_pd = pd.DataFrame([project_row({k: none_if_nan(v) for k, v in row.items()}) for row in projects.to_dict("records")])

PROJECTS_SCHEMA = T.StructType([
    T.StructField("project_id", T.StringType()), T.StructField("project_name", T.StringType()),
    T.StructField("status", T.StringType()), T.StructField("region", T.StringType()),
    T.StructField("country_name", T.StringType()), T.StructField("country_iso2", T.StringType()),
    T.StructField("is_multi_country", T.BooleanType()), T.StructField("instrument", T.StringType()),
    T.StructField("product_line", T.StringType()), T.StructField("approval_fy", T.IntegerType()),
    T.StructField("board_approval_date", T.DateType()), T.StructField("closing_date", T.DateType()),
    T.StructField("closing_fy", T.IntegerType()), T.StructField("total_commitment_usd_m", T.DoubleType()),
    T.StructField("ibrd_commitment_usd_m", T.DoubleType()), T.StructField("ida_commitment_usd_m", T.DoubleType()),
    T.StructField("pdo", T.StringType()), T.StructField("project_abstract", T.StringType()),
    T.StructField("sector_names", T.ArrayType(T.StringType())), T.StructField("major_sector_names", T.ArrayType(T.StringType())),
    T.StructField("dominant_major_sector", T.StringType()), T.StructField("dominant_sector_percent", T.DoubleType()),
    T.StructField("theme_names", T.ArrayType(T.StringType())), T.StructField("team_lead", T.StringType()),
    T.StructField("env_category", T.StringType()), T.StructField("url", T.StringType()),
])
save_pandas(silver_projects_pd, "silver_projects_stage", PROJECTS_SCHEMA)

# COMMAND ----------

# MAGIC %md ## silver_ratings
# MAGIC One row per project (12,641 rows over 12,640 IDs in DS00053: the later evaluation wins).
# MAGIC `outcome_score` 6..1 and `successful` = score >= 4 (Moderately Satisfactory or better, D31).
# MAGIC Unmapped outcomes ("Not Rated") keep their text with NULL score, so nothing is silently dropped.

# COMMAND ----------

ratings = bronze_pandas("bronze_ratings")
ratings["evaluation_fy_int"] = ratings["evaluation_fy"].map(clean.to_int)
ratings = (ratings.sort_values(["project_id", "evaluation_fy_int"], ascending=[True, False])
           .drop_duplicates("project_id", keep="first"))
print(f"bronze_ratings rows -> one per project: {len(ratings):,}")

silver_ratings_pd = pd.DataFrame({
    "project_id": ratings["project_id"], "project_name": ratings["project_name"],
    "outcome": ratings["outcome"], "outcome_score": ratings["outcome"].map(clean.outcome_score),
    "successful": ratings["outcome"].map(clean.is_successful),
    "bank_performance": ratings["bank_performance"], "quality_at_entry": ratings["quality_at_entry"],
    "quality_of_supervision": ratings["quality_of_supervision"], "me_quality": ratings["me_quality"],
    "evaluation_type": ratings["evaluation_type"], "evaluation_fy": ratings["evaluation_fy_int"],
    "approval_fy": ratings["approval_fy"].map(clean.to_int), "final_closing_fy": ratings["final_closing_fy"].map(clean.to_int),
    "global_practice": ratings["global_practice"].map(clean.normalize_label), "practice_group": ratings["practice_group"],
    "instrument": ratings["lending_instrument_type"], "agreement_type": ratings["agreement_type"],
    "region": ratings["wb_region"], "country_name": ratings["country"],
    "country_lending_group": ratings["country_lending_group"], "fcs_status": ratings["country_fcs_status"],
    "as_of_date": ratings["as_of_date"].map(parse_date),
})
RATINGS_SCHEMA = T.StructType([
    T.StructField("project_id", T.StringType()), T.StructField("project_name", T.StringType()),
    T.StructField("outcome", T.StringType()), T.StructField("outcome_score", T.IntegerType()),
    T.StructField("successful", T.BooleanType()), T.StructField("bank_performance", T.StringType()),
    T.StructField("quality_at_entry", T.StringType()), T.StructField("quality_of_supervision", T.StringType()),
    T.StructField("me_quality", T.StringType()), T.StructField("evaluation_type", T.StringType()),
    T.StructField("evaluation_fy", T.IntegerType()), T.StructField("approval_fy", T.IntegerType()),
    T.StructField("final_closing_fy", T.IntegerType()), T.StructField("global_practice", T.StringType()),
    T.StructField("practice_group", T.StringType()), T.StructField("instrument", T.StringType()),
    T.StructField("agreement_type", T.StringType()), T.StructField("region", T.StringType()),
    T.StructField("country_name", T.StringType()), T.StructField("country_lending_group", T.StringType()),
    T.StructField("fcs_status", T.StringType()), T.StructField("as_of_date", T.DateType()),
])
save_pandas(silver_ratings_pd, "silver_ratings", RATINGS_SCHEMA)

# Projects API has no Global Practice; take it from the ratings (D26) and finish silver_projects.
save(spark.table("silver_projects_stage")
     .join(spark.table("silver_ratings").select("project_id", "global_practice"), "project_id", "left")
     .select("project_id", "project_name", "status", "global_practice", "region", "country_name", "country_iso2",
             "is_multi_country", "instrument", "product_line", "approval_fy", "board_approval_date", "closing_date",
             "closing_fy", "total_commitment_usd_m", "ibrd_commitment_usd_m", "ida_commitment_usd_m", "pdo",
             "project_abstract", "sector_names", "major_sector_names", "dominant_major_sector", "dominant_sector_percent",
             "theme_names", "team_lead", "env_category", "url"),
     "silver_projects")
spark.sql("DROP TABLE IF EXISTS silver_projects_stage")

# COMMAND ----------

# MAGIC %md ## silver_lessons
# MAGIC The lessons file has one row per evaluation with all lessons in one cell. `clean.split_lessons`
# MAGIC splits on enumerators ((1), (i), 1., Lesson 1, bullets) only when they run in sequence; otherwise the
# MAGIC cell stays one lesson (D30). Each lesson keeps **its own** `evaluation_fy` (the backtest filters on it).
# MAGIC Global Practice: DS00053 by project ID, else the file's name mapped old->new (D26). `country_iso2`
# MAGIC comes from `silver_projects` by project ID.

# COMMAND ----------

lessons = bronze_pandas("bronze_lessons")
gp_by_project = dict(zip(silver_ratings_pd["project_id"], silver_ratings_pd["global_practice"]))
iso_by_project = dict(zip(silver_projects_pd["project_id"], silver_projects_pd["country_iso2"]))

lesson_rows = []
for row in lessons.to_dict("records"):
    parts = clean.split_lessons(row.get("lessons"))
    evaluation_fy = clean.to_int(row.get("evaluation_fy"))
    gp_from_ratings = gp_by_project.get(row["project_id"])
    for index, text in enumerate(parts, start=1):
        lesson_rows.append({
            "lesson_id": f"{row['project_id']}_{row.get('evaluation_type')}_{evaluation_fy}_{index:02d}",
            "project_id": row["project_id"], "lesson_index": index, "lesson_count": len(parts), "text": text,
            "evaluation_type": row.get("evaluation_type"), "evaluation_fy": evaluation_fy,
            "approval_fy": clean.to_int(row.get("approval_fy")), "closing_fy": clean.to_int(row.get("closing_fy")),
            "global_practice": gp_from_ratings or clean.current_global_practice(row.get("global_practice")),
            "global_practice_source": "ratings" if gp_from_ratings else ("lessons_file_mapped" if row.get("global_practice") else None),
            "global_practice_raw": row.get("global_practice"), "practice_group": row.get("practice_group"),
            "region": row.get("wb_region"), "country_name": row.get("country"),
            "country_iso2": iso_by_project.get(row["project_id"]), "instrument": row.get("wb_lending_instrument_type"),
            "agreement_type": row.get("wb_agreement_type"), "project_volume": row.get("project_volume"),
            "outcome": row.get("ieg_outcome_ratings"), "outcome_score": clean.outcome_score(row.get("ieg_outcome_ratings")),
            "text_url": row.get("text_url"), "pdf_url": row.get("pdf_url"),
        })
silver_lessons_pd = pd.DataFrame(lesson_rows)
print(f"{len(lessons):,} evaluation rows -> {len(silver_lessons_pd):,} lessons; "
      f"cells split: {(silver_lessons_pd['lesson_count'] > 1).groupby(silver_lessons_pd['project_id']).any().sum():,}")

LESSONS_SCHEMA = T.StructType([
    T.StructField("lesson_id", T.StringType()), T.StructField("project_id", T.StringType()),
    T.StructField("lesson_index", T.IntegerType()), T.StructField("lesson_count", T.IntegerType()),
    T.StructField("text", T.StringType()), T.StructField("evaluation_type", T.StringType()),
    T.StructField("evaluation_fy", T.IntegerType()), T.StructField("approval_fy", T.IntegerType()),
    T.StructField("closing_fy", T.IntegerType()), T.StructField("global_practice", T.StringType()),
    T.StructField("global_practice_source", T.StringType()), T.StructField("global_practice_raw", T.StringType()),
    T.StructField("practice_group", T.StringType()), T.StructField("region", T.StringType()),
    T.StructField("country_name", T.StringType()), T.StructField("country_iso2", T.StringType()),
    T.StructField("instrument", T.StringType()), T.StructField("agreement_type", T.StringType()),
    T.StructField("project_volume", T.StringType()), T.StructField("outcome", T.StringType()),
    T.StructField("outcome_score", T.IntegerType()), T.StructField("text_url", T.StringType()),
    T.StructField("pdf_url", T.StringType()),
])
save_pandas(silver_lessons_pd, "silver_lessons", LESSONS_SCHEMA)

# COMMAND ----------

# MAGIC %md ## silver_documents
# MAGIC Metadata plus full text for the scoped ICR / ICR Review documents, with `doc_fy` from the document date.

# COMMAND ----------

docs = spark.table("bronze_documents")
doc_date = F.to_date(F.substring("docdt", 1, 10))
silver_documents = docs.select(
    F.col("id").alias("doc_id"), "project_id",
    F.when(F.col("docty") == "Implementation Completion and Results Report", "icr")
     .when(F.col("docty") == "Implementation Completion Report Review", "icrr").otherwise("other").alias("doc_type"),
    "docty", doc_date.alias("doc_date"),
    # World Bank FY starts July 1
    F.when(F.month(doc_date) >= 7, F.year(doc_date) + 1).otherwise(F.year(doc_date)).alias("doc_fy"),
    F.col("display_title").alias("title"), "lang", F.col("pdfurl").alias("pdf_url"), F.col("txturl").alias("txt_url"),
    F.length("text").alias("chars"), "text",
)
save(silver_documents, "silver_documents")

# COMMAND ----------

# MAGIC %md ## silver_contracts
# MAGIC Contract awards typed: `signing_date` parsed from `01-Aug-2019`, `amount_usd` numeric, labels trimmed.
# MAGIC Coverage starts with contracts signed in FY2020 (July 2019), see `docs/DATA_NOTES.md`.

# COMMAND ----------

contracts = spark.table("bronze_contracts")
silver_contracts = contracts.select(
    "project_id", F.col("wb_contract_number"), F.col("borrower_contract_reference_number").alias("borrower_contract_reference"),
    F.col("contract_description").alias("description"),
    F.to_date(F.col("contract_signing_date"), "dd-MMM-yyyy").alias("signing_date"),
    F.col("fiscal_year").cast("int").alias("fiscal_year"),
    F.trim(F.regexp_replace("procurement_category", r"\s+", " ")).alias("procurement_category"),
    F.trim(F.regexp_replace("procurement_method", r"\s+", " ")).alias("procurement_method"),
    F.trim("review_type").alias("review_type"),
    F.col("supplier_contract_amount_usd").cast("double").alias("amount_usd"),
    "supplier", "supplier_id", "supplier_country", "supplier_country_code", "borrower_country", "borrower_country_code",
    "region", F.col("project_global_practice").alias("project_global_practice_raw"),
    F.to_date(F.col("as_of_date"), "dd-MMM-yyyy").alias("as_of_date"),
).join(spark.table("silver_ratings").select("project_id", "global_practice"), "project_id", "left")
save(silver_contracts, "silver_contracts")
unparsed_dates = spark.table("silver_contracts").filter(F.col("signing_date").isNull()).count()
print(f"contracts with unparseable signing_date: {unparsed_dates}")
REPORT["dq"]["contracts_unparsed_signing_dates"] = unparsed_dates

# COMMAND ----------

# MAGIC %md ## gold_procurement_profile
# MAGIC Per project: contract count and value, split by procurement category, the method mix, the share
# MAGIC under prior review, first and last signing dates.

# COMMAND ----------

c = spark.table("silver_contracts")
category_pivot = (c.groupBy("project_id").pivot("procurement_category",
                   ["Consultant Services", "Goods", "Works", "Non-consulting Services"])
                   .agg(F.count(F.lit(1)).alias("count"), F.sum("amount_usd").alias("amount_usd")))  # count("*") is rejected inside pivot
# pivot names columns like "Consultant Services_count": make them SQL-friendly
for column in category_pivot.columns:
    if column != "project_id":
        new_name = re.sub(r"[^a-z0-9]+", "_", column.lower()).strip("_")
        category_pivot = category_pivot.withColumnRenamed(column, new_name)

method_mix = (c.groupBy("project_id", "procurement_method").count()
                .groupBy("project_id").agg(F.map_from_entries(F.collect_list(F.struct("procurement_method", "count"))).alias("method_mix")))

profile = (c.groupBy("project_id").agg(
                F.count("*").alias("contract_count"), F.sum("amount_usd").alias("total_amount_usd"),
                F.expr("percentile_approx(amount_usd, 0.5)").alias("median_amount_usd"),
                F.sum(F.when(F.col("review_type") == "Prior", 1).otherwise(0)).alias("prior_review_count"),
                F.min("signing_date").alias("first_signing_date"), F.max("signing_date").alias("last_signing_date"),
                F.first("global_practice", ignorenulls=True).alias("global_practice"),
                F.first("region", ignorenulls=True).alias("region"),
                F.countDistinct("supplier_country_code").alias("supplier_countries"))
            .withColumn("prior_review_share", F.round(F.col("prior_review_count") / F.col("contract_count"), 3))
            .join(category_pivot, "project_id", "left").join(method_mix, "project_id", "left"))
save(profile, "gold_procurement_profile")

# COMMAND ----------

# MAGIC %md ## gold_time_to_first_contract
# MAGIC Projects approved on or after 2019-07-01 (the contracts data starts in FY2020). `event_type`:
# MAGIC 1 = first contract signed, 2 = closed/cancelled with none (competing event, D25), 0 = active with
# MAGIC none (censored). Dates are kept so the tool can re-derive outcomes as of any date.

# COMMAND ----------

first_signing = (c.groupBy("project_id").agg(F.min("signing_date").alias("first_signing_date")).toPandas())
first_by_project = dict(zip(first_signing["project_id"], first_signing["first_signing_date"]))


def benchmark_global_practice(p: dict) -> tuple[str | None, str | None]:
    """D41: the ratings GP when IEG has rated the project; otherwise the GP implied by the project's dominant
    major sector (largest summed share in the v3 `major_sectors` field). Most of this cohort was approved
    after FY2020 and is not rated yet, so without the fallback the benchmark had no Water, Digital or
    Farming rows at all (Oct 31 run: 1,707 of 1,950 rows had no GP). The first-listed major sector was
    tried first and rejected: the v2 list is not in share order."""
    gp = gp_by_project.get(p["project_id"])
    if gp:
        return gp, "ratings"
    gp = clean.global_practice_from_sectors([p.get("dominant_major_sector") or ""])
    if gp:
        return gp, "dominant_sector"
    return None, None


ttfc_rows = []
for p in silver_projects_pd.to_dict("records"):
    approval, closing = p["board_approval_date"], p["closing_date"]
    first = first_by_project.get(p["project_id"])
    first = None if first is None or pd.isna(first) else (first.date() if hasattr(first, "date") else first)
    days, event = clean.time_to_first_contract(approval, first, closing, p["status"], TODAY)
    if days is None:
        continue
    gp, gp_source = benchmark_global_practice(p)
    ttfc_rows.append({"project_id": p["project_id"], "approval_date": approval, "first_signing_date": first,
                      "closing_date": closing, "status": p["status"], "days": days, "event_type": event,
                      "as_of_computed": TODAY, "global_practice": gp, "global_practice_source": gp_source,
                      "region": p["region"], "country_iso2": p["country_iso2"], "instrument": p["instrument"],
                      "total_commitment_usd_m": p["total_commitment_usd_m"]})
ttfc_pd = pd.DataFrame(ttfc_rows)
print("event_type counts:", ttfc_pd["event_type"].value_counts().to_dict())
print("global_practice source:", ttfc_pd["global_practice_source"].fillna("none").value_counts().to_dict())
REPORT["dq"]["time_to_first_contract_gp_source"] = {str(k): int(v) for k, v in ttfc_pd["global_practice_source"].fillna("none").value_counts().items()}
# How good is the dominant-sector mapping? Measured on projects IEG rated in FY2018 or later (Global
# Practices exist since FY2015 and older evaluations often carry no GP), where both labels exist.
fy_by_project = dict(zip(silver_ratings_pd["project_id"], silver_ratings_pd["evaluation_fy"]))
rated = silver_projects_pd[silver_projects_pd["project_id"].map(lambda i: bool(gp_by_project.get(i)) and (fy_by_project.get(i) or 0) >= 2018)].copy()
rated["gp_from_sectors"] = rated["dominant_major_sector"].map(lambda s: clean.global_practice_from_sectors([s or ""]))
rated["gp_rated"] = rated["project_id"].map(gp_by_project)
mapped = rated[rated["gp_from_sectors"].notna()]
agreement = {gp: {"n_rated": int((rated["gp_rated"] == gp).sum()),
                  "n_mapped": int((mapped["gp_from_sectors"] == gp).sum()),
                  "precision": round(float(((mapped["gp_from_sectors"] == gp) & (mapped["gp_rated"] == gp)).sum() / max(1, (mapped["gp_from_sectors"] == gp).sum())), 3),
                  "recall": round(float(((mapped["gp_from_sectors"] == gp) & (mapped["gp_rated"] == gp)).sum() / max(1, (rated["gp_rated"] == gp).sum())), 3)}
             for gp in ("Water", "Farming and Agribusiness", "Digital & AI")}
agreement["all_mapped_exact"] = round(float((mapped["gp_from_sectors"] == mapped["gp_rated"]).mean()), 3) if len(mapped) else None
print("sector->GP mapping vs ratings GP:", agreement)
REPORT["dq"]["sector_gp_mapping_vs_ratings"] = agreement
TTFC_SCHEMA = T.StructType([
    T.StructField("project_id", T.StringType()), T.StructField("approval_date", T.DateType()),
    T.StructField("first_signing_date", T.DateType()), T.StructField("closing_date", T.DateType()),
    T.StructField("status", T.StringType()), T.StructField("days", T.IntegerType()),
    T.StructField("event_type", T.IntegerType()), T.StructField("as_of_computed", T.DateType()),
    T.StructField("global_practice", T.StringType()), T.StructField("global_practice_source", T.StringType()),
    T.StructField("region", T.StringType()),
    T.StructField("country_iso2", T.StringType()), T.StructField("instrument", T.StringType()),
    T.StructField("total_commitment_usd_m", T.DoubleType()),
])
save_pandas(ttfc_pd, "gold_time_to_first_contract", TTFC_SCHEMA)
REPORT["dq"]["time_to_first_contract_events"] = {int(k): int(v) for k, v in ttfc_pd["event_type"].value_counts().items()}

# COMMAND ----------

# MAGIC %md ## gold_project_profile
# MAGIC ratings (left side) ⨝ projects ⨝ lesson counts ⨝ document availability ⨝ contract counts. One row per evaluated project.

# COMMAND ----------

r = spark.table("silver_ratings").alias("r")
p = spark.table("silver_projects").withColumn("in_projects_api", F.lit(True)).alias("p")
lesson_counts = spark.table("silver_lessons").groupBy("project_id").agg(F.count("*").alias("lesson_count"))
doc_flags = (spark.table("silver_documents").groupBy("project_id").agg(
    F.max(F.when(F.col("doc_type") == "icr", True).otherwise(False)).alias("has_icr"),
    F.max(F.when(F.col("doc_type") == "icrr", True).otherwise(False)).alias("has_icrr"),
    F.count("*").alias("document_count")))
contract_counts = spark.table("gold_procurement_profile").select("project_id", "contract_count")

profile = (r.join(p, "project_id", "left").join(lesson_counts, "project_id", "left")
             .join(doc_flags, "project_id", "left").join(contract_counts, "project_id", "left")
           .select(
               "project_id", F.coalesce(F.col("p.project_name"), F.col("r.project_name")).alias("project_name"),
               F.col("r.outcome"), F.col("r.outcome_score"), F.col("r.successful"), F.col("r.evaluation_type"),
               F.col("r.evaluation_fy"), F.coalesce(F.col("p.approval_fy"), F.col("r.approval_fy")).alias("approval_fy"),
               F.coalesce(F.col("p.closing_fy"), F.col("r.final_closing_fy")).alias("closing_fy"),
               F.col("r.global_practice"), F.col("r.practice_group"),
               F.coalesce(F.col("p.region"), F.col("r.region")).alias("region"),
               F.coalesce(F.col("p.country_name"), F.col("r.country_name")).alias("country_name"),
               F.col("p.country_iso2"), F.col("p.is_multi_country"),
               # ratings use IPF/DPF/PforR; projects spell the instrument out. Keep both.
               F.col("r.instrument").alias("instrument"), F.col("p.instrument").alias("instrument_detail"),
               F.col("r.agreement_type"), F.col("r.country_lending_group"), F.col("r.fcs_status"),
               F.col("p.status"), F.col("p.board_approval_date"), F.col("p.closing_date"), F.col("p.total_commitment_usd_m"),
               F.col("p.pdo"), F.col("p.major_sector_names"),
               F.coalesce(F.col("lesson_count"), F.lit(0)).alias("lesson_count"),
               F.coalesce(F.col("has_icr"), F.lit(False)).alias("has_icr"),
               F.coalesce(F.col("has_icrr"), F.lit(False)).alias("has_icrr"),
               F.coalesce(F.col("document_count"), F.lit(0)).alias("document_count"),
               F.coalesce(F.col("contract_count"), F.lit(0)).alias("contract_count"),
               F.coalesce(F.col("in_projects_api"), F.lit(False)).alias("in_projects_api"),
               F.col("r.bank_performance"), F.col("r.quality_at_entry"), F.col("r.quality_of_supervision"), F.col("r.me_quality"),
           ))
save(profile, "gold_project_profile")

# COMMAND ----------

# MAGIC %md ## gold_filter_values
# MAGIC The allowed values the agent's `understand` step may choose from, with how many evaluated projects carry each.

# COMMAND ----------

g = spark.table("gold_project_profile")


def filter_values(field: str, value_col: str, label_col: str | None = None):
    label = F.col(label_col) if label_col else F.col(value_col)
    return (g.filter(F.col(value_col).isNotNull()).groupBy(F.col(value_col).alias("value"))
             .agg(F.first(label).alias("label"), F.count("*").alias("n_projects"))
             .select(F.lit(field).alias("field"), "value", "label", "n_projects"))


filters = (filter_values("global_practice", "global_practice")
           .unionByName(filter_values("region", "region"))
           .unionByName(filter_values("country", "country_iso2", "country_name"))
           .unionByName(filter_values("instrument", "instrument")))
save(filters.orderBy("field", F.desc("n_projects")), "gold_filter_values")

# COMMAND ----------

# MAGIC %md ## Data-quality report
# MAGIC Hard errors (bad project IDs, duplicate ratings) stop the run at the end; coverage numbers are reported as measured.

# COMMAND ----------

PROJECT_ID_RE = r"^P\d{6}$"
for table in ["silver_projects", "silver_ratings", "silver_lessons", "silver_documents", "silver_contracts",
              "gold_project_profile", "gold_procurement_profile", "gold_time_to_first_contract"]:
    bad = spark.table(table).filter(~F.col("project_id").rlike(PROJECT_ID_RE) | F.col("project_id").isNull()).count()
    REPORT["dq"][f"{table}_bad_project_ids"] = bad
    if bad:
        REPORT["hard_errors"].append(f"{table}: {bad} rows with project_id not matching {PROJECT_ID_RE}")
    print(f"{table:<30} bad project_id rows: {bad}")

for table in ["silver_ratings", "gold_project_profile"]:
    dupes = spark.table(table).groupBy("project_id").count().filter("count > 1").count()
    REPORT["dq"][f"{table}_duplicate_project_ids"] = dupes
    if dupes:
        REPORT["hard_errors"].append(f"{table}: {dupes} duplicate project_id values")
    print(f"{table:<30} duplicate project_id values: {dupes}")

unmapped = (spark.table("silver_ratings").filter(F.col("outcome_score").isNull())
            .groupBy("outcome").count().orderBy(F.desc("count")).collect())
REPORT["dq"]["unmapped_outcomes"] = {str(row["outcome"]): row["count"] for row in unmapped}
print("outcomes without a score:", REPORT["dq"]["unmapped_outcomes"])

rated = g.count()
coverage = {
    "rated_projects": rated,
    "pct_in_projects_api": round(100 * g.filter("in_projects_api").count() / rated, 1),
    "pct_with_lessons": round(100 * g.filter("lesson_count > 0").count() / rated, 1),
    "pct_with_document_text": round(100 * g.filter("document_count > 0").count() / rated, 1),
    "pct_with_contracts": round(100 * g.filter("contract_count > 0").count() / rated, 1),
    "pct_with_country_iso2": round(100 * g.filter("country_iso2 IS NOT NULL").count() / rated, 1),
}
in_scope = g.filter("evaluation_fy >= 2015 AND global_practice IN ('Water', 'Farming and Agribusiness', 'Digital & AI')")
coverage["in_scope_projects"] = in_scope.count()
coverage["in_scope_pct_with_document_text"] = round(100 * in_scope.filter("document_count > 0").count() / max(coverage["in_scope_projects"], 1), 1)
coverage["in_scope_pct_with_both_documents"] = round(100 * in_scope.filter("has_icr AND has_icrr").count() / max(coverage["in_scope_projects"], 1), 1)
REPORT["dq"]["join_coverage"] = coverage
print(json.dumps(coverage, indent=2))

lessons_gp = spark.table("silver_lessons").groupBy("global_practice_source").count().collect()
REPORT["dq"]["lessons_global_practice_source"] = {str(row["global_practice_source"]): row["count"] for row in lessons_gp}
print("lesson GP source:", REPORT["dq"]["lessons_global_practice_source"])

# COMMAND ----------

# MAGIC %md ## Sample: Water projects in South Asia (for docs/DATA_NOTES.md)

# COMMAND ----------

sample = (g.filter("global_practice = 'Water' AND region = 'South Asia'")
           .select("project_id", "project_name", "country_name", "outcome", "successful", "evaluation_fy",
                   "total_commitment_usd_m", "lesson_count", "has_icr", "has_icrr", "contract_count")
           .orderBy(F.desc("evaluation_fy"), "project_id").limit(5))
sample_rows = [row.asDict() for row in sample.collect()]
display(sample)
REPORT["sample_water_south_asia"] = sample_rows
REPORT["sample_water_south_asia_total"] = g.filter("global_practice = 'Water' AND region = 'South Asia'").count()

# COMMAND ----------

print(json.dumps(REPORT, indent=2, default=str))
if REPORT["hard_errors"]:
    raise RuntimeError("data-quality hard errors: " + "; ".join(REPORT["hard_errors"]))
dbutils.notebook.exit(json.dumps(REPORT, default=str))
