# Databricks notebook source
# MAGIC %md
# MAGIC # 04 Tools: Unity Catalog SQL table functions
# MAGIC
# MAGIC Phase 04 (`prompts/04_tools.md`, D6, D7, D14, D24). Deterministic, governed functions the agent calls
# MAGIC through the SQL warehouse. Every function takes the leakage parameters `as_of_fy` and
# MAGIC `exclude_project_id`; UC SQL functions can't default to NULL cleanly, so the sentinels are
# MAGIC **`as_of_fy = 0` (no limit) and `exclude_project_id = ''` (none)**, and every COMMENT says so.
# MAGIC
# MAGIC Point-in-time rule (D24): when `as_of_fy > 0`, outcome fields of projects whose rating was assigned
# MAGIC in or after that fiscal year are returned as NULL ('unknown'), and such projects are excluded from
# MAGIC `find_similar_projects` and `rating_breakdown` altogether, because they weren't "evaluated" yet.

# COMMAND ----------

import json

CATALOG, SCHEMA = "workspace", "wb_lessons"
spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")
REPORT = {}

# COMMAND ----------

# MAGIC %md ## find_similar_projects

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE FUNCTION find_similar_projects(
    global_practice STRING, region STRING, country_iso2 STRING, instrument STRING,
    max_rows INT, as_of_fy INT, exclude_project_id STRING)
RETURNS TABLE (
    project_id STRING, project_name STRING, country_name STRING, country_iso2 STRING, region STRING,
    instrument STRING, outcome STRING, outcome_score INT, successful BOOLEAN, evaluation_fy INT,
    approval_fy INT, total_commitment_usd_m DOUBLE, match_score INT, is_close_match BOOLEAN,
    has_lessons BOOLEAN, has_docs BOOLEAN, contract_count BIGINT)
COMMENT 'Evaluated projects in the same Global Practice, scored for similarity: +3 same country (ISO2), +2 same region, +1 same instrument (IPF/DPF/PforR), +1 evaluated within 8 fiscal years of as_of_fy (or of the current FY when as_of_fy = 0). is_close_match = match_score >= 3. Leakage control: as_of_fy > 0 keeps only projects with evaluation_fy < as_of_fy; exclude_project_id (use empty string for none) removes that project. Ordered by match_score desc, evaluation_fy desc; max_rows limits the result.'
RETURN
    -- LIMIT must be a constant inside a SQL function, so the row cap is a window rank instead.
    SELECT project_id, project_name, country_name, country_iso2, region, instrument, outcome, outcome_score, successful,
           evaluation_fy, approval_fy, total_commitment_usd_m, match_score, match_score >= 3 AS is_close_match,
           lesson_count > 0 AS has_lessons, document_count > 0 AS has_docs, contract_count
    FROM (
        SELECT scored.*, ROW_NUMBER() OVER (ORDER BY match_score DESC, evaluation_fy DESC, project_id) AS rn
        FROM (
        SELECT p.*,
               CAST(CASE WHEN find_similar_projects.country_iso2 IS NOT NULL AND p.country_iso2 = find_similar_projects.country_iso2 THEN 3 ELSE 0 END
                  + CASE WHEN find_similar_projects.region IS NOT NULL AND p.region = find_similar_projects.region THEN 2 ELSE 0 END
                  + CASE WHEN find_similar_projects.instrument IS NOT NULL AND p.instrument = find_similar_projects.instrument THEN 1 ELSE 0 END
                  + CASE WHEN p.evaluation_fy >= COALESCE(NULLIF(find_similar_projects.as_of_fy, 0),
                                                          CASE WHEN month(current_date()) >= 7 THEN year(current_date()) + 1 ELSE year(current_date()) END) - 8
                         THEN 1 ELSE 0 END AS INT) AS match_score
        FROM gold_project_profile p
        WHERE p.global_practice = find_similar_projects.global_practice
          AND p.outcome_score IS NOT NULL
          AND (find_similar_projects.as_of_fy = 0 OR p.evaluation_fy < find_similar_projects.as_of_fy)
          AND (find_similar_projects.exclude_project_id = '' OR p.project_id <> find_similar_projects.exclude_project_id)
        ) AS scored
    )
    WHERE rn <= find_similar_projects.max_rows
    ORDER BY rn
""")

# COMMAND ----------

# MAGIC %md ## rating_breakdown (the base rate)

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE FUNCTION rating_breakdown(global_practice STRING, region STRING, as_of_fy INT, exclude_project_id STRING)
RETURNS TABLE (
    scope STRING, n BIGINT, n_successful BIGINT, share_successful DOUBLE,
    n_highly_satisfactory BIGINT, n_satisfactory BIGINT, n_moderately_satisfactory BIGINT,
    n_moderately_unsatisfactory BIGINT, n_unsatisfactory BIGINT, n_highly_unsatisfactory BIGINT)
COMMENT 'Base rate of IEG outcomes for evaluated projects in a Global Practice: one row for the region (scope = region name, when region is not NULL) and one for the whole Global Practice (scope = ALL). successful = Moderately Satisfactory or better. Leakage control: as_of_fy > 0 keeps only evaluation_fy < as_of_fy; exclude_project_id removes that project (empty string for none).'
RETURN
    SELECT scope, COUNT(*) AS n, SUM(CASE WHEN successful THEN 1 ELSE 0 END) AS n_successful,
           ROUND(SUM(CASE WHEN successful THEN 1 ELSE 0 END) / COUNT(*), 3) AS share_successful,
           SUM(CASE WHEN outcome_score = 6 THEN 1 ELSE 0 END) AS n_highly_satisfactory,
           SUM(CASE WHEN outcome_score = 5 THEN 1 ELSE 0 END) AS n_satisfactory,
           SUM(CASE WHEN outcome_score = 4 THEN 1 ELSE 0 END) AS n_moderately_satisfactory,
           SUM(CASE WHEN outcome_score = 3 THEN 1 ELSE 0 END) AS n_moderately_unsatisfactory,
           SUM(CASE WHEN outcome_score = 2 THEN 1 ELSE 0 END) AS n_unsatisfactory,
           SUM(CASE WHEN outcome_score = 1 THEN 1 ELSE 0 END) AS n_highly_unsatisfactory
    FROM (
        SELECT 'ALL' AS scope, p.* FROM gold_project_profile p
        WHERE p.global_practice = rating_breakdown.global_practice AND p.outcome_score IS NOT NULL
          AND (rating_breakdown.as_of_fy = 0 OR p.evaluation_fy < rating_breakdown.as_of_fy)
          AND (rating_breakdown.exclude_project_id = '' OR p.project_id <> rating_breakdown.exclude_project_id)
        UNION ALL
        SELECT p.region AS scope, p.* FROM gold_project_profile p
        WHERE p.global_practice = rating_breakdown.global_practice AND p.outcome_score IS NOT NULL
          AND rating_breakdown.region IS NOT NULL AND p.region = rating_breakdown.region
          AND (rating_breakdown.as_of_fy = 0 OR p.evaluation_fy < rating_breakdown.as_of_fy)
          AND (rating_breakdown.exclude_project_id = '' OR p.project_id <> rating_breakdown.exclude_project_id)
    )
    GROUP BY scope
""")

# COMMAND ----------

# MAGIC %md ## get_project and find_related_projects

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE FUNCTION get_project(project_id STRING, as_of_fy INT)
RETURNS TABLE (
    project_id STRING, project_name STRING, status STRING, global_practice STRING, region STRING, country_name STRING,
    country_iso2 STRING, instrument STRING, instrument_detail STRING, approval_fy INT, closing_fy INT,
    board_approval_date DATE, closing_date DATE, total_commitment_usd_m DOUBLE, pdo STRING,
    outcome STRING, outcome_score INT, successful BOOLEAN, evaluation_type STRING, evaluation_fy INT,
    lesson_count BIGINT, has_icr BOOLEAN, has_icrr BOOLEAN, contract_count BIGINT)
COMMENT 'One evaluated project from gold_project_profile. Point-in-time rule: when as_of_fy > 0 and the IEG rating was assigned in or after as_of_fy, outcome, outcome_score, successful, evaluation_type and evaluation_fy come back NULL (unknown at that time).'
RETURN
    SELECT p.project_id, p.project_name, p.status, p.global_practice, p.region, p.country_name, p.country_iso2,
           p.instrument, p.instrument_detail, p.approval_fy, p.closing_fy, p.board_approval_date, p.closing_date,
           p.total_commitment_usd_m, p.pdo,
           CASE WHEN get_project.as_of_fy > 0 AND p.evaluation_fy >= get_project.as_of_fy THEN NULL ELSE p.outcome END AS outcome,
           CASE WHEN get_project.as_of_fy > 0 AND p.evaluation_fy >= get_project.as_of_fy THEN NULL ELSE p.outcome_score END AS outcome_score,
           CASE WHEN get_project.as_of_fy > 0 AND p.evaluation_fy >= get_project.as_of_fy THEN NULL ELSE p.successful END AS successful,
           CASE WHEN get_project.as_of_fy > 0 AND p.evaluation_fy >= get_project.as_of_fy THEN NULL ELSE p.evaluation_type END AS evaluation_type,
           CASE WHEN get_project.as_of_fy > 0 AND p.evaluation_fy >= get_project.as_of_fy THEN NULL ELSE p.evaluation_fy END AS evaluation_fy,
           p.lesson_count, p.has_icr, p.has_icrr, p.contract_count
    FROM gold_project_profile p
    WHERE p.project_id = get_project.project_id
""")

spark.sql("""
CREATE OR REPLACE FUNCTION find_related_projects(country_iso2 STRING, global_practice STRING, as_of_fy INT)
RETURNS TABLE (
    project_id STRING, project_name STRING, status STRING, global_practice STRING, instrument STRING,
    approval_fy INT, closing_fy INT, closing_date DATE, total_commitment_usd_m DOUBLE, outcome STRING,
    has_history BOOLEAN, isr_count BIGINT)
COMMENT 'Closed or dropped projects in the same country (ISO2) and Global Practice from silver_projects, newest closing first: candidate predecessors for the implementation-history view, which the user confirms. has_history says whether ISR observations were loaded for it. Leakage control: as_of_fy > 0 keeps only projects whose approval_fy < as_of_fy. Projects whose Global Practice is unknown (older than FY2015 in DS00053) are included when global_practice is NULL.'
RETURN
    SELECT s.project_id, s.project_name, s.status, s.global_practice, s.instrument, s.approval_fy, s.closing_fy,
           s.closing_date, s.total_commitment_usd_m, r.outcome,
           COALESCE(h.isr_count, 0) > 0 AS has_history, COALESCE(h.isr_count, 0) AS isr_count
    FROM silver_projects s
    LEFT JOIN silver_ratings r ON r.project_id = s.project_id
    LEFT JOIN (SELECT project_id, COUNT(DISTINCT doc_id) AS isr_count FROM silver_isr_observations
               WHERE method = 'parser' GROUP BY project_id) h ON h.project_id = s.project_id
    WHERE s.country_iso2 = find_related_projects.country_iso2
      AND (find_related_projects.global_practice IS NULL OR s.global_practice = find_related_projects.global_practice)
      AND (s.status IN ('Closed', 'Dropped') OR (s.closing_date IS NOT NULL AND s.closing_date < current_date()))
      AND (find_related_projects.as_of_fy = 0 OR s.approval_fy < find_related_projects.as_of_fy)
    ORDER BY s.closing_date DESC NULLS LAST, s.project_id
""")

# COMMAND ----------

# MAGIC %md ## Integration checks (real rows; pasted into docs/DATA_NOTES.md)

# COMMAND ----------

def rows(sql: str, limit: int = 12) -> list[dict]:
    result = [r.asDict() for r in spark.sql(sql).limit(limit).collect()]
    print(f"\n{sql.strip()}\n  -> {len(result)} rows")
    for r in result:
        print("  ", {k: v for k, v in r.items() if k not in ("pdo",)})
    return result


REPORT["similar_water_sa_np"] = rows("SELECT * FROM find_similar_projects('Water', 'South Asia', 'NP', 'IPF', 10, 0, '')")
REPORT["similar_water_sa_np_asof_2020"] = rows("SELECT project_id, evaluation_fy, match_score FROM find_similar_projects('Water', 'South Asia', 'NP', 'IPF', 10, 2020, '')")
REPORT["similar_asof_2020_max_fy"] = spark.sql("SELECT MAX(evaluation_fy) AS max_fy FROM find_similar_projects('Water', 'South Asia', 'NP', 'IPF', 500, 2020, '')").first()["max_fy"]
REPORT["breakdown_water_sa"] = rows("SELECT * FROM rating_breakdown('Water', 'South Asia', 0, '')")
REPORT["breakdown_water_sa_asof_2020"] = rows("SELECT * FROM rating_breakdown('Water', 'South Asia', 2020, '')")
REPORT["get_project_P143036"] = rows("SELECT project_id, outcome, evaluation_fy, lesson_count, has_icr, has_icrr, contract_count FROM get_project('P143036', 0)")
REPORT["get_project_P143036_asof_2020"] = rows("SELECT project_id, outcome, evaluation_fy FROM get_project('P143036', 2020)")
REPORT["related_np_water"] = rows("SELECT project_id, project_name, status, closing_fy, outcome, has_history, isr_count FROM find_related_projects('NP', 'Water', 0)")
REPORT["related_np_digital"] = rows("SELECT project_id, project_name, status, closing_fy, outcome, has_history, isr_count FROM find_related_projects('NP', 'Digital & AI', 0)")
REPORT["functions"] = [r["function"] for r in spark.sql(f"SHOW USER FUNCTIONS IN {CATALOG}.{SCHEMA}").collect()]
assert REPORT["similar_asof_2020_max_fy"] is None or REPORT["similar_asof_2020_max_fy"] < 2020, "leakage: evaluation_fy >= as_of_fy returned"
dbutils.notebook.exit(json.dumps(REPORT, default=str))
