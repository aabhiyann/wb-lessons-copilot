# World Bank Lessons Copilot: technical proposal

*Evidence from past projects to inform new project design.*

Abhiyan Sainju, November 2026. Companion to the working demo (Databricks App `wb-lessons-copilot`). The code can be walked through in the demo.

Every component below carries one of three markers. **Built** means it runs today in the demo and has a measured number. **Prototype** means it runs with stated limits. **Proposed** means it is designed here and not built. Every number is copied from `eval/RESULTS.md`, `eval/ISR_RESULTS.md` or `docs/DATA_NOTES.md`; the source file is named next to it.

File paths and decision numbers (D1 to D50) refer to the project repository and its decision log, which can be shown on request.

## Summary

Lessons Copilot helps a team designing a new World Bank project learn from similar past projects. You describe the proposed project. It finds comparable completed projects, shows how IEG rated them, contrasts what the successful and unsuccessful ones did, adds the predecessor project's implementation history and how long similar projects took to sign a first contract, and links every finding to its source. It runs on Databricks Free Edition using World Bank open data.

The problem: evidence on what works sits in three places that don't connect: project and contract records (what happened), supervision reports (how it went), and completion evaluations and IEG lessons (why). This project joins them and puts an agent in front of them.

**What is built**

- A lakehouse over 22,569 projects, 12,641 IEG ratings, 13,388 IEG lessons, 296,096 contract awards and 1,126 completion documents, with a hybrid search index of 43,418 section-aware chunks.
- An agent with fixed steps and two bounded loops: it widens the search at most once and rewrites a failing draft at most once.
- Code checks on every answer: citations must exist, nothing may be dated after the chosen as-of date, and rating words and numbers must match the data.
- A predecessor-history view built from ISR ratings, and a time-to-first-contract benchmark that correctly handles projects closed without a contract.
- A React app on Databricks Apps that streams each step, and an evaluation suite.

**What the evaluation shows**

- No leakage: 0 violations in 30 backtests run as of the year before each project's IEG evaluation.
- On anticipating IEG's actual lessons, the agent and a plain-search baseline are about level: one judge model favors the agent, a second scores them equal.
- The checks stop invented citations and wrong rating words from reaching the user.
- The main limitation: by one judge, about half of the agent's passage-cited findings are fully supported by the passage they cite, fewer than plain search (63%). A small blind human check agrees with that overall level, though not finding by finding. A prompt fix was tested and not shipped because it did not improve this.
- ISR rating extraction matches all 65 values on a 13-report reference set; 0 of those reports have been confirmed against the PDFs by a person.

**What is proposed next**

- Predictive models for tender duration, amendments and re-bids, once procurement notice data is ingested.
- Follow-up questions and a draft PAD section, only once passage support is reliable.
- A weekly refresh job and a pilot with one Global Practice.

The sections below give the detail for each module, marked Built, Prototype or Proposed. Terms used throughout: IEG is the Bank's Independent Evaluation Group; an ICR is an Implementation Completion and Results report written at closing, and an ICR Review is IEG's assessment of it; an ISR is an Implementation Status and Results report written during implementation; a PAD is the Project Appraisal Document; a Global Practice is the Bank's sector grouping.

## Module 1: Ingestion pipeline and knowledge representation

### 1.1 Ingestion (Built)

Laptop scripts (`scripts/`) page the World Bank Projects API (v2, plus v3 for sector shares), the Finances One datasets for IEG ratings (DS00053) and contract awards (DS00005), and the Documents and Reports API for ICRs, ICR Reviews, ISRs, restructuring papers and cancellation notes. Each script is polite (0.6 s spacing, retries with backoff, on-disk cache keyed by URL) and writes a manifest with counts and failures. The files go to a Unity Catalog Volume; `notebooks/01_bronze.py` loads them as-is into bronze tables and checks row counts against the manifest; `notebooks/02_silver_gold.py` cleans, types and joins them into silver and gold tables (`docs/ARCHITECTURE.md`, "Layers").

Measured (`docs/DATA_NOTES.md`): 22,569 projects of the 22,729 the v2 API lists (a known ingestion defect: paging the live index in default order repeated 160 ids and skipped 160 others, 60 of them IEG-rated, so the comparables for queries in those practices and regions are incomplete; found by a sorted listing on November 2, not rebuilt before the demo), 12,641 ratings, 13,388 lessons split from 9,026 spreadsheet cells, 296,096 contracts, 1,126 documents with text (114 failures: 76 projects with no document, 38 texts refused by the server, all with a PDF fallback URL). Join coverage: 99.5% of rated projects found in the projects table; 97.7% of in-scope rated projects have at least one completion document.

Scheduled ingestion (Proposed). Preflight showed serverless notebooks reach the four World Bank hosts (`docs/DECISIONS.md`, D3), so the same scripts can run as a Lakeflow Job on a weekly schedule with no network change: new documents since the last manifest, new contract rows by signing date, and ratings deltas. The one exception is the IEG lessons spreadsheet, which sits behind a Cloudflare page and stays a manual download. Proposed fix for the paging defect: after every download, reconcile the id set against a sorted listing of the same endpoint (`srt=id&order=asc`) and re-fetch the missing ids before the bronze load; the manifest records both counts and the job fails if they differ.

### 1.2 Entity-relationship schema (Built, with one Proposed table)

```mermaid
erDiagram
    PROJECT ||--o| RATING : "IEG evaluates (latest)"
    PROJECT ||--o{ LESSON : "IEG lesson rows"
    PROJECT ||--o{ DOCUMENT : "ICR, ICR Review, ISR, restructuring, NCO"
    DOCUMENT ||--o{ CHUNK : "section-aware"
    LESSON ||--|| CHUNK : "one lesson, one chunk"
    DOCUMENT ||--o{ ISR_OBSERVATION : "five ratings per ISR"
    PROJECT ||--o{ CHANGE_EVENT : "from consecutive ISRs"
    PROJECT ||--o{ CONTRACT : "Major Contract Awards"
    PROJECT ||--o| TTFC : "time to first contract"
    DOCUMENT }o--o{ PROJECT : "document_projects (Proposed)"

    PROJECT { string project_id PK  string global_practice  string region  string country_iso2  string instrument  date board_approval_date  date closing_date  string dominant_major_sector }
    RATING { string project_id FK  string outcome  int outcome_score  bool successful  int evaluation_fy  string global_practice }
    LESSON { string lesson_id PK  string project_id FK  text text  int evaluation_fy  string global_practice_source }
    DOCUMENT { string doc_id PK  string project_id FK  string doc_type  date doc_date  int doc_fy  string pdf_url  text text }
    CHUNK { string chunk_id PK  string doc_id FK  string project_id FK  string source_type  string section  text text  int n_tokens  int evaluation_fy  date doc_date }
    ISR_OBSERVATION { string doc_id FK  string field  string value_norm  string previous_value  int page  string method }
    CHANGE_EVENT { string event_id PK  string project_id FK  string field  string previous_value  string current_value  date previous_date  date current_date  string direction }
    CONTRACT { string wb_contract_number PK  string project_id FK  date signing_date  string procurement_category  string procurement_method  string review_type  double amount_usd  string supplier_country_code }
    TTFC { string project_id FK  date approval_date  date first_signing_date  int days  int event_type  string global_practice  string global_practice_source }
```

Keys that reconcile the sources (Built): the project ID is on every record from every source; dates are typed so every join can be made as of a date; the Global Practice comes from the IEG ratings file by project ID, with the lessons file's older names mapped only as a fallback (D26) and, for projects IEG has not rated, from the project's dominant major sector (D41, with a provenance column). Countries are ISO2 with a multi-country flag.

`document_projects` (Proposed): a document can cover several projects (a regional ICR, a joint evaluation; two Nepal projects share one IEG lesson text today). Today each document row carries one project ID from the API's `proid` field. A link table (document ID, project ID, role: primary or covered) would let one ICR cite into several projects' records without duplicating text. It needs the API's full project list per document, which the download already receives but does not keep.

### 1.3 Linking a contract row to an ICR lesson

Three links, in order of confidence:

1. **By project ID (Built).** Every contract and every lesson carry the project ID, so the agent's procurement rows (`proc:P######`) and the project's lessons and report passages sit side by side in the same context window, and both are citable.
2. **By section and theme (Prototype).** Chunks carry a `section` label (for ICRs: key factors, risk to development outcome, Bank performance, M&E quality, lessons; for Reviews, eleven narrative sections). A procurement-related lesson is found today by hybrid search with the procurement vocabulary of the description, not by a tagged link. Proposed: a `theme` column on chunks (procurement, safeguards, financial management, M&E, institutional) assigned by `ai_classify` at index time, and a contract-to-lesson edge for lessons tagged procurement in the same project.
3. **By time proximity (Proposed).** Join a contract's signing date to the ISR covering that period (`report_date` within six months after signing), so a procurement delay named in an ISR text can be tied to the specific award that followed it. The ISR timeline and signing dates both exist; the join is not written.

### 1.4 Parsing, chunking and embedding for 100+ page reports (Built, with a stated gap)

Measured on all 1,126 texts (`docs/DECISIONS.md`, D34, re-measured Nov 2): the 539 ICR texts run 81k to 288k characters between the 10th and 90th percentiles (median 207k, one padded outlier of 16M), the 587 ICR Reviews 25k to 133k (median 55k). The chunker (`src/etl/chunking.py`) is section-first: heading patterns written from 462 ICRs and 509 Reviews recognise two ICR templates (pre-2018 numbered sections, 2018+ roman numerals) and the numbered Review template, drop tables of contents, data sheets and annexes, and cut text at section boundaries. Inside a section, paragraphs are packed to about 400 tokens, never over 500 unless a single paragraph is longer (then split on sentences), with a one-sentence overlap. Every chunk carries project ID, source type, section, document date, evaluation fiscal year, Global Practice, region, country and outcome fields, so retrieval can filter and the verifier can check dates. Review "Lessons" chunks that repeat the project's IEG lesson rows are dropped by character-shingle containment (1,039 dropped).

What is kept and why (D34): all narrative sections of the Reviews; for ICRs only the five sections a designer reads (key factors, risk, Bank performance, M&E quality, lessons). ICR outcome sections (about 10,100 chunks of indicator-by-indicator discussion) and all annexes are left out on purpose. Result: 43,418 chunks, 15.5M tokens, embedded with `databricks-gte-large-en` into one Delta Sync hybrid index. The initial sync took about 12 hours on Free Edition at 60 to 75 rows a minute (`docs/DATA_NOTES.md`).

Tables and annexes (Proposed). Today's input is the Documents API's plain text, which flattens tables. For the 38 documents whose text was refused and for results frameworks and procurement annexes, `ai_parse_document` on the PDF would return layout-aware blocks with page numbers; tables would be stored as rows in a `document_tables` table (document, page, caption, cells as JSON) and summarised into one chunk each for retrieval, with the row data citable by page. This is the single biggest gap for procurement questions, because procurement plans and contract lists in ICR annexes are tables.

## Module 2: Predictive and prescriptive engines

### 2.1 Time-to-first-contract benchmark (Built)

Question answered: for projects like the one being designed, how long after Board approval was the first contract signed, and how often was none signed at all?

Method (`src/etl/clean.py::time_to_first_contract`, `src/agent/tools.py::cumulative_incidence`): for every project approved on or after July 1, 2019 (the contract dataset starts in FY2020, so earlier approvals are left-truncated and excluded), the outcome is one of three: first contract signed (event 1, days from approval), closed or cancelled with no contract (event 2, a competing risk, not a censoring), or still active with no contract (censored at today or at the as-of date). The share signed by 6, 12 and 18 months is the Aalen-Johansen cumulative incidence (`lifelines`), which treats closure without a contract correctly: a naive Kaplan-Meier would overstate the signing share by censoring those projects. Groups with fewer than 15 projects are flagged small-sample. The whole computation is re-derived as of any date, so a backtest run as of 2021 sees only what was known then.

Measured (`docs/DATA_NOTES.md`): 1,078 projects signed, 396 closed without a contract, 476 still waiting (Oct 31 run; the Oct 30 run counted 395 and 477 before the D41 rerun). Cohorts for the demo: Water / South Asia 28 projects; Farming / Eastern and Southern Africa 33 (33% signed by 6 months, 58% by 12, 61% by 18); Farming / South Asia 20 (60%, 70%, 75%); Digital & AI / South Asia 5 (small sample). Because almost none of these recent projects are IEG-rated yet, their Global Practice label comes from the dominant major sector, and the benchmark says so in its coverage note; the label agrees with IEG's practice for 67% of projects rated FY2018+ (Water 53% precision and 75% recall, Farming 46% and 79%, Digital 52% and 97%; D41).

Procurement profile per precedent project (Built): contract count, total and median amount, prior-review share, category and method mix, first and last signing dates, supplier countries, each a citable row.

### 2.2 Predictive models for tender duration, amendments and re-bids (Proposed)

Not built, by choice: the public contract awards dataset records the award, not the tender. Without notice dates there is no duration to predict, and a model fitted to award dates alone would predict the wrong thing with false confidence.

Data needed and where part of it exists:
- Procurement notices (General Procurement Notices, Specific Procurement Notices, Requests for Expressions of Interest) with publication date, method, category, estimated value and bid deadline: the World Bank procurement notices feed (public, partial history).
- Contract award summaries with award date, number of bids received and evaluated price range: the notices feed carries some of this for prior-review contracts.
- Amendments and re-bids: the STEP system records these; publicly only a subset appears as re-advertised notices. The model would start with what is public and state the coverage.
- Project context already in the lakehouse: Global Practice, region, country, instrument, commitment, approval year, implementing agency, ISR ratings over time.
- Governance context: CPIA cluster scores and WGI (regulatory quality, rule of law, control of corruption) by country-year, joined on the notice year.

Targets: (a) days from notice publication to contract signing (duration); (b) whether a contract is amended within 12 months (binary); (c) whether a package is re-advertised (binary).

Model choices:
- Duration: a survival model, because many tenders are open at the data cut (censored) and some are cancelled (competing event). A Cox model with stratification by category gives interpretable hazard ratios for method, review type, size and governance scores; a gradient-boosted survival model (for example `scikit-survival`'s GBM) is the accuracy option, compared against Cox on the same folds.
- Amendment and re-bid: calibrated gradient-boosted classifiers (LightGBM with isotonic calibration), with monotone constraints where domain knowledge is firm (larger contracts are not less likely to be amended).
- Features: method, category, review type, estimated and awarded value (log), sector, region, country governance scores, implementing agency's own history (prior tenders, prior re-bids, prior average duration), project age at notice, latest ISR implementation-progress rating at notice date (point-in-time), number of bids.

Validation: time-based split (train on notices before a cut date, test after), never random; calibration curves and Brier score for the classifiers, concordance and calibration of predicted medians for durations; a leakage audit confirming no feature is dated after the notice (the same rule the agent already enforces for documents, D14 and D24). Baselines to beat: category-and-region medians.

Presentation: a range with its uncertainty ("comparable packages took 4 to 9 months; half were signed within 6") next to the precedent rows that produced it, never a single risk score on its own. Every number shown is an `observed` finding and goes through the same verifier as today.

### 2.3 Agentic retrieval workflow (Built)

A fixed LangGraph graph (`src/agent/graph.py`, `nodes.py`) with eight steps and two bounded loops (D39): understand (one JSON-mode model call that proposes Global Practice, region, country and instrument, normalised against the real filter values), find similar (SQL function scoring rated projects on practice, region, country, instrument, size and recency; if fewer than 5 close matches, relax once by dropping the country), procurement (benchmark and precedent profiles for the similar projects), retrieve (hybrid search over the index with metadata filters, balanced so that evidence comes from both successful and unsuccessful projects when both exist, plus an open search across all projects whose passages are tagged as such and kept out of the contrast; D43), history (ISR timeline, change events and passages for named predecessor projects, as of the date), synthesize (one model call over a context assembled in a fixed order: structured numbers first, evidence last, the user's description inside delimiters as data), verify (deterministic checks, below; one retry with the problems fed back), respond (drop what still fails, set the coverage state).

Measured on six live examples (`docs/DATA_NOTES.md`, phase 05): 26 to 52 seconds per run on `databricks-gpt-oss-120b`, 5 to 12 findings kept, out-of-scope prompts refused in under 4 seconds. Evaluation (`eval/RESULTS.md`, run 4): mean 28.4 s per backtest run (baseline 13.1 s); 7.7 findings kept on average; anticipation 0.73 (run 4) and 0.63 (run 6) against the baseline's 0.60 in both under the first judge, with the full agent ahead in run 4 on Water (12 vs 7 summed over 15 cases), level on Farming (8 vs 8 over 12) and behind on Digital (2 vs 3 over 3); under a second judge model both score 0.77 with 24 ties, so the ranking is judge-dependent and the level is not.

### 2.4 Output the design team can use (Built: one export; Proposed: report actions, follow-up questions, section-level export)

A tester's feedback (Nov 2, one person, not a formal user validation): they valued the successful-versus-unsuccessful comparison and the lessons, but asked what a project team could actually do with that information. They wanted reusable output, such as a summary or material to paste into a project document, and the ability to ask follow-up questions about the reports. Whether they had noticed the existing export button was never established (D50).

**Built.** One deterministic export, "Copy as draft PAD notes", moved into the Summary header after the feedback: the findings as Markdown, grouped as on screen, each with its observed / documented / interpretation label and its citations, a provenance header (filters, as-of date, counts), a deduplicated source list, and an opening statement that the automated checks cover citation identifiers, the temporal boundary and certain rating and numerical claims but not whether each passage fully supports its finding (`frontend/src/export.ts`; live examples in `docs/export_before.md` and `docs/export_after.md`). No model call. Moving the button improves discoverability; it does not establish that the output is what a team needs.

**Proposed, not built**, in the order they would be tried:

- **Focused report actions**, three, on a finding or a source: summarize the selected report's documented lessons; ask a question answered from that report only (source-scoped, with the answer refusing anything the report does not say); copy a finding into design notes with its source and its observed / documented / interpretation label.
- **Follow-up questions about the current analysis**, restricted to the evidence retrieved for that run and its as-of date, with citations required, the existing deterministic checks (ids, dates, rating words, numbers), a semantic-support check on the answer, and an explicit "the evidence retrieved for this run does not say" when it does not.
- **Section-level export and a more usable, evidence-backed draft PAD section.** Each section of the answer copied on its own, with numbered references that resolve to document title, project ID, date, page and link; and a short brief in PAD language written by the model only from findings that passed the citation checks, every sentence tied to a finding, passed through the citation-support check before it is shown, failing sentences dropped and said so.
- **"Evidence Library"**, a possible name for a future section where users browse the underlying reports, lessons and sources. A name for one section, not a renaming of the application.

**Why these are not built now.** The Bank's existing tools, OpsChat and Knowledge 360 among them, already address overlapping conversational retrieval over lessons and documents; Lessons Copilot differentiates itself through structured, outcome-aware, point-in-time comparison of projects, and that is what the week was spent making dependable. Free-form report Q&A would also lean hardest on passage support, the weakest measured part: by one judge about half of the full agent's passage-cited findings are fully supported, and a two-reader hand check agrees with that judge on only half of the individual labels (Module 3, Limitations), so a gate built on it today would be a gate on a coin toss. The order above is deliberate: deterministic output first, because it adds nothing the verifier has not checked; model-written text only once the support check is trustworthy.

## Module 3: Guardrails, faithfulness and source attribution

### 3.1 Validation layers (Built)

1. **Every finding cites, and every citation must exist** in the evidence the model was given: a chunk ID, a change-event ID or a procurement-row ID (`src/agent/verify.py`). Unknown IDs fail the finding.
2. **Nothing cited may be dated after the as-of date**, and every retrieval, SQL function and benchmark is filtered at the source by evaluation year and document date (D14), with outcome ratings masked when the evaluation postdates the as-of year (D24). The backtest measures this: 0 leakage violations and 0 target leaks in 30 runs; 0 citations after the as-of date in the 5 temporal cases (`eval/RESULTS.md`).
3. **Three labels on every finding** (D19): `observed` (a number or rating from the data; the verifier checks that every number and rating word in the text exists in the data, accepting percentages, rounded forms, amounts in millions and whole dates), `documented` (a claim with a passage behind it) and `interpretation` (the agent's reading, shown as such). A rating word is read as a claim about the nearest project ID within a sentence and checked against that project's outcome as known at the as-of date; a related project's own ISR ratings are accepted as facts; and the prompt hands the model a copy-exact list of outcomes to quote from (D43).
4. **Coverage state** on every answer: supported, incomplete (something was dropped or the search had to relax) or unavailable, plus a thin-evidence exit when fewer than two projects have evidence.
5. **Retrieved text is data.** The description and every passage are placed inside delimiters after the instructions, with angle brackets in passage text escaped so a passage cannot close or open an evidence tag; nothing in a document can change the schema or the checks. JSON output is validated by Pydantic with one repair retry.
6. **Trace per run** (MLflow 3): every retrieval, model call and verifier result, with the model and prompt versions as tags, so any answer can be audited. Complete for notebook and laptop runs; the deployed app creates the trace record but its spans are not stored, because the app cannot reach the workspace storage host the exporter uses (`docs/DATA_NOTES.md`); Unity Catalog trace storage is the proposed fix.

These layers check that a citation exists, that nothing cited postdates the as-of date, and that rating words and numbers are in the data. They do not check that a cited passage supports the prose; that is measured separately (about 50% of passage-cited findings fully supported by one judge model; a blind two-reader hand check of 8 of its labels gives the same share and agrees with it on half the individual labels; Limitations). The eval reports (D15) the first-draft pass rate, not the rate after retries, and the share of findings dropped. First run numbers and what they taught are in `docs/DATA_NOTES.md` (phase 06). Run 2 (October 31): first-draft pass 24% on the design set and 31% on the backtest, 9% of findings dropped; of 15 failing first drafts read in the traces, 12 quoted a number not present in the rows and 3 gave a project a rating word that contradicted the data. Most of the 12 turned out to be the verifier's fault: procurement rows arrive from the warehouse with every value as a string, and the verifier only read numeric types, so no number copied from a precedent could pass (D43). Run 4 (November 1, after D43): first-draft pass 57% on the backtest with 2% of findings dropped, and 81% on the clean design-set rerun (run 5); of the 13 failing backtest drafts, 9 problems were citation ids not in the input (the model citing a project id or inventing a chunk id), 7 were rating words, 2 were dates and 0 were numbers. The baseline is judged by the same verifier since run 4 (86%); its earlier 93 to 100% counted only citation existence.

### 3.2 Resolving conflicting evidence (Prototype, with Proposed labelling)

The same project can carry several ratings for the same thing: an ISR's self-assessed implementation progress at a date, the ICR's self-rating at closing, IEG's validated outcome rating in the Review. They legitimately differ: ISRs are early and self-reported, the ICR is the team's own retrospective, IEG's is independent and last.

Rule (Built for ratings, Proposed as a label): for "what is this project's outcome," the agent uses IEG's validated rating (the ratings dataset) and never an ICR's or ISR's self-rating; for "how did implementation go," it shows the ISR timeline with dates and page numbers and the change events between consecutive reports, so a Satisfactory ICR after a year of Unsatisfactory ISRs appears as exactly that sequence. The verifier rejects a finding that gives a project a rating word that contradicts the data.

Proposed: a `conflicting` label, assigned deterministically when sources disagree by more than one step on the six-point scale within the same period (ICR self-rating vs IEG, or ICR vs the last two ISRs), shown as "sources disagree: ISR Aug 2023 Unsatisfactory (p. 3); ICR Satisfactory; IEG Moderately Unsatisfactory", with the preference order IEG validation, then ICR, then latest ISR, then earlier ISRs. The disagreement is never hidden; the preferred value is only the default for aggregates.

ISR extraction agreement (Built; the D17 accuracy gate is open: the 13 reference records were read from the PDF pages by two AI assistants, each before seeing the parser's output, and are not yet confirmed by a person; the parser's rating rule was tuned on the first four and its page rule on one of the other nine): a deterministic parser reads the five ratings from the plain text of each ISR (the layout prints rating rows with bullet glyphs; the last cell is current, the previous cell is the prior rating) and an LLM path fills gaps. On the 13-record set (run of November 2, `eval/ISR_RESULTS.md`): parser 65 of 65 values and 65 of 65 page numbers, LLM 65 of 65 values, parser-LLM agreement 205 of 205 values over 43 ISRs, 9 of 9 change events between consecutive reference reports reproduced, 1 self-consistency disagreement, which is the Bank's own reports disagreeing (the September 2022 ISR of one project prints a previous risk rating its March 2022 ISR did not give; two earlier flags were a duplicate filing of one ISR in the catalogue, now dropped). Confirmation of the 13 records against the PDFs by a person is not yet done; the gate stays open until it is.

## Results in detail

The figures behind the summary, as recorded in the evaluation files.

What was built (October 30 to November 3, 2026): a medallion lakehouse over 22,569 projects, 12,641 IEG ratings, 13,388 IEG lessons, 296,096 contract awards and 1,126 completion documents for three Global Practices (Water, Farming and Agribusiness, Digital & AI; `docs/DATA_NOTES.md`); a hybrid AI Search index of 43,418 section-aware chunks; four SQL tools over Unity Catalog; an ISR rating extractor that matched 65 of 65 values on a 13-report reference set entered by two AI assistants from the PDF pages (0 of the 13 reports yet confirmed by a person) and feeds a deterministic change detector; a time-to-first-contract benchmark with competing risks; a LangGraph agent with a deterministic citation verifier and point-in-time masking; a React app streaming the agent's steps; and an evaluation suite (20 design queries, a 30-case leakage-free backtest with an LLM judge, 5 temporal cases, an ablation baseline).

Headline evaluation numbers (`eval/RESULTS.md`, run of November 1, 21:29 UTC, after the D43 changes): anticipation of the real IEG lessons 0.73 on a 0 to 2 scale for the full agent against 0.60 for the search-only baseline on 30 backtest cases (tie in 20, full agent higher in 7, baseline higher in 3; run 6 of November 2, after the citation repair, gives 0.63 against the same 0.60, and the second judge scores a tie); first-draft pass of the citation checks (ids, dates, rating words, numbers) 57% on the backtest with 2% of findings dropped after the retry, against the baseline's 86% under the same verifier (the baseline is never retried or pruned, so its failures stay in its answer); 0 leakage violations and 0 target leaks in 30 backtest runs; 0 citations after the as-of date and 0 forbidden later-event terms in 5 temporal cases; scope accuracy 20 of 20 design queries on the design-set rerun (baseline 85%; the first pass of the same day scored 18 of 20 because two understand calls hit the model endpoint's per-minute limit while the deployed app was being tested); all three filters right in 14 of 20 (Global Practice 16, region 19, country 19), with the expected values under review. The first eval (October 31) had the baseline ahead on anticipation, 0.70 to 0.63; what changed is recorded in D43 and both runs are kept, because on 30 cases judged by a model a 0.1 move is suggestive rather than proof. A second judge (`llama-3-3-70b`, same findings, same prompt) scores both systems at 0.77 with 24 ties in 30, so the anticipation metric is reported as a level both systems reach, not as a ranking between them; the two judges agree exactly on 77% of the 60 judgements (weighted kappa 0.47). ISR extraction: parser 65 of 65 values and 65 of 65 page numbers, LLM 65 of 65 values, on the 13-report reference set; parser-LLM agreement 205 of 205 across 43 ISRs (`eval/ISR_RESULTS.md`).

## Module 4: Continuous learning and rollout

### 4.1 Updates (Prototype)

What runs today: the download scripts are idempotent and cached; bronze and silver/gold notebooks rebuild from the Volume in minutes; the chunk table keeps history rows across rebuilds; the AI Search index is Delta Sync with Change Data Feed, so appended chunks are embedded incrementally and a sync is triggered from the notebook; change events are recomputed from the ISR table on every history run.

Proposed: one Lakeflow Job with three tasks on a weekly schedule: (1) pull new documents, contracts and ratings since the last manifest; (2) rebuild silver and gold, append new chunks only (never overwrite the chunk table, which would re-embed everything), run the ISR parser on new ISRs and recompute change events; (3) trigger the index sync and run the eval smoke set, failing the job if the smoke set regresses.

### 4.2 Quality loop (Prototype)

The eval suite (`notebooks/06_eval.py`) is the regression gate: any change to a prompt, the model endpoint, the chunker or the verifier is run against the design set, the backtest and the temporal set first, and the results file is kept next to the previous one. Each result row carries its MLflow trace ID. Proposed additions: a thumbs-up/down with a free-text reason on every finding in the app, written to a `feedback` table with the trace ID; a weekly review that turns disagreements into new design queries or backtest cases; and a judge-human agreement check on 10 fresh cases each month (the first 10 are in `eval/hand_check.csv`).

**Next experiment, written here rather than shipped (Proposed; D47).** The support measurement and its hand check put the weak spot in what success-factor findings assert: a practice tied to a rating the passage never states. The experiment changes the type, not the wording: a success factor becomes two linked statements, the practice as a documented finding that restates its passage, and the outcome as an observed finding that cites the outcome-facts line, joined by "associated with", never "drove". It runs as the v1.2 comparison did (`eval/grounding_compare.py` on the frozen run-4 inputs, two repeats per version, interleaved, retrieval and verify untouched), with the same ship rule: supported share up in both repeats, anticipation within the run-to-run spread, no generator errors. Because the judge agrees with readers on only half of single findings, the experiment also re-checks the judge on the success-factor type: a fresh blind set of 8 success-factor findings, two readers, before the shares are read. None of this is built; the live application is unchanged.

### 4.3 Pilot plan (Proposed)

Phase 0 (two weeks): one Global Practice (Water), five team leaders preparing a concept note, a workspace with the current data. Each participant runs the copilot on their own concept and on two historical projects whose outcomes they do not know.

Phase 1 (four weeks): add Farming and Agribusiness and Digital, fifteen users, weekly refresh running, feedback buttons live.

Phase 2 (two weeks): read-out and decision on a wider rollout.

KPIs and how each is measured (targets are proposals, not results):
- Planning research time: timed task "list the five most relevant completed projects and their main lessons" with and without the tool, same person, counterbalanced order; target 50% less time.
- Retrieval precision and recall: a labelled set of 50 descriptions with the projects and lessons an expert would expect; target precision at 10 of 0.7 and recall of 0.6 on the expected projects.
- Groundedness: share of findings whose citations a reviewer confirms support the claim, on 100 sampled findings; target 95%. Citation validity (every citation exists and is dated before the as-of date) is already measured automatically: 0 violations in 30 backtest runs and 5 temporal cases (`eval/RESULTS.md`).
- Extraction accuracy: ISR ratings on a growing hand-verified set; target 98% exact match, measured as in `eval/ISR_RESULTS.md`.
- Adoption: weekly active users among invitees and repeat use within two weeks; target 60% repeat.
- Anticipation (the backtest): the judge score on new IEG evaluations as they are published, so the metric keeps moving with the data.

## Domain realism

Where the tool helps today and later, by procurement lifecycle stage:
- Planning and strategy (today): similar projects, their outcomes and lessons; the time-to-first-contract benchmark with competing risks; precedent procurement profiles; the predecessor's implementation history as of a date.
- Tender design and packaging (later): needs tender documents and notices, not in the current data; the proposed theme tagging and table extraction are the prerequisites.
- Execution and monitoring (partly today): ISR change events are early-warning signals for a running project; the proposed ISR-to-contract time join would tie them to specific awards.
- Continuous learning (prototype): the index and change events update incrementally; the eval gate exists; the feedback loop is proposed.

Missing and incomplete data, and how each is handled:
- Contracts start in FY2020: the benchmark excludes earlier approvals (left truncation) and says so in every output.
- 38 documents whose text was refused and 76 projects with no completion document: listed in the manifest; the agent's coverage state says when evidence is thin; PDF fallback is proposed.
- Template changes: two ICR templates and one Review template are recognised; 3 of 1,126 documents yield no chunks and are listed by ID.
- Only IEG-rated projects have a Global Practice: the ratings file is the source for rated projects, the dominant sector for the rest, with a provenance column and the measured agreement next to it.
- Indicator IDs that change between reports: the history layer reads the five rating fields only and never indicator tables, which is also why its accuracy is measurable.
- Duplicate lesson text across joint evaluations: kept as published, noted.

## Limitations and risks

- Citation support, measured November 2 with one judge model on the run-4 backtest: half of the full agent's
  passage-cited findings (questions left out) are fully backed by the passage they cite, 65% at least partly; the
  plain-search baseline scores 63% and 71%. The verifier checks ids, dates, ratings and numbers, not prose; the
  success-factor findings attribute outcomes to causes the passages do not state. A blind hand check (Nov 2: two
  readers, 8 single-passage findings, scored separately, with identical results) calls the same half fully supported
  but agrees with the judge on only half of the individual labels (weighted kappa 0.23), so the judge's share is a
  level, not a per-finding verdict. The prompt rule was tried (v1.2, two repeats each on the same frozen inputs): it
  halved unlabelled causal claims but moved support only within the judge's run-to-run noise, dropped one judge's
  anticipation in one repeat and lost three cases to generator errors, so the live prompt is unchanged
  (`eval/GROUNDING.md`). A live support check is not the next step: the hand check backs the judge's level, not its per-finding labels, so the next experiment is on what success-factor findings assert rather than how they word it, and any live gate needs a judge that agrees with readers on more than half of single findings.

- The judge of the backtest is the model that writes the findings (gpt-oss-120b). A second judge (llama-3-3-70b) agreed on 77% of judgements and scored the two systems level; a 10-case human check of the anticipation judge is not yet done, so there is no human calibration of either judge.
- The backtest's ground truth is the IEG lesson text, often one paragraph per evaluation; partial anticipation is common.
- Document text covers three Global Practices evaluated FY2015+; outside them the agent has lessons only.
- The sector-derived Global Practice on the benchmark is coarse (agreement 67% overall, lower for agriculture).
- The projects download is missing 160 of the ids the v2 API lists (60 IEG-rated): a known ingestion defect from paging a live index, which can change the comparables for queries outside the demo's practices and regions. The reconcile-and-refetch step in Module 1.1 is the fix; the tables are not rebuilt before the demo.
- Free Edition: one 2X-Small warehouse, one AI Search endpoint, 12-hour initial embedding, apps stop after 24 hours; a paid workspace removes the throttles but not the design.
- Licensing and attribution: all data is World Bank open data under its terms; every answer shows the document URL and page where available; the tool is for non-commercial use.
- The verifier is strict by design and still has a false-positive rate on number formats; it is measured by the first-draft pass rate and reduced release by release.

## Where each area is addressed, and its weakest point

| Area | Where addressed | Weakest point |
|---|---|---|
| System and knowledge architecture | Module 1: medallion layers, ER schema, section-aware chunking, dedupe, provenance columns | Tables and annexes are not parsed; `document_projects` is proposed only |
| Analytical and AI methodology | Module 2 benchmark with competing risks; Module 2.3 agent; Module 3 verifier and labels | Predictive tender models are designed, not built; one model family |
| Domain alignment and data utilization | Four World Bank sources used; lifecycle mapping; missing-data handling | No procurement notices or governance indicators ingested yet |
| Operationalization and scalability | Module 4: eval gate, incremental index, pilot with KPIs | Scheduled job and feedback loop are proposed, not running |
