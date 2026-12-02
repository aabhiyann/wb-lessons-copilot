# Decision log

Every meaningful choice goes here: what, why, what else was considered, and the tradeoff.
This file is the answer to "why did you do it this way?" Add to it as you build. Open decisions are marked **OPEN**.

---

## D1. Build a design-time Lessons Copilot (not a general chatbot)
- **Why:** IEG documents that lessons are found by chance and rarely reused. A general project chatbot would duplicate Knowledge 360, which the Bank already runs on Databricks.
- **Alternatives:** portfolio risk map from status reports (no public ratings data for active projects, so PDF extraction risk); completion-report evidence checker (narrower user, overlaps IEG pilots); general chatbot (duplicate).
- **Tradeoff:** overlaps IEG's Lessons Explorer pilot. Answer: this one is rating-aware, design-time, and evaluated.
- **Say it as:** "I picked the problem IEG has documented most clearly, and I designed it to fit the stack the Bank already uses."

## D2. Code-first agent, not a no-code assistant
- **Why:** Knowledge Assistant isn't available on Free Edition, and the current Databricks docs list it (and Supervisor Agent) as legacy, recommending the Agent Bricks CLI for code-based agents. Code also makes every design choice visible: routing, prompts, tools, the verify loop.
- **Alternatives:** Genie Agent with files attached (no code, Beta, throttled on Free Edition).
- **Tradeoff:** more build time; in return, full MLflow evaluation and tracing.

## D3. Download data on the laptop, upload to a Volume
- **Why:** Free Edition limits outbound internet to trusted domains; World Bank hosts aren't confirmed. Downloading locally with a manifest is reliable and reproducible.
- **Alternative:** notebooks call the APIs directly in a scheduled job.
- **Closed 2026-10-30 (preflight B2):** serverless notebooks on Free Edition reach `search.worldbank.org`, `api.worldbank.org`, `datacatalogapi.worldbank.org` and `documents1.worldbank.org` (all HTTP 200 in under 0.4 s; one WDS call timed out at 10 s but the same host answered another call, so use retries). The IEG lessons page returns 403 (Cloudflare) from both laptop and notebook. **Keep laptop downloads for the first load** (already written, cached, reproducible); note in the proposal that ingestion can move into a Lakeflow Job with no network change. The lessons file stays a manual download either way.

## D4. One `knowledge_chunks` table and one AI Search index
- **Why:** Free Edition allows one AI Search endpoint; one index with `source_type` and metadata filters is simplest and searches lessons and report text together.
- **Alternative:** separate indexes per source. More flexible ranking, more quota.

## D5. LangGraph state graph with two bounded loops
- **Why:** the workflow has a known order, so fixed nodes are predictable and testable. The model on Free Edition may be a smaller open model. Loops exist only where they help: relax filters at most once if there are fewer than 5 close matches; synthesize at most twice (one retry) if verification fails.
- **Alternative:** free ReAct tool loop. More flexible, harder to test, more failure modes with smaller models.
- **Say it as:** "Graph for the parts I know, loop only where flexibility pays."
- **Note (Nov 2, 2026):** the reason for the fixed graph is that the steps are known, testable and bounded: each node
  has a contract and a unit test, both loops have a fixed cap, and the latency and the failure modes are predictable
  (`eval/RESULTS.md`, latency by node). It is not model size; a larger model would get the same graph.

## D6. Structured filtering before retrieval (SQL first, then search)
- **Why:** "similar project" is best defined by structure: same Global Practice, region, instrument, closed and rated. Filtering first keeps the context small and relevant, and lets the agent report base rates.
- **Alternative:** pure semantic search over all text. Simpler, but mixes sectors and can't contrast outcomes.

## D7. Contrast successful vs unsuccessful projects
- **Why:** a flat list of lessons is generic. Splitting evidence by IEG outcome lets the agent say what the successful projects did differently. That's the insight a TTL actually needs.
- **Tradeoff:** needs enough rated projects on both sides; the thin-evidence rule handles small samples.

## D8. Hybrid search
- **Why:** country names, acronyms (PIU, O&M, IDA) and sector terms match better with keywords; meaning matches better with embeddings. Hybrid gets both.

## D9. Evaluation = citation check + judges + leakage-free backtest + ablation
- **Why:** "how do you know it works" needs numbers. The backtest only allows lessons that existed before the target project's evaluation, so it can't cheat. The ablation shows each design choice earns its place.
- **Rule:** report real numbers only, including weak ones.

## D10. React + TypeScript front end on Databricks Apps, served by FastAPI
- **Why:** shows frontend skill; streaming step events makes the agent's work visible in the demo; one app slot.
- **Alternative:** Streamlit (faster, less to show).

## D11. Scope completion-document text to Digital Development, Water and Agriculture GPs, FY2015+ evaluations
- **Why:** keeps embedding and indexing inside Free Edition quotas, and supports the Nepal digital demo (D16). Lessons and ratings are loaded in full because they're small. If preflight shows more than about 1,500 documents, keep Digital Development and one other.
- **Preflight result (2026-10-30):** 1,214 ICR + ICR Review documents in scope (Agriculture 588, Water 567, Digital 59), under the threshold, so all three GPs stay. The GPs are now called Farming and Agribusiness, Water, and Digital & AI (D26). Digital has only 30 rated projects since FY2015, so its comparison pool is thin.

## D12. LLM: `databricks-gpt-oss-120b`, fallback `databricks-llama-4-maverick`
- **Need:** structured JSON output, context window ≥ 32k, acceptable latency, usable from `ai_query` and as an MLflow judge.
- **What preflight saw (B3, 2026-10-30):** 9 chat endpoints on the workspace; no frontier-model endpoints exist at all. 7 of 9 returned valid JSON to a plain prompt and in OpenAI JSON mode: gpt-oss-120b (1.20 s), gpt-oss-20b (1.24 s), llama-4-maverick (1.17 s / 0.50 s), llama-3-3-70b (0.46 s), qwen3-next-80b (0.33 s), gemma-3-12b (0.68 s), llama-3-1-8b (4.93 s). qwen35-122b answers but its `content` is a list of reasoning parts (not plain text); deepseek-v4-flash is deprecated (HTTP 400).
- **Decision:** `databricks-gpt-oss-120b` as the primary model: the strongest reasoning model among those that work, 128k context, valid JSON both ways, ~1.2 s for a short reply, and confirmed in `ai_query` ("Hi there friend.") and as the judge model in `mlflow.genai.evaluate`. Fallback order: `databricks-llama-4-maverick`, then `databricks-meta-llama-3-3-70b-instruct` (fastest of the large models). The model name lives in one config constant so a swap is a one-line change, and the eval set (phase 06) can compare them.
- **Tradeoff:** gpt-oss is a reasoning model, so very short prompts can spend tokens thinking; cap `max_tokens` and keep temperature 0 for extraction. If daily fair-use limits bite, drop to llama-3-3-70b for the cheap steps (filter parsing, verify) and keep gpt-oss for synthesis.
- **Say it as:** "I tested every endpoint on the workspace with the same JSON prompt and picked the strongest one that passed, with a measured fallback."


## D13. Run the LangGraph agent inside the FastAPI app (not the Agent Bricks CLI)
- **Why:** the Agent Bricks CLI is Beta, deploys to a separate target (Agent Runtime), and its `doctor` command only inspects local files, so it can't confirm Free Edition support before we commit days to it. One app keeps deployment simple and uses one of the three app slots.
- **Alternative:** scaffold and deploy with the Agent Bricks CLI. This is the production path to mention in the demo.
- **Tradeoff:** less "Databricks-native" serving; same graph code either way.

## D14. Leakage control lives in the tools, not after the fact
- **Why:** every tool takes `as_of_fy` and `exclude_project_id`, so the backtest can't see the target project or anything evaluated after it. Filtering at the source is the only way to be sure nothing leaks into the context.
- **Alternative:** filter results after retrieval. Easy to get wrong, and leaked chunks can still affect ranking.

## D15. Report the first-draft citation pass rate, not the final one
- **Why:** verify removes failing claims, so the final answer always passes. The honest metrics are how often the first draft passed and how many findings were dropped.

## D16. Merge: lessons (completed projects) + implementation history (predecessor ISRs)
- **Why:** OpsChat already answers lessons questions for implementation units, so lessons alone overlap. Adding the predecessor's implementation history over time (when ratings changed and why) is something a design team needs and the public tools don't show together. The Nepal case (P176543 cancelled, P511767 approved in 2026 as its rework) is a real, checkable demo.
- **Alternatives:** lessons only (lower risk, weaker differentiation); ISR timeline as the whole project (ProjectLens; highest extraction risk with 5 days left).
- **Tradeoff:** about one extra day; ISR extraction is the riskiest piece, so it's scoped to about 8 to 10 projects and gated (D17).

## D17. ISR extraction is small, validated and gated
- **Why:** templates vary and automated extraction is unproven. A small schema (5 ratings plus date and sequence), validated against hand-verified reports and a self-consistency check, gives numbers we can defend.
- **Gate (Sunday night):** if extraction can't match the hand-verified reports on the main ratings, the history tab shows only hand-verified reference data, clearly labeled as such, and the README says why.
- **Status 2026-10-30 (run `03b_isr_history`, 53 documents, 43 ISRs):** the deterministic parser (D35) and the LLM method (gpt-oss-120b, JSON mode) each match **20 of 20** hand-entered values and pages on the 4 Nepal reference ISRs; the two methods agree on 205 of 205 values where both found one across all 43 ISRs; 0 invalid values. All 5 reference change events are reproduced, 37 change events in total. Self-consistency: 191 printed "previous" values checked, **3 disagreements**, all on P158364 (2020-05-14 and 2022-09-26: the ISR's printed Previous column differs from the prior ISR's Current), flagged not fixed. `ai_extract` did not run (field names must be identifiers; fixed for the next run). **Provisional pass**: the reference set is still unverified by Abhiyan (`verified_by` null) and has 4 records, so the gate is not closed until he confirms them and adds Samoa + 6 more (`eval/ISR_RESULTS.md`).
- **Status 2026-11-02:** 13 records (Samoa 3, Rani Jamara 4, Rural Water 2 added by an AI assistant from the PDF page images, each before reading the parser's output; `reference/VERIFY_CHECKLIST.md` lists what Abhiyan checks). Laptop: parser 65 of 65 values and pages. Two of the three self-consistency flags were a duplicate WDS filing of P158364 seq 5 compared with itself (now dropped, `drop_duplicate_filings`); the third is a real inconsistency between seq 10 and seq 11 and stays flagged. Notebook run of the same day (15:55 UTC, `eval/ISR_RESULTS.md`): parser, LLM and `ai_extract` each 65 of 65 values on the 13 records (parser and LLM 65 of 65 pages; `ai_extract` gives no pages); `ai_extract` agrees with the parser on 205 of 205 values over 43 ISRs and the LLM on 200 of 200 (one LLM call failed schema validation); 9 of 9 change events between the 7 consecutive reference pairs; 1 self-consistency flag. The parser stays primary (D35): deterministic, free and page-cited. **The gate still waits for Abhiyan's confirmation of the 13 records**; it closes as "passed on N verified records" once `verified_by` is set.

## D18. Change detection is deterministic code, not the LLM
- **Why:** "did the rating change" has an exact answer. Code is testable and can't hallucinate. The LLM only explains changes using cited passages.
- **Fixes over the other agent's prototype:** normalize values to enums before comparing; detect fields that appear or disappear (instead of ignoring them or reporting `None → X` as a rating change); cite the ratings-block page for overall ratings and the risk-table page for risk categories.

## D19. Every finding is labeled observed / documented / interpretation
- **Why:** a rating falling and then a restructuring doesn't prove why. Labeling keeps facts, stated reasons and the agent's synthesis apart, so a reader knows what to trust. Verify checks observed findings against the data exactly.

## D20. As-of dates on everything
- **Why:** asking "what was known when this project was designed" must not pull in later documents. Every chunk and observation has a date, and the tools filter at the source (extends D14 from fiscal years to dates).

## D21. Procurement lens: descriptive benchmarks, not predictions
- **Why:** the Z2one reference brief centers on procurement, and the public Contract Awards data (DS00005) joins cleanly on project ID. Showing how similar projects procured and how long it took to sign a first contract is useful at design time and checkable.
- **Method:** time-to-first-contract restricted to projects approved since FY2020 because the data starts then (left truncation). As-of aware. Competing-risks treatment in D25.
- **Not built:** tender-duration, amendment or re-bid prediction. The public data has no tender start dates, bid counts or re-bid flags linked to contracts. Designed in the proposal instead.
- **Say it as:** "I built what the data can honestly support, and designed the rest with the data it would need."

## D22. Write a technical proposal mapped to the reference brief
- **Confirmed:** the Z2one contact said the team expects both a working demo and a written proposal.
- **Why:** the reference brief asks for a proposal across four modules with a 100-point rubric. A proposal marking each part Built / Prototype / Proposed covers the whole rubric without pretending everything was built.

## D23. Shrink ISR history to 3 or 4 projects
- **Why:** makes room for the procurement lens and the proposal. Still at least 8 hand-checked ISRs for the accuracy measurement.

## D24. Point-in-time ratings (closes a leakage gap found in review)
- **Problem:** a 2019 document could be retrieved with an outcome rating IEG only assigned in 2023. Filtering documents by date isn't enough if their metadata comes from the future.
- **Fix:** chunks carry `rating_evaluation_fy`; every tool masks outcome fields to "unknown" when the rating was assigned on or after the as-of year. The same rule applies to project status and procurement data (only contracts signed before the as-of date). A test in phase 06 checks no backtest context contains a future rating.

## D25. Time-to-first-contract uses competing risks, not plain Kaplan-Meier (supersedes part of D21)
- **Problem (found in review):** a project closed or cancelled with no contract can never get one. Treating it as censored overstates how many projects eventually contract.
- **Fix:** three outcomes (signed; closed/cancelled with none; still active), Aalen-Johansen cumulative incidence, counts shown for each group. No benchmark by procurement method, since method is a contract attribute; show the method mix descriptively instead.

## D26. Take Global Practice from DS00053 by project ID; map old names only as a fallback
- **Problem (found in preflight):** the Bank renamed Global Practices. DS00053 (as of 28-Oct-2026) uses only the new names (Farming and Agribusiness, Digital & AI, Transport and Logistics, Social Policy, ...), while the lessons file mostly has the old ones (Agriculture and Food, Digital Development, Transport, Social Protection & Jobs, ...). Filtering by a GP string would silently drop most projects from one source.
- **Decision:** GP for every project comes from DS00053 (one row per project, current names). When DS00053 has no GP (4,521 rows, all evaluated before FY2015, plus 93 lesson projects not in DS00053), fall back to the lessons file's GP mapped through the old-to-new table in `docs/DATA_SOURCES.md`. The table was checked by joining on project ID (97 to 100% agreement per name).
- **Alternatives:** keep each source's own names and filter with a list of aliases (what `scripts/verify_apis.py` does for the one-off count; easy to miss a variant later); map everything by hand-written string rules (no single source of truth).
- **Tradeoff:** the agent shows current GP names, so a TTL searching "Agriculture and Food" needs the alias table in the query-understanding step too.
- **Say it as:** "I found the rename by checking the data, and I let the project ID decide instead of trusting the labels."


## D27. Frontend styling: CSS modules (no Tailwind)
- **Why:** the page has a dozen components, not a design system. CSS modules give scoped class names with zero build config beyond what Vite already does, and the styles stay readable as plain CSS Abhiyan can explain line by line (phase 07 teach-back).
- **Alternative:** Tailwind. Faster to iterate for someone who knows the utility names, but adds a dependency and a config, and turns markup into class soup that's hard to walk through in an interview.
- **Tradeoff:** more hand-written CSS for layout; acceptable at this size.

## D28. Hello-world app first (Step 0), real agent later
- **Why:** packaging, auth, SSE streaming through the Databricks Apps proxy and the frontend build path are the things most likely to break in a way that costs a day. Deploying a fake stream first (`src/app/main.py::fake_agent_events`) surfaces them on day one, and the SSE wire format (`step` events then one `result`) is fixed now so `useAgentRun` is written once.
- **Alternative:** build the agent first and deploy at the end. Leaves the riskiest integration for the last day.
- **Verified 2026-10-30:** five `step` events and the `result` arrived one by one in Brave through the Apps proxy (SSO sign-in by Abhiyan).

## D29. Phase 01 download rules (completion documents and history)
- **Newest document per type:** for each in-scope project keep one ICR and one ICR Review, the one with the latest `docdt`; a same-day tie goes to the larger WDS id (the later upload). Older copies are usually drafts or re-disclosures of the same report.
  - *Alternative:* keep every copy and let chunking dedupe. More text to embed and near-duplicate chunks in retrieval.
- **Batch the WDS lookups:** `proid` takes 40 project IDs joined with `^` in one call, so listing documents for 620 projects costs 16 calls instead of 620. Each document is filed under the project IDs it is tagged with.
- **Saved files are their own cache:** API JSON is cached in `data/cache/` keyed by URL, but document text and PDFs go straight to `data/raw/` and are skipped if the file exists. Storing 180 MB of text twice bought nothing.
- **Duplicate ISRs:** WDS held the Samoa ISR of 2025-02-20 twice (ids 34458272 and 34458273: identical text, PDFs of the same size and page count that differ only in bytes, probably metadata). `download_history.py` keeps the first id per (document type, date, sequence number) and logs the skip.
- **Projects API duplicates:** paging a live index at rows=500 returned 160 project IDs twice across page boundaries (22,729 reported, 22,569 unique). The first copy is kept and the count is in the manifest. *Nov 2:* a sorted listing showed the same paging also skipped 160 other ids, 60 of them IEG-rated: a known ingestion defect, not a harmless duplicate drop (`docs/DATA_NOTES.md`, Brief 2 step 4). Fix for the next download: reconcile the id set against a sorted listing and re-fetch the missing ids before loading bronze; no rebuild before Thursday.
- **Restructuring papers** are filed under docty `Project Paper` with "Restructuring" in the title; the history script keeps only those Project Papers.
- **Lessons file normalization** only renames columns to snake_case and writes fiscal years as integers; no cell content changes (`scripts/inspect_lessons.py`).

## D30. Lesson splitting: split only on enumerators that run in sequence
- **Problem:** the IEG lessons file has one row per evaluation with every lesson in one cell and no line breaks. Of 9,026 non-empty cells, 1,702 (recounted Nov 2 with `clean.split_lessons`; "about 1,770" was quoted before) enumerate lessons as "(1) ... (2) ...", "(i) ... (ii) ...", "1. ... 2. ...", "Lesson 1 ..." or bullets; the rest are prose paragraphs, often with sentences run together ("achieved.Using").
- **Decision:** `src/etl/clean.py::split_lessons` tries each marker pattern and accepts the first whose markers appear at least twice **in sequence** (1, 2, 3 or i, ii, iii) with every part at least 40 characters. Intro text before the first marker ("The ICR Review selected the following lessons:") is dropped unless it is 200+ characters. Anything else stays one lesson. Text is never edited. Result on the Oct 2 2026 file: 13,388 lessons from 9,026 cells (median 730 characters).
- **Alternatives:** split on sentences (destroys multi-sentence lessons and the run-together text has no reliable sentence boundaries); ask an LLM to split (9,000 calls, non-deterministic, and the backtest needs stable lesson IDs).
- **Tradeoff:** 7,324 cells (recounted Nov 2; 7,255 was quoted before) stay as one chunk each, some holding several lessons; retrieval still works at paragraph grain, and phase 03 chunking caps their size.

## D31. `successful` = outcome score >= 4 (Moderately Satisfactory or better)
- **Why:** IEG itself reports "satisfactory range" outcomes as MS or better; it is the line the Bank uses in its own scorecards, so the contrast in D7 matches how readers already think. `Not Rated` keeps a NULL score and NULL `successful` rather than being dropped.
- **Alternative:** Satisfactory or better (score >= 5). Stricter, but it would call 3,156 Moderately Satisfactory projects failures, which no TTL would accept. The threshold is one constant (`SUCCESS_THRESHOLD`), so the eval in phase 06 can test the other line.

## D32. Country handling and multi-country projects
- `silver_projects.country_iso2` is the first code in the Projects API's `countrycode` list and `is_multi_country` flags lists with more than one (none observed in the Oct 30 download: regional projects carry a single regional code and region "Africa" or "Other"). Ratings and lessons get `country_iso2` by joining `silver_projects` on project ID, not by matching country names (the names differ across files: "Viet Nam", "Somalia, Federal Republic of", "Taiwan, China").
- **Alternative:** a hand-written name-to-ISO table. More work and a new error source; the project ID is already a perfect key.

## D33. Two bronze tables beyond the ARCHITECTURE list
- `bronze_contracts` and `bronze_history_documents` follow the same pattern as the four listed bronze tables and feed `silver_contracts` and (phase 03b) `silver_isr_reports`. They are not yet in `docs/ARCHITECTURE.md` "Naming"; Abhiyan to confirm adding one line there.
- Ratings: DS00053 holds 12,641 rows for 12,640 project IDs; `silver_ratings` keeps the later `evaluation_fy` for the one duplicate.

## D34. What to index in phase 03 from the completion documents (ACCEPTED by Abhiyan, Oct 31 2026)
- **Status:** proposal below approved as written on Oct 31; the index is built from `gold_knowledge_chunks` (43,418 rows incl. 151 history chunks) with `03_index create_index=true`. Real counts after the build are in `docs/DATA_NOTES.md`.
- **Facts (Oct 30, measured on all 1,126 downloaded texts with `src/etl/chunking.py`):** ICRs run 177k to 624k characters (median about 226k); ICR Reviews 30k to 63k (median about 45k). **Corrected Nov 2 (the Oct 30 figures could not be reproduced; re-measured on `data/raw/documents/documents.jsonl`, field `chars`):** 539 ICR texts run 81k to 288k characters between the 10th and 90th percentile, median 207k, with one 15.95M-character outlier that is whitespace padding (document 18923059, one of the three that produced no chunks); 587 Review texts run 25k to 133k, median 55k. Sectioning works on both ICR templates (pre-2018 "3. Assessment of Outcomes", 2018+ "II. OUTCOME") and on the numbered ICR Review template; table-of-contents lines, data sheets and annexes are recognised and dropped. 536 of 539 ICRs and all 587 Reviews yield chunks; the 3 misses are a contents page without page numbers (2) and one text with no detectable headings.
- **Measured chunk counts at 300 to 500 tokens (about 4 characters per token):**

  | Source | What is kept | Chunks | Tokens |
  |---|---|---:|---:|
  | IEG lesson rows (D30) | one lesson = one chunk | 13,388 | 4.2M |
  | ICR Reviews (587) | all narrative sections: objectives, relevance, efficacy, efficiency, outcome, risk, Bank and borrower performance, M&E, other issues, lessons (not project data, ratings table, ICR-quality comments) | 19,996 | 7.4M |
  | ICRs (539) | key factors, risk to development outcome, Bank performance, M&E quality, lessons | 10,922 | 4.3M |
  | **Total before dedupe** | | **44,306** | **15.9M** |

  Left out on purpose: ICR "Outcome" sections (a pre-build estimate of about 10,100 chunks and 4.5M tokens over 539 ICRs, never measured because they were not chunked; mostly indicator-by-indicator discussion that the Review's efficacy section summarises), ICR context sections, all annexes, data sheets and results frameworks. Indexing every ICR in full would be roughly 40M tokens.
- **Built (Oct 30, `03_index` with `create_index=false`):** `gold_knowledge_chunks` holds **43,267 chunks** (13,388 lesson, 10,922 ICR, 18,957 Review after 1,039 Review "Lessons" chunks were dropped as duplicates of IEG rows), average 312 / 396 / 371 tokens, 0 duplicate IDs, Change Data Feed on. Nothing is embedded yet.
- **Proposal:** index the table above (about 44k chunks, 16M tokens to embed with `databricks-gte-large-en`), after deduping Review "Lessons" chunks against the IEG lesson rows (character-shingle containment >= 0.6). The notebook measures the real count first and stops if it is over 50,000 chunks. History documents (phase 03b) add a few hundred chunks.
- **Fallback if embedding is throttled or slow:** drop the ICR rows first (about 10,900 chunks), then shrink Reviews to outcome, risk, Bank performance and lessons (cut-list item 5). Each step is one constant (`ICR_KEEP`, `ICRR_KEEP`).
- **Why not full ICRs:** most of an ICR's length is results tables, annexes and borrower comments: numbers without narrative and poor retrieval targets. The narrative a TTL wants is in the sections kept above, and the Review covers the rest independently.

## D35. ISR ratings: deterministic text parser first (method C), LLM only as fallback
- **Found (Oct 30):** the WDS plain text of every ISR downloaded so far (Nepal 2022–2024, Samoa 2025–2026, two layouts) prints the ratings as table rows: label, then cells marked with the bullet glyph U+F06C or "--" when empty; the last cell is always the Current rating and the one before it the Previous. Form feeds separate pages, so the page number comes free.
- **Decision:** `src/history/isr_parser.py` reads the five ratings, previous values, pages, sequence number, archive date and ISR number with regular expressions. On the four hand-entered Nepal reference ISRs it matches **20 of 20** rating values and the pages. Where a row isn't found the field stays None and the LLM path (03b method B) fills it; nothing is guessed (D18). `ai_extract` / LLM extraction is still run on the reference set so the eval can compare all methods.
- **Why:** an exact answer deserves exact code; it can't hallucinate, costs nothing and is testable on fixtures. Older ISR templates (pre-2020) may not match, which the fallback covers and the eval will show.
- **Tradeoff:** one more code path to explain; in return the D17 gate rests on code, not on a model's mood.

## D36. Chunking and search settings (phase 03)
- **Section-first chunking:** text is cut at the headings the documents actually use (patterns written from the downloaded ICRs and Reviews (the counts 462 and 509 once quoted here have no run output behind them), two ICR templates plus the numbered Review template; D34 lists what is kept), then packed paragraph by paragraph to about 400 tokens, never over 500 unless one paragraph is longer (then it is split on sentences), with a one-sentence overlap. Never across a section, so every chunk carries a `section` label the agent can cite ("Key Factors", "Lessons").
  - *Alternative:* fixed 500-token windows. Simpler, but a window that straddles "Bank Performance" and "Lessons" is half about each, and the section label is lost.
- **Token estimate:** about 4 characters per token (no tokenizer dependency on the laptop); measured averages 312 (lessons), 396 (ICR), 371 (Review).
- **Dedupe rule:** a Review "Lessons" chunk is dropped when at least 60% of its 20-character shingles (letters and digits only, so the lessons file's run-together words still match) appear in the project's IEG lesson rows. 1,039 of 1,119 such chunks were dropped; the 80 kept carry text the IEG rows don't have.
- **Stable IDs:** `<source_type>:<doc_id>:<n>` and `lesson:<lesson_id>:0`, so re-runs produce the same IDs and the Delta Sync index updates in place.
- **Hybrid search, TRIGGERED sync:** keyword + embedding (country names, acronyms and sector terms match better lexically, D8); TRIGGERED because Free Edition allows one active pipeline per type and the table changes only when we re-run a notebook.

## D37. History projects: four, all with a Nepal or demo link (extends D23)
- `P176543` Digital Nepal Acceleration (demo case, cancelled) and `P181456` Samoa (active, newest template) as before, plus **`P143036` Nepal Rural Water Supply and Sanitation Improvement** (18 ISRs 2016–2021 in the older template, 4 restructuring papers, closed, rated MS) and **`P158364` Nepal Rani Jamara Kulariya Irrigation Phase 2** (18 ISRs 2018–2025, 4 restructuring papers, closed, rated S). Chosen from the in-scope projects with the most ISRs so the Nepal demo can show a Water predecessor's history next to the digital one; proposed by an AI assistant on Oct 30 for Abhiyan to confirm or swap.
- 53 history documents in total (43 ISRs, 9 restructuring papers, 1 cancellation note). The deterministic parser (D35) found all five ratings on 41 of 43 ISRs; the two misses (P143036, 2014-11-03 and 2019-10-31) fall to the LLM path.

## D38. Tool design: deterministic similarity scoring, sentinel leakage parameters (phase 04)
- **Similarity score (a starting point, to be tuned in phase 06):** same Global Practice is a hard filter; then +3 same country, +2 same region, +1 same instrument (IPF / DPF / PforR), +1 evaluated within 8 fiscal years of the as-of year. **Close match = score ≥ 3**, so "same country" alone qualifies, and "same region + same instrument" does too. The weights say what a TTL means by "a project like mine": the country's institutions matter most, then the region, then the financing form, then recency.
  - *Alternative:* ask the LLM to pick similar projects from a list. Not reproducible, not testable, and the backtest could not be trusted to have excluded the target.
- **Leakage parameters as sentinels:** UC SQL table functions take `as_of_fy INT` and `exclude_project_id STRING` in every function; `0` and `''` mean "no limit" because UC functions can't default to NULL cleanly. The Python wrappers (`src/agent/tools.py`) translate `None` to the sentinels, and the search wrapper adds `evaluation_fy < as_of_fy` and `project_id NOT exclude_project_id` to the AI Search filter. Point-in-time masking (D24) happens in the SQL function (`get_project`) and in `mask_outcome` for search hits.
- **Tool failures are values:** every wrapper returns `ToolResult(ok, rows, data, error)`; the graph routes on `ok` instead of catching exceptions in five places.
- **Benchmark re-derivation:** `rederive_outcomes` recomputes (days, event) from stored dates as of any date, so a contract signed after the as-of date counts as "not yet signed" (censored), and `cumulative_incidence` fits `lifelines.AalenJohansenFitter` with closing-without-contract as the competing event (D25); groups under 15 projects carry `small_sample = true`.

## D39. Agent thresholds, k values and prompt choices (phase 05)
- **Loop numbers (from ARCHITECTURE, now constants in `src/agent/nodes.py`):** relax once when fewer than 5 close matches (drop country only, keep region and GP); thin evidence when fewer than 2 distinct projects have passages; contrast only with at least 2 projects per side; synthesize at most twice; `recursion_limit = 12`.
- **k values:** 25 similar projects at most; 6 passages per side (12 total) for the main evidence; 6 history passages per related project. Enough for 4 to 8 findings in a 128k context without drowning the model; phase 06 can test 4/8/10.
- **Context window order in `synthesize`:** filters and as-of date, base rate, similar-projects table, procurement rows, related-project history (timeline, change events with IDs, passages), contrast flag, evidence blocks, the user's description last (as data), then the schema. Structured numbers first so the model anchors on them; evidence last so it is nearest to the answer; the description at the end inside delimiters so instruction-like text in it has no instructions after it to override.
- **Prompts are files with a version line** (`prompt_templates/*.md`, v1.0 on Oct 30), loaded by name; the version goes into `how_made` and the trace, so an eval result can be tied to the prompt that produced it.
- **JSON mode with the schema in the prompt, not structured-output enforcement:** the endpoint's `json_object` mode is what preflight confirmed on every model; Pydantic validates and one repair retry feeds the error back. Simpler than provider-specific schema modes and the same for the fallback models.
- **Verify drops, never rewrites:** after a failed second attempt the response keeps only findings whose citations verified and says how many were dropped (D15).

## D40. App design choices (phase 07)
- **Two-step flow:** `POST /api/understand` first, so the user sees and can edit the proposed filters, tick suggested predecessor projects and set the as-of date before the agent runs. The agent then runs with `filters_provided = true` and skips `understand`. A wrong country or Global Practice is the cheapest error to catch, and catching it before the run saves a 30-second wait.
- **Sync graph, async server:** LangGraph's `stream()` is synchronous; the FastAPI handler runs it in a worker thread and relays each event through an `asyncio.Queue`, so the SSE stream and the 15-second heartbeat keep flowing while the model thinks. A crash inside the graph becomes an `error` SSE event the hook turns into an error state.
- **`WB_AGENT_MODE`:** `real` builds the agent lazily on the first request (warehouse, index, model, filter values); `fake` keeps the Step 0 stream so the UI and tests work without a workspace.
- **Map deferred (cut-list item 3):** the similar-projects table and the country column carry the same information; the react-simple-maps map comes back only if time allows after eval.
- **Citable ids beyond chunks:** change events (`event:<project>:<n>`) and procurement rows (`bench:time_to_first_contract`, `proc:<project>`) are first-class citations, so `observed` findings about ratings and benchmarks open a drawer like any passage does.

## D41. Global Practice for the contract benchmark comes from sectors when IEG has not rated the project (Oct 31)
- **Found in the first live agent run (05_agent, Oct 31):** the time-to-first-contract benchmark was "unavailable" for Digital & AI / South Asia and Farming / Eastern and Southern Africa, and n = 1 for Farming / South Asia. Cause: `gold_time_to_first_contract` took its `global_practice` from the ratings data, and only IEG-rated projects have one there. The benchmark cohort is projects approved since FY2020, almost none of which are rated yet: 1,707 of about 1,950 rows had no GP, and no row at all was Water or Digital.
- **Decision:** `global_practice` on that table is now: the ratings GP when IEG has rated the project; otherwise the GP implied by the project's **dominant major sector** (`clean.SECTOR_TO_GP`), with a `global_practice_source` column saying which (`ratings` / `dominant_sector`). "Public Administration" is deliberately unmapped (it is Governance, Urban or Social depending on the project). Measured on projects IEG rated in FY2018+ (02 run, Oct 31 17:55 UTC): the dominant-sector label agrees with the ratings GP for 67% of mapped projects overall; Water precision 0.53 / recall 0.75 (189 rated, 270 mapped), Farming and Agribusiness 0.46 / 0.79 (204 / 354), Digital & AI 0.52 / 0.97 (30 / 56). Benchmark table after the change: 1,353 rows labelled from the dominant sector, 243 from ratings, 354 without a label (no sector shares or an unmapped sector such as Public Administration).
- **Why the dominant sector and not the first listed one (tried first, Oct 31):** the v2 API's `mjsector_namecode` list is not in share order (P158364, an irrigation project, lists Transportation first for a 19% roads component), and using the first mapped entry agreed with the ratings GP for only 51% of Water, 39% of Agriculture and 20% of ICT first-sector projects rated FY2018+. The v3 API's `major_sectors` field carries a percent per sector; `download_projects.py` now fetches it in a second pass (46 pages) and merges it by id, and `clean.dominant_major_sector` sums shares per major sector and takes the largest. Among single-sector projects rated FY2018+ the sector→GP link is Water 69 of 88, ICT 16 of 19, but Agriculture only 35 of 107 (56 are Environment, Natural Resources & the Blue Economy): a Farming benchmark cohort built from sectors will contain IEG-Environment projects, and the label says so.
- **Not changed:** `silver_projects.global_practice`, `gold_project_profile` and the filter values still use the ratings GP only, so similar-project search and base rates are unchanged (they are about rated projects by construction).
- **Alternatives:** benchmark on region only (loses the GP contrast the brief asks for); ask the model to guess a GP (not deterministic, not citable).
- **Tradeoff:** the mapping is coarse (an "Agriculture" project may be Environment in IEG's books), so benchmark rows are labelled by provenance and the UI's how-made panel can say so. Schema note: this adds one column to a gold table listed in ARCHITECTURE.md; flagged for Abhiyan rather than edited.

## D42. The verifier stays strict on derived numbers, and the eval reports the baseline's parity (Oct 31)
- **Found:** after two rounds of false-positive fixes (dates as digits; amounts in millions, thousands separators, unicode hyphens, one-decimal percentages, the bare "bench" citation), the first-draft pass rose from 6 to 7% to 24 to 31%. Of 15 remaining failures read in the traces, 12 were procurement findings quoting numbers the model computed from the rows (averages, differences, re-scaled totals) and 3 were real rating contradictions. On the backtest judge the search-only baseline scored 0.70 against the full agent's 0.63 on 30 cases.
- **Decision:** no further loosening. A number the model derived is not in the data; the retry prompt tells it to quote, and `observed` means quoted. The report prints both systems' anticipation as measured and explains the difference (filters narrow the evidence to the same practice and region; IEG's lessons for the five worst cases were thematic, not operational) rather than tuning the judge or the sets until the full agent wins.
- **Alternatives:** allow arithmetic over cited rows (would need the verifier to recompute every candidate expression); drop the practice filter at retrieval (would lose the outcome contrast and the benchmark link); score with a second judge model (none available on this workspace besides the gpt-oss and llama families; a llama-3-3-70b judge was the next experiment, done Nov 2 and recorded in D43).
- **Tradeoff:** a lower pass rate on the headline table in exchange for a number that means what it says. The proposal states the parity result in its summary.

## D43. Open search beside the balanced one, copy-exact outcome facts, and a fairer first-draft comparison (Nov 1)
- **Found:** in the Oct 31 eval the search-only baseline anticipated IEG lessons slightly better than the full agent (0.70 vs 0.63) and its first draft "passed" 93 to 100% of the time against the agent's 24 to 31%. Two causes were separable from the traces: the agent's retrieval is confined to the similar projects (same practice and region), so it never sees a lesson written for a project outside that set, while the baseline searches everything; and the baseline's pass rate only checked that citation ids existed, while the agent's checked rating words and quoted numbers too. In the deployed UI on Nov 1 both of Abhiyan's runs lost findings to misquoted ratings (a project's Bank-performance or ISR rating written as its IEG outcome).
- **Decision:** (1) `retrieve` runs an open search across all projects (k = 6, same leakage parameters) after the balanced one, tags those rows `retrieval="open"`, and keeps them out of the contrast and thin-evidence counts, which stay defined on comparables. (2) Synthesize prompt 1.1 adds an "IEG outcome facts" list the model must copy ratings from and states the no-derived-numbers rule in the first draft instead of only on retry. (3) The verifier attributes a rating word to the nearest project id within 120 characters (before, to every id in the window) and accepts a related project's own ISR ratings as facts; projects that appear only through evidence passages get their (already masked) passage outcome as the known outcome, so claims about them are checked too. (4) The eval judges the baseline's first draft with the same `verify_draft`, so the two pass rates mean the same thing.
- **Alternatives:** raise `EVIDENCE_PER_SIDE` instead of adding an open search (keeps the practice filter, which is the limitation); drop the balanced search and use the baseline's retrieval (loses the outcome contrast and the thin-evidence rule); auto-correct a misquoted rating in post-processing (would put words in the model's mouth; the facts list plus verification keeps the model accountable).
- **Tradeoff:** about 4 to 6 more passages per run (context grew from roughly 38k to 50k characters in the Nepal case) and a few seconds of latency, for broader lessons and fewer dropped findings. Local Nepal smoke before the eval: 7 findings, first draft passed, 4 open passages (all from the predecessor P176543, whose documents match a Nepal digital query best).
- **Measured (eval run 4, Nov 1 21:29 UTC, `eval/RESULTS.md`), see below; D44 collects the small constants the review found undocumented.**
- **Measured detail:** backtest anticipation full agent 0.73 (was 0.63) against the baseline's 0.60 (was 0.70 under the same judge; the baseline now uses prompt 1.1 and the facts list too); per case tie 20, full higher 7, baseline higher 3; by practice Water 12 vs 7, Farming 8 vs 8, Digital 2 vs 3. First-draft pass 57% on the backtest (was 31%) with 2% of findings dropped (was 9%); the baseline, now judged by the same verifier, 86% (its old 93% counted only citation existence). Of the 13 failing first drafts, 9 problems were invented citation ids (project ids or chunk ids not in the input), 7 were rating words, 2 were dates, and 0 were numbers (the string-row fix). Leakage 0, temporal 5 of 5 clean, no thin-evidence exits, mean 28.4 s against 13.1 s. Scope accuracy 90% because two understand calls got HTTP 429 while the deployed app was being tested during the run (the retry was added after); the design-set rerun with nothing else on the endpoint (run 5, 22:13 UTC) scored 100% scope, 70% all-three filters, 81% first-draft pass. Judge noise is visible: between run 2 and run 4, 23 backtest cases scored the same, 5 moved up, 2 down, so a 0.1 change on 30 cases is suggestive, not proof. **Second judge (Nov 2, `eval/rejudge.py`):** `llama-3-3-70b` on the same 60 findings sets gives full 0.77, baseline 0.77, 24 ties; exact agreement with the first judge 77%, weighted kappa 0.47. So the ranking the first judge produced is not robust to the choice of judge; the level is. Reported in `eval/RESULTS.md`, the README and the proposal as such.

## D44. Small constants the code decided and the log had not recorded (Nov 1, from the phase 05 to 07 review)
- **Rate-limit backoff:** `RATE_LIMIT_WAITS = (20, 40)` seconds in `src/agent/llm.py`. The workspace limit is per minute and shared by every caller, so two short waits cover a burst from one other caller; a third failure is reported, not retried, because a demo that waits longer than a minute has already failed.
- **Model call timeout:** `LLM_TIMEOUT_SECONDS = 120` per chat completion. Synthesize on a 60k-character context takes 10 to 30 s; two minutes is six times that. The AI Search client has no per-call timeout parameter; a hung search surfaces through the app's heartbeat and the user's Stop button, not through a deadline. An overall run deadline is not implemented.
- **Temperature 0, `max_tokens` 3000:** deterministic as far as the endpoint allows, so the eval compares prompts rather than sampling noise; 3000 tokens holds 12 findings with citations and notes.
- **`FALLBACK_MODELS`** (`databricks-llama-4-maverick`, `databricks-meta-llama-3-3-70b-instruct`) is a list, not a switch: D12 names the fallback, the code never changes model mid-run, and the eval has not been run on them. Switching is a config change (`WB_MODEL_ENDPOINT`) followed by an eval run.
- **Rating-word window:** a rating word is attributed to the nearest project id within 120 characters (`_RATING_WINDOW` in `src/agent/verify.py`), about one sentence. Wider windows re-create the two-projects-one-sentence false positive D43 removed; narrower ones miss "P1 ... was rated Satisfactory" with a parenthesis in between.
- **`normalize_citations`** repairs the bare "bench" citation into `bench:time_to_first_contract` because it was the model's most common slip in eval run 1 and has one unambiguous meaning; no other repair is made, and an unknown id still fails verification.
- **`filters_provided = bool(filters)`:** a request with every filter cleared re-runs `understand`. The UI requires a Global Practice before Run, so this path is reachable only through the API; documented rather than changed.
- **Evidence text is escaped** (`<` and `>` to entities) before it goes inside `<evidence>` tags, so a passage cannot close the tag or open a fake one; the prompt already says evidence is data and the verifier backstops citations.
- **Trace tags:** every agent trace carries `model`, `prompt.understand` and `prompt.synthesize` tags (`_tag_trace` in `src/agent/graph.py`), in addition to the same versions in `how_made`.
- **Found by the Nov 2 review of phases 01 to 04, decided in code and recorded here:** a contract signed before the project's approval date counts as day 0 of the time-to-first-contract clock (a data-entry order, not a negative duration); a project whose closing date has passed counts as closed when the status field is missing; the Aalen-Johansen fit floors durations at half a day so a same-day signing is an event, not a zero; an ISR's `report_date` (the archive date) is treated as the date the report became available; `get_project` takes an `as_of_fy` so the profile masks its outcome like every other tool; and the as-of boundary is "on or before the date" everywhere since Nov 2 (procurement used a strict "before" until then).
- **Also from that review, not changed:** `find_related_projects` returns a project's outcome for the suggestion list; the UI no longer prints it (the suggestion is made before the as-of date is chosen), and the agent itself never reads it. Zero commitments from the Projects API are shown as is (DATA_NOTES says so).

## D45. The coverage banner is written from the retrieval counts, never from the model's notes (Nov 2)
- **What:** when a contrast between successful and unsuccessful projects is not possible, `respond` states the counts as a caveat ("Thin contrast: ...") from
  `evidence_sides` (the balanced search's project counts per side, the same rule the synthesize prompt is given:
  at least 2 projects with passages on each side). The model's `notes` field is kept in the draft and never shown.
- **Why:** live on Nov 2 the banner read "the prompt explicitly states contrast_possible is false, so no contrast
  findings are provided": the model's own note, with an internal flag name, shown to the user as if it were the
  app's voice; and the same note contradicted the counts. The counts are measured; the note is prose.
- **Alternatives:** keep the note but strip jargon (fragile, and the contradiction stays); ask the model for a
  user-facing sentence (same problem, one prompt version later).
- **Tradeoff:** when the counts allow a contrast but the model still writes none, there is no banner; the findings
  simply have no success-factor group. The reverse also happens (Nov 2, live: 6 and 1, and the model still compared
  a procurement row against the one unsuccessful project), which is why the banner is a caveat about what such a
  comparison rests on rather than a statement that none was made.

## D46. A citation written as a bare project id is repaired when it can only mean one thing (Nov 2)
- **What:** `normalize_citations` maps a citation such as "P144140" to the one citable item of that project in the
  run's input (its procurement row, its single passage or its single change event). With two or more items for the
  project, or none, the id stays as written and fails verification as before.
- **Why:** 9 of the 13 failing first drafts in eval run 4 cited a project id instead of an item id, and the same
  slip cost a retry in a live run on Nov 2 ("citation 'P144140' is not in the evidence given" for a finding about
  that project's procurement row). The repair is deterministic and only fires when there is no choice to make.
- **Alternatives:** tell the model again in the prompt (a new prompt version and a full eval rerun for a slip the
  prompt already covers); accept the retry (a minute of latency for the user and a worse first-draft number).
- **Tradeoff:** a bare project id that meant "the project in general" now points at one item of it; the finding is
  then judged against that item by the same rules, so a wrong repair fails on content rather than on the id.
  **Measured (run 6, Nov 2):** backtest first-draft pass 19 of 30 against 17 in run 4, with 14 cases flipping either way and
  the untouched baseline falling from 26 to 18 the same day; so the repair is kept for the cases it fixes, and no speed-up
  is claimed from it (`eval/RESULTS.md`, "Latency by node and the retry").

## D47. Citation support: measured first, fixed in the prompt before anything is added to the live path (Nov 2; prompt rule measured and not shipped; support hand check done: level backed, per-finding labels half)
- **What was measured:** `eval/support_check.py` judges every run-4 backtest finding against the passages it cites with
  `llama-3-3-70b` (not the generator). Full agent, questions left out: 50% supported, 65% supported or partial; baseline
  63% and 71%. Weakest: success-factor findings (6 supported of 25) and design questions (which are not claims).
- **Why no live change yet:** the judge is strict by instruction and uncalibrated; `eval/support_hand_check.csv` (10
  findings) is for Abhiyan to score first. Abhiyan's rule for the day: no extra model call on the live path unless the
  numbers show a real problem. They may; the hand check decides.
- **Planned order if confirmed:** (1) synthesize prompt v1.2: a documented finding restates what the cited passage
  says and adds no cause, outcome or comparison the passage does not state; success factors cite the passage that
  states the practice and the outcome facts line for the rating, and say "associated with", not "drove"; (2) rerun
  the eval and this measurement; (3) only then a live support check (one more model call per run, about 10 s).
- **Alternatives:** add the judge to the verify loop now (latency and cost, on an uncalibrated judge); drop
  success-factor findings (loses the contrast, D7).
- **Outcome of step (1), Nov 2 evening:** `synthesize_v1_2.md` carries only the causal-wording rule (no new labels,
  schema, UI or architecture change). Measured with `eval/grounding_compare.py` on the 30 run-4 synthesize inputs frozen
  from the traces (`eval/freeze_inputs.py`, 25 of 30 byte-identical, copy on the Volume under `eval/frozen/`), both
  prompts twice, interleaved, retrieval and verify untouched; report `eval/GROUNDING.md`. Abhiyan's ship rule: deploy
  only if support improves in both repeats, anticipation stays within the run-to-run spread, the interpretation share
  stays reasonable, and he has scored `eval/support_hand_check.csv`. Result: unlabelled causal claims halved (17, 17 to
  8, 11); supported share 46%, 42% to 50%, 44%, a gain inside the 4-point gap between the two v1.1 repeats; gpt-oss
  anticipation 0.60, 0.67 to 0.52, 0.70; 3 of 30 cases lost to generator errors in one v1.2 repeat and first-draft pass
  16 of 30 in the other (v1.1: 20, 22). **Not shipped; v1.1 stays live; the file stays in the repo as the measured
  candidate.** The hand check (0 of 10 scored at the time of writing) can still change the reading of the judge, not of
  the comparison: the comparison's own noise is visible in the two v1.1 repeats. Whether v1.2's two empty responses
  were `finish_reason` "length" is unknown: the wrapper does not record the finish reason and a failed call keeps no
  token count; plausible for a reasoning model at `max_tokens` 3000, unproven (`eval/GROUNDING.md`).
- **Failure analysis (Nov 2, later; `eval/support_failures.py`, no new model calls):** questions and success factors
  out, 57% supported (full) against 77% (baseline); findings citing two or more projects 26% against 57% for one; 34 of
  the full agent's 104 failures quote a rating or row the judge never saw. The AI assistant's taxonomy of the 104 (not a
  measurement): 36 questions scored as claims, 28 unstated conclusions, 23 outcome attributions, 12 combined links, 5
  judge blind spot, 0 should-have-been-questions. Sheet `eval/support_failure_taxonomy.csv`, Abhiyan's
  `judge_disagreement` column empty. The next experiment, if the hand check confirms the judge, is on the
  success-factor type itself (what it asserts), not on wording; it goes in the proposal, not into the prompt before
  Thursday.
- **Hand check outcome (Nov 2, evening; `eval/merge_hand_checks.py --report --reveal`):** set 2 (8 full-agent findings
  citing one passage under 1,500 characters, seed 20261102) scored blind and separately by Abhiyan and a second reader,
  identical labels (4 supported, 3 partial, 1 unsupported); the judge has 4, 2, 2. Judge vs each reader: 4 of 8 exact,
  7 within one level, weighted kappa 0.23; set 1 (Abhiyan's quick pass, cut sheet) 5 of 10 exact, kappa 0.50. Reading:
  the judge's share is a level and stands; its per-finding labels are not reliable, so it does not go on the live path
  as a gate. No prompt or live change before Thursday; the success-factor experiment stays in the proposal. The
  `judge_disagreement` column of the taxonomy sheet is filled from the readings file for the 9 hand-checked findings in
  it. Set 2 says nothing about multi-passage findings (the filter), and n is 8.

## D48. Unity Catalog trace storage: set up, tried from the app, reverted (Nov 2; 1-hour box, then a 30-minute box)
- **What was done:** the workspace refuses schema-level trace locations ("use UC table prefix locations"), and refuses to
  link a location to an experiment that already holds traces. So a second experiment,
  `/Users/<your-email>/wb-lessons-app-traces` (id 1974738480414312), was created linked to the table
  prefix `workspace.wb_lessons.lessons_copilot_traces` (six tables: otel_spans, otel_logs, otel_metrics,
  otel_annotations, trace_metadata, trace_unified). A laptop call against it put its span in `..._otel_spans`
  (1 row, 1 trace), which is the mechanism the app needs: spans go through the tracking server, not the cloud
  storage upload that fails from inside the app.
- **What is not done:** the app's service principal needs CAN_EDIT on the new experiment; the coding assistant's classifier
  refuses every permission grant, so the command sits in `scripts/grant_app_sp.sh` (step 5) with the two follow-ups
  (point `WB_MLFLOW_EXPERIMENT` in `app.yaml` at the new experiment, redeploy, check one trace). The success criterion
  of the box, a deployed-app trace with spans, is therefore not met; the app is unchanged and still logs to the
  original experiment.
- **Reverted or kept:** the app config is untouched (nothing to revert there). The new experiment and the six empty
  tables are kept because the grant is the only step left; dropping them would only recreate this work after it.
  Abhiyan can drop them with `DROP TABLE workspace.wb_lessons.lessons_copilot_traces_*` if he prefers a clean schema.
- **The UI never links to an empty trace:** the How-made panel links to the experiment's traces page, not to a
  trace, and now says that app traces are recorded without span detail. The demo script keeps the notebook trace.
- **Second box (Nov 2, 16:38 to 17:08, after Abhiyan granted CAN_EDIT on experiment 1974738480414312):** `app.yaml`
  pointed at the new experiment, redeployed, one query run through `/api/ask`. The app did create a UC-style trace id
  (`trace:/workspace.wb_lessons.lessons_copilot_traces/50fc...`), but no span and no trace row landed. The app's log
  (`/logz/batch`) gives two causes: (1) `PERMISSION_DENIED ... to write to
  workspace.wb_lessons.lessons_copilot_traces_otel_annotations ... table permissions: SELECT, MODIFY`: the service
  principal needs MODIFY on the six trace tables, not only CAN_EDIT on the experiment; (2) before that, the span
  exporter itself failed: `mlflow.tracing.export.uc_table: Failed to log spans to the trace server: object of type
  '_io.BytesIO' has no len()`. The second one is not the app's environment: library versions in the app and on the
  laptop are the same (mlflow 3.17.2, databricks-sdk 0.158 vs 0.159 with no change in the request path, requests
  2.34.2, urllib3 2.8.0, protobuf 7.36.2), and a laptop test that wrote a 25-span trace to the same experiment hung on
  the flush and landed nothing, while the earlier 1-span laptop test had landed. So the multi-span upload through
  the UC exporter fails with this MLflow version, independent of the grant. **Reverted:** `app.yaml` back to
  `wb-lessons-experiment` (deployment `01f1d707...`, 16:53); the app records traces there as before, without spans.
  Nothing else changed; `requirements.txt` untouched. The experiment, the six tables and the CAN_EDIT grant stay.
- **If this is tried again (not before Thursday):** grant MODIFY on the six `lessons_copilot_traces_*` tables to the
  service principal (`scripts/grant_app_sp.sh`, step 6), reproduce the multi-span upload from the laptop first
  (`mlflow.start_span` with 25 children against the app-traces experiment; it must read back with 25 spans before the
  app is touched), and only then repeat the `app.yaml` change. If the laptop test still fails, the fix is an MLflow
  version, not a grant.

## D49. The ratings timeline is dated by the ISR's own header, documents by the catalogue (Nov 2)
- **What:** `silver_isr_observations.report_date` now takes the "Archived on" date the parser reads from the ISR
  header, falling back to the WDS catalogue date (`docdt`) only when no header date was read. `silver_isr_reports`
  and the history chunks keep the catalogue date as `doc_date`.
- **Why:** P176543 seq 2 is archived 24-Apr-2023 in the PDF and dated 2023-04-25 in the catalogue; the timeline and the
  temporal check used the table's catalogue date while the reference set and the change events used the header, so
  the same report carried two dates. The header is the Bank's own date for the ratings; the catalogue date is when
  the document was posted, which is the right cutoff for whether a passage could have been read.
- **Measured (03b rerun, Nov 2 15:0x UTC):** P176543 observations now 2022-09-21, 2023-04-24, 2023-08-28, 2024-03-05
  (seq 1 to 4); change events 2023-04-24 and 2023-08-28; the reference comparison unchanged (65 of 65 for all three
  methods, 9 of 9 events, 1 self-consistency flag). The temporal check's t1 line will read 2023-04-24 on the next eval
  run; runs 4 and 6 read 2023-04-25 and are left as produced.
- **Tradeoff:** a passage from that ISR is still dated 2023-04-25, so a query as of exactly 2023-04-24 would show the
  rating and not the passage. One day, at one boundary, documented here rather than papered over.

## D50. Tester feedback: export discoverability improved; reusable output and follow-up questions stay Proposed (Nov 2, late; numbered D50 because D49 is the ISR header-date decision)
- **Feedback (one tester, Nov 2; not a formal World Bank user validation):** the tester valued the
  successful-versus-unsuccessful comparison and the lessons, but asked what a project team could actually do with that
  information. They wanted reusable output, such as a summary or material to paste into a project document, and the
  ability to ask follow-up questions about the reports. Whether the tester had noticed the existing export button was
  never established (Abhiyan's brief of Nov 2, late, states this; an earlier reading in this file said "did not notice"
  and is withdrawn).
- **What was done:** export discoverability was improved by relocating the one export control from the foot of the
  page (under "Findings") into the Summary header, relabelled "Copy as draft PAD notes"
  (`frontend/src/components/CopyNotes.tsx`, rendered by `ExecutiveSummary`). The exported text is the same function as
  before (`findingsToMarkdown`), deterministic, from the existing result, no model call; two presentation fixes were
  added afterwards (below). Agent, retrieval, prompts, evaluation and architecture unchanged.
- **What this does not establish:** that the tester's broader concern is solved. The usefulness of the exported notes
  and report-specific questioning remain open product opportunities, listed as Proposed in the technical proposal
  (2.4): focused report actions, follow-up questions over the run's own evidence, section-level export, a checked draft
  PAD section, and "Evidence Library" as a possible name for a browsing section. Not built this week because the Bank's
  existing tools (OpsChat, Knowledge 360) already cover conversational retrieval over lessons and documents, this app's
  difference is the structured, outcome-aware, point-in-time comparison, and free-form Q&A would lean hardest on
  passage support, the weakest measured part (RESULTS, "Citation support").
- **Two honesty fixes to the export (Nov 2, later; deterministic, no generated text):** (a) the Sources list is
  deduplicated by chunk id, the stable identifier, so a chunk retrieved by two searches is listed once; every citation
  in every finding still resolves to a line, and distinct passages are never merged on text; (b) the copied notes open
  with a statement that the automated checks validate citation identifiers, the temporal boundary, and certain rating
  and numerical claims, and do not establish that each cited passage fully supports its finding, so the sources must be
  reviewed before use. The format and the finding wording are otherwise unchanged.
- **Baseline and after, both from the live app:** `docs/export_before.md` (before any change; trace
  `tr-6332ac3507fad983e73410ea79d1a72c`, 6 findings, 10 sources) and `docs/export_after.md` (the text the deployed page
  wrote to the clipboard in Brave after the change; the file records its run). Verification of the button move: 29
  frontend tests, production build, deployment `01f1d728a26b1377998e3cbbaa80db5f`, axe-core 4.10.2 0 violations in both
  themes, one live Nepal run (22 s). The two export fixes carry their own verification line in `docs/DATA_NOTES.md`. The summary's "9 distinct sources" counts the citation ids the findings use (passage and structured-row ids); the Sources list holds every retrieved passage with a URL, cited or not, one line per chunk id (`docs/DATA_NOTES.md`, Nov 3).
- **Alternatives:** build the export rework or follow-up questions now (ruled out: frozen agent, two-hour box, and the
  support judge is not fit to gate single findings); per-finding copy buttons (ruled out by the brief); leave as is.
- **Tradeoff:** the rule of no UI change until after Thursday is set aside for these small presentation changes on
  Abhiyan's instruction; nothing in the agent path moved.

## D51. Repository published on GitHub with a cleaned history; changes go through pull requests from now on (Dec 2)
- **What:** before the repo went public, every commit was rewritten. The author is the GitHub no-reply address. Personal
  study and application notes and the phase prompt files were removed from every commit. The personal email and the
  workspace host and org identifiers were replaced with placeholders (`<your-email>`, `<workspace>`, `<org-id>`). AI
  provenance labels in the eval and reference files were reworded to neutral terms and still mark AI-made rows as AI, not
  human. Commit dates, messages and the order of the 160 commits are unchanged. No number in any eval or reference file
  changed, and 192 tests pass. `v1-demo` points at the rewritten last commit. `main` is protected: pull requests only, no
  force pushes, no deletion.
- **Why:** a public repo shows its whole history, so deleting files in a new commit would not have hidden them.
- **Alternatives:** push the history as it was (exposes the email, private notes and workspace IDs); keep the repo private
  (nothing exposed, but nothing to link to); invent past feature branches and pull requests (rejected: the dates would
  show they were made after the fact).
- **Tradeoff:** commit hashes differ from the local originals, which are kept in a local bundle and branch that are never
  pushed. `app.yaml` and the job JSON now hold placeholders, so a redeploy would need the real values filled in locally.
