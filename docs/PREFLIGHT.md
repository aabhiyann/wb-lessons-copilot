# Preflight results

What we checked against the live systems before building, so later phases rest on facts.

- **Part A** ran on the laptop on 2026-10-30 with `scripts/verify_apis.py` (raw responses cached in
  `data/preflight/raw/`, facts in `data/preflight/summary.json`; both gitignored).
- **Part B** ran in the workspace on 2026-10-30 as a one-time serverless run of `notebooks/00_preflight.py`
  (`databricks jobs submit --json @scripts/jobs/preflight_run.json`, run 445847612226325, 2 min 16 s,
  Python 3.12.3, Spark 4.2.0, MLflow 3.17.2). The notebook's exit value is saved as
  `data/preflight/workspace_results.json`; the executed notebook with outputs is
  `data/preflight/00_preflight_run_445847612226325.html`; a copy of the results is in the Volume under
  `/Volumes/workspace/wb_lessons/raw/preflight/`.

## Part A: laptop checks

| # | Check | Result | Evidence (pasted output) | Decision / consequence |
|---|-------|--------|--------------------------|------------------------|
| A1 | Projects API field availability (`id=` + `fl=`) | Pass | `P123513: non-empty=[... all 14 ...] missing/empty=[]`<br>`P160274: missing/empty=['project_abstract', 'boardapprovaldate']` | `pdo`, `project_abstract`, `sector`, `mjsector_namecode`, `theme_list` usable; treat `project_abstract` and `boardapprovaldate` as optional. |
| A2 | Closed Water projects filter | Pass | `status_exact=Closed&mjsector_exact=Water, Sanitation and Waste Management` → `total matching: 1895`; first 5 are multi-sector DPFs | Matches *any* sector, so it's noisy. Projects API has no GP field: scope by GP from DS00053 instead. |
| A3 | WDS v3 document-type strings | Pass | `WDS v3 OK, total documents: 621459`<br>`8,620 Implementation Completion and Results Report`<br>`7,861 Implementation Completion Report Review`<br>`7,002 Project Appraisal Document`<br>`59,777 Implementation Status and Results Report`<br>`191 Note on Cancelled Operation` | IEG's review is **"Implementation Completion Report Review"**, not "ICR Review". Facets sit under `documents.facets`; the docty facet list is capped at 100. |
| A4 | ICR / ICR Review full text via `txturl` (P123513) | Pass | `Implementation Completion Report Review: txturl OK, 66,746 characters`<br>`Implementation Completion and Results Report: txturl OK, 294,083 characters` | Use `txturl` for text; no PDF parsing needed for ICR/ICRR. ICRs are long (~300k chars), so chunking matters. |
| A5 | Finances One DS00053 (IEG ratings) | Pass | `reported row count: 12,641` (12,640 distinct project IDs)<br>`outcome: Satisfactory 5644, Moderately Satisfactory 3156, Unsatisfactory 1871, Moderately Unsatisfactory 1226, Highly Satisfactory 399, Highly Unsatisfactory 194, Not Rated 151`<br>`evaluation_fy python types: {'str': 12641}` | Exact outcome strings confirmed, plus `Not Rated`. Cast `evaluation_fy` to int. GP names are the new ones and null on 4,521 pre-FY2015 rows (D26). |
| A6 | IEG lessons file | Pass | `sheet 'Data': 9,103 rows x 23 columns`<br>`distinct Project ID: 8,103`<br>`Evaluation Type: {'ICRR': 8005, 'PPAR': 1098}` | One row per **evaluation**, lessons as one text block per row: phase 02 must split lessons. Text has run-together words ("thefollowing"). GP names mix old/new (D26). |
| A7 | Contracts coverage, DS00005 (D21, D25) | Pass | 2,000 rows at offsets `[0, 74024, 148048, 222072]`, signed 2019-07-01 to 2025-04-15<br>`review_type: Post 1761, Prior 236, NaN 3`<br>`median 58739, 25% 13666`; `<=10k: 413`<br>`contracts per project: median 2, mean 3.3, max 81` | Small post-review contracts **are** included, so time-to-first-contract isn't biased toward big prior-review contracts. First pages alone are all late 2019 (date-ordered), so never sample from the top. |
| A8 | In-scope document count (D11) | Pass | `Farming and Agribusiness: 303 rated projects, ICR 286, ICRR 302`<br>`Water: 287, ICR 279, ICRR 288`<br>`Digital & AI: 30, ICR 28, ICRR 31`<br>`Total ICR + ICR Review documents in scope: 1,214` | Under the ~1,500 threshold: keep all three GPs (D11 updated). Digital's pool is thin (30 projects). |
| A9 | Lessons download | Partly manual | Direct link exists (`.../Data/IEG_ICRR-PPAR_Lessons_2026-10-02.xlsx`) but scripted GETs get `HTTP 403`, `cf-mitigated: challenge` | Lessons stay a manual browser download; the file name is dated, so phase 01 globs `data/raw/lessons/*.xlsx`. |

Not covered by Part A: `envassesmentcategorycode` (not requested in the field list), WDS v2 (v3 worked, so not tried),
CPIA codes in WDI (proposal only).

## Part B: workspace checks (serverless, Free Edition)

| # | Check | Result | Evidence (pasted output) | Decision / consequence |
|---|-------|--------|--------------------------|------------------------|
| B1 | Schema `workspace.wb_lessons`, Volume `raw`, current catalog | Pass | `catalog=workspace, volume files=1` (the ISR PDF uploaded with `databricks fs cp`) | Names from ARCHITECTURE "Naming" work as-is. |
| B2 | Outbound internet from serverless (D3) | Pass | `projects_api 200 0.21s`, `indicators_api 200 0.10s`, `finances_one 200 0.21s`, `documents_text 200 0.32s` (redirects to `documents1.worldbank.org/.../txt/`), `documents1_text 200 0.11s`, `control_pypi 200`<br>`wds_api ReadTimeout (10s)` (same host as projects_api; 0.3–0.6 s from the laptop on 4 retries, so one slow response, not a block)<br>`ieg_page 403` (Cloudflare challenge, same as from the laptop) | **D3 closed:** Free Edition notebooks reach all World Bank API hosts we need. Ingestion can later move into a Lakeflow Job. The IEG lessons file still has to be downloaded by hand. Give WDS calls a longer timeout plus retries. |
| B3 | Chat model endpoints (D12) | Pass | 9 chat endpoints tested, `7/9 return valid JSON`:<br>`gpt-oss-120b 1.20s`, `gpt-oss-20b 1.24s`, `llama-4-maverick 1.17s` (0.50s in JSON mode), `meta-llama-3-3-70b-instruct 0.46s`, `qwen3-next-80b-a3b-instruct 0.33s`, `gemma-3-12b 0.68s`, `meta-llama-3-1-8b-instruct 4.93s`; all 7 also accept `response_format={"type":"json_object"}`<br>`qwen35-122b-a10b`: responds (2.5s) but `content` is a list of reasoning parts, so the reply didn't parse as JSON<br>`deepseek-v4-flash-0731`: `400 This endpoint ... is deprecated`<br>No frontier-model endpoints exist on this workspace (the list has 12 endpoints, 9 chat + 3 embedding). | **D12 closed:** `databricks-gpt-oss-120b` primary (strongest open model available, valid JSON plain and in JSON mode, ~1.2 s, 128k context). Fallback `databricks-llama-4-maverick`, then `databricks-meta-llama-3-3-70b-instruct`. Don't use qwen35 (reasoning content) or deepseek (deprecated). |
| B4 | Embedding endpoints | Pass | `databricks-gte-large-en: ok, 1024 dims, 0.23s`; `bge-large-en 1024 dims 0.23s`; `qwen3-embedding-0-6b 1024 dims 0.63s` | `databricks-gte-large-en` for the AI Search index (managed embeddings), as planned. |
| B5 | AI Search endpoint | Pass | SDK is `databricks-ai-search` (`from databricks.ai_search.client import AISearchClient`), not `databricks-vectorsearch`.<br>`existing_before: []`, `created_now: true`, `endpoint_type: STANDARD`, `state: ONLINE` within the run | Endpoint `wb-lessons` exists and is ONLINE. Phase 03 creates the Delta Sync index on it. `databricks-ai-search` and `openai` are not in the serverless base image: declare them in the job environment (`scripts/jobs/preflight_run.json`) or pip-install in the notebook. |
| B6 | AI Functions: `ai_query`, `ai_extract`, `ai_parse_document` | Pass | `ai_query('databricks-gpt-oss-120b', 'Say hi in 3 words')` → `"Hi there friend."` (4.9s)<br>`ai_extract(..., '["overall_risk_rating"]', options => map('version','2.1'))` → `{"response":{"overall_risk_rating":{"value":"Substantial"}},"error_message":null}` (2.5s)<br>legacy `ai_extract(..., array('overall_risk_rating'))` → `["Substantial"]` (3.4s)<br>`ai_parse_document(content, map('version','2.0'))` on the 8-page Nepal ISR → VARIANT, 33,405 chars of JSON, elements typed `page_header`, `figure`, `text`, ... with `bbox` and `page_id` (33.4s) | Phase 03b can use `ai_parse_document` for ISR PDFs (page ids come free, which the citation needs) and `ai_extract` 2.1 for ratings. Budget ~30 s per 8-page ISR. |
| B7 | MLflow experiment + trace | Pass | experiment `/Users/<your-email>/wb-lessons-experiment` id `2934270219236835`; trace `tr-ab1da366c1d17cf8f7a653bff6b903e1` from `@mlflow.trace` | Tracing works on serverless; MLflow 3.17.2. |
| B8 | `mlflow.genai.evaluate` with built-in judges | Pass | scorers available: `Safety, RelevanceToQuery, RetrievalGroundedness, Correctness, Guidelines`; ran `Safety` + `RelevanceToQuery` with `model="databricks:/databricks-gpt-oss-120b"` on 2 toy rows → `safety/mean 1.0, relevance_to_query/mean 1.0`, run `7a94daf811ff43dd83786e269fcb4fc2` | Built-in judges run on Free Edition when pointed at an available endpoint (the default judge model is not available here, so always pass `model=`). The ARCHITECTURE "VERIFY judges" note is answered. |

Observed differences from the research notes (project rules "Platform constraints"): Frontier-model endpoints are not
present at all (not "rate limit 0"); `databricks-deepseek-v4-flash-0731` is listed but deprecated; serverless
hides `spark.databricks.clusterUsageTags.*` configs (reading one raises `CONFIG_NOT_AVAILABLE`).

## Run log (Part B)
1. Run 665733096443199: failed at 77 s, `CONFIG_NOT_AVAILABLE` on `spark.conf.get("spark.databricks.clusterUsageTags.sparkVersion")`. Removed the read.
2. Run 114557275643237: failed at 76 s, `ModuleNotFoundError: openai` from `get_open_ai_client()`. Added `openai` to the environment and an in-notebook `ensure_package` fallback.
3. Run 445847612226325: success, 136 s, all 8 checks pass.
