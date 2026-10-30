# Data sources

All public. Everything joins on the World Bank **project ID** (`P` + 6 digits, e.g. `P160274`).
Items marked **VERIFY** were not confirmed live during research; the preflight step checks them.

## 1. IEG project lessons (core unstructured + structured)
- Page: https://ieg.worldbankgroup.org/page/ieg-data-world-bank-project-lessons
- How: click "DOWNLOAD DATA" on that page in a browser. The button links to a dated file
  (`https://ieg.worldbankgroup.org/sites/default/files/Data/IEG_ICRR-PPAR_Lessons_2026-10-02.xlsx`), but
  Cloudflare answers scripted requests (curl/requests) with a bot challenge (HTTP 403, `cf-mitigated: challenge`),
  so it has to be downloaded by hand in a browser. The file name changes with each data update.
- Current file: `data/raw/lessons/IEG_ICRR-PPAR_Lessons_2026-10-02.xlsx` (Excel .xlsx, 6,800,325 bytes,
  SHA-256 `c611bc0995695ea118f8cf090bae0495141869e358dfbcba6430c1b4e4d8437c`, downloaded 2026-10-30).
- Content: lesson text from IEG ICR Reviews (ICRRs) and Project Performance Assessment Reports (PPARs).
- Fields (per IEG job aid): Project ID, Project Name, Global Practice, Country, Agreement Type,
  Lending Type, Evaluation Type, Evaluation FY, Closing FY, lesson text, links to ICRR/PPAR.
- Last updated: October 2, 2026 (page says "Data updated as of October 2, 2026"; updated biannually).
- Confirmed in preflight (2026-10-30): one sheet `Data`, **9,103 rows x 23 columns**, **one row per evaluation**
  (not per lesson): 8,005 ICRR + 1,098 PPAR rows over 8,103 distinct projects (980 projects have both an ICRR and
  a PPAR row; 18 have two ICRRs). The `Lessons` cell holds all of an evaluation's lessons as one block of text
  (median 1,312 chars, max 32,540; 77 empty), so splitting into individual lessons is our job.
- Columns: `Project ID, Project Name, WB Region, Country, Country Lending Group, FCS Status, Practice Group,
  Global Practice, WB Agreement Type, WB Lending Instrument Type, Approval FY, Closing FY, Evaluation FY,
  Evaluation Type, Project Volume, IEG Outcome Ratings, IEG Quality at Entry Ratings, IEG Quality of Supervision
  Ratings, IEG Bank Performance Ratings, IEG Monitoring and Evaluation Quality Ratings, Text URL, PDF URL, Lessons`.
  The file carries its own ratings, and `Text URL` points to the ICRR/PPAR plain text.
- Gotchas: lesson text has words run together where line breaks were removed ("thefollowing", "arerephrased");
  `Closing FY` reads as float (`2017.0`); Evaluation FY runs 1998 to 2027; Global Practice mixes old and new
  names (see "Global Practice names" below).

## 2. IEG project performance ratings (structured)
- Dataset: Finances One `DS00053`, resource `RS00055` (12,641 rows over 12,640 distinct project IDs as of 28-Oct-2026, updated quarterly; latest evaluation per project).
- Page: https://financesone.worldbank.org/d/DS00053
- API pattern (max 1,000 rows per call, page with `skip`):
  `https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice?datasetId=DS00053&resourceId=RS00055&type=json&top=1000&skip=0`
- Fields: `project_id, project_name, outcome, bank_performance, quality_at_entry, quality_of_supervision,
  me_quality, evaluation_type, evaluation_fy, approval_fy, final_closing_fy, global_practice,
  practice_group, lending_instrument_type, agreement_type, wb_region, country, country_lending_group,
  country_fcs_status, country_fcs_lending_group, as_of_date`
- No "risk to development outcome" column.
- Outcome strings (confirmed, counts over all rows): `Satisfactory` 5,644, `Moderately Satisfactory` 3,156,
  `Unsatisfactory` 1,871, `Moderately Unsatisfactory` 1,226, `Highly Satisfactory` 399, `Highly Unsatisfactory` 194,
  plus `Not Rated` 151.
- `evaluation_type`: ICRR 6,921, PPAR 3,713, PCR 1,482, EVM 487, PCN 35, PCM 2, CSSR 1.
- Gotchas: `evaluation_fy` is a **string**, `approval_fy`/`final_closing_fy` are ints. `global_practice` is null
  on 4,521 rows (all evaluated before FY2015) and empty on 32. GP names are the new (2026) ones.
- License: CC BY 4.0.

## 2b. Contract Awards in Investment Project Financing (structured procurement)
- Dataset: Finances One `DS00005`, resource `RS00005`. About 296,000 rows, 21 columns, updated daily, CC BY 4.0. **Covers contracts signed since FY2020 only.**
- API: `https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice?datasetId=DS00005&resourceId=RS00005&type=json&top=1000&skip=0` (max 1,000 rows per call). Metadata: `https://datacatalogapi.worldbank.org/dexapps/fone/api/metadata?assetId=DS00005`
- Fields: `as_of_date, borrower_contract_reference_number, borrower_country, borrower_country_code, contract_description, contract_signing_date, fiscal_year, contract_signed___calendar_year, procurement_category, procurement_method, project_global_practice, project_id, project_name, region, review_type, supplier, supplier_contract_amount_usd, supplier_country, supplier_country_code, supplier_id, wb_contract_number`
- One row per contract (per supplier). Joins to projects on `project_id`.
- Preflight sample (2,000 rows: 4 pages of 500 at evenly spaced offsets, signed 2019-07-01 to 2025-04-15):
  `review_type` Post 1,761 / Prior 236 / blank 3, so **post-review (small) contracts are included**. Amounts:
  median US$58,739, 25% under US$13,666, 413 contracts at or under US$10k. Contracts per project in the
  sample: median 2, max 81. Rows come back roughly in signing-date order, so the first pages alone
  (all late 2019) are not a fair sample. `contract_signing_date` is a `01-Aug-2019` string; parse it.
- **Coverage trap:** contracts signed before FY2020 (before July 1, 2019) are missing. Timeline benchmarks must only use projects approved on or after July 1, 2019, or the "first contract" for older projects will look later than it was (left truncation).
- **What it can't tell us:** tender start dates, number of bids, re-bids or amendments. Predictions of tender duration or re-bid risk need notice-level data; that's in the proposal as future work, not in the build.

## 3. Projects API (structured metadata)
- Base: `https://search.worldbank.org/api/v2/projects`
- Params: `format=json`, `rows` (page size, default 10; use 500 to 1,000), `os` (0-based offset),
  `fl` (field list), `qterm`, `countrycode_exact=KE`, `status_exact=Active^Closed`, `id=P######`.
  Multiple values join with `^` (`%5E`).
- Response: `{rows, os, page, total, projects: {P######: {...}}, facets}`. `projects` is a dict keyed by ID.
- 22,729 projects reported by the API on 2026-10-30; paging at rows=500 (46 pages, `os` offsets) returned 160 IDs
  twice across page boundaries, so `data/raw/projects/projects.jsonl` holds **22,569 unique projects** (D29).
- Useful fields: `id, project_name, status, regionname, countryname, countrycode (ISO2), countryshortname,
  lendinginstr, prodline, totalamt, totalcommamt, ibrdcommamt, idacommamt, boardapprovaldate, closingdate,
  approvalfy, borrower, impagency, sector1, theme1, mjtheme_namecode, theme_list, projectdocs`.
- Confirmed via `id=` + `fl=`: `pdo`, `project_abstract`, `sector` (array of `{Name}`), `mjsector_namecode`
  (array of `{name, code}`, repeats allowed), `theme_list` (nested theme2/theme3) all come back. `project_abstract`
  and `boardapprovaldate` can be missing on older projects (P160274). `envassesmentcategorycode` not tested.
- Water filter that works: `status_exact=Closed&mjsector_exact=Water, Sanitation and Waste Management`
  (1,895 projects; `mjsectorcode_exact=WX` gives the same). It matches a project if **any** of its sectors is
  Water, so multi-sector DPFs come back too. Projects API has no Global Practice field; use DS00053 for GP.
- `fct=` facets for `mjsector_exact` return nothing; `status_exact` and `sector_exact` facets work.
- Gotchas:
  - Amounts are strings with commas (`"280,000,000"`); `total`, `os`, `page` are strings.
  - `boardapprovaldate` is ISO (`2024-12-19T00:00:00Z`) but `closingdate` is `12/31/2030 12:00:00 AM`.
  - `!$!` used as a delimiter in some fields; `sector1` can be `{Name:"",Percent:0}`.
  - `teamleadname` comma-joined, may contain `NIL`; `borrower`/`impagency` sometimes missing.
  - `source:["IBRD"]` appears on IDA-only projects; don't treat it as the lender.

## 4. Documents & Reports API (unstructured text)
- Base: `https://search.worldbank.org/api/v3/wds` (confirmed working; 621,459 documents. v2 not tested since v3 worked).
- Params: `format=json`, `rows`, `os`, `fl`, `qterm`, `proid` (project ID), `docty_exact`,
  `majdocty_exact`, `lang_exact`, `strdate`/`enddate` (`YYYY-MM-DD`), `sort=docdt&order=desc`, `fct` (facets).
- Fields: `id, display_title, docdt, docty, majdocty, projectid, repnb, abstracts, pdfurl, txturl, url, lang, count`.
- Response: `documents` is a dict keyed like `D29336934`, with an empty `facets` key inside it. Skip it when looping.
- Full text: `txturl` returns extracted plain text (confirmed for P123513: ICR Review 66,746 chars, ICR 294,083 chars; `http://` URLs). Older scanned documents may have poor OCR; fall back to PDF parsing only if needed.
- `proid` accepts several IDs joined with `^` (used to count in-scope documents in batches of 40).
- Find exact document type names with one call (confirmed; facets are under `documents.facets`, not top-level, and the `docty_exact` facet list is capped at 100 values):
  `https://search.worldbank.org/api/v3/wds?format=json&rows=0&fct=docty_exact,majdocty_exact`
- Types we care about (confirmed exact strings and counts): `Implementation Completion and Results Report` (ICR, 8,620),
  **`Implementation Completion Report Review`** (IEG's review, 7,861; not "ICR Review"),
  `Project Appraisal Document` (PAD, 7,002), `Implementation Status and Results Report` (ISR, 59,777),
  `Note on Cancelled Operation` (191), `Project Completion Report` (older completion reports, 2,258).
- Example (pattern confirmed with P123513 and both docty values joined by `^`):
  `https://search.worldbank.org/api/v3/wds?format=json&proid=P160274&docty_exact=Implementation%20Completion%20and%20Results%20Report&fl=id,display_title,docdt,docty,projectid,pdfurl,txturl`

## 4b. ISRs and cancellation notes (implementation history)
- Implementation Status and Results Reports (ISRs) come out roughly twice a year per active project.
  Titles look like "Disclosable Version of the ISR - <project name> - P###### - Sequence No : 04".
- What we extract (small schema, on purpose): `report_date`, `sequence_number`, `pdo_progress`,
  `implementation_progress`, `overall_risk`, and two risk categories (`political_governance_risk`,
  `sector_strategy_risk`), each with the current value, plus the ISR's own "previous" value where shown
  (used for a self-consistency check), and the source page.
- Ratings scales: progress uses Highly Satisfactory to Highly Unsatisfactory; risk uses Low, Moderate, Substantial, High.
- Known traps (from the other research agent's review of real ISRs):
  - Templates differ between older and newer ISRs (layout and table structure).
  - Results-indicator IDs can change between reports for the same measure, so never join indicators on the published ID. (We don't extract indicators in this version.)
  - Each risk table has "Rating at Approval", "Previous" and "Current" columns; extract the right one.
- Restructuring papers are filed under docty **`Project Paper`** with "Disclosable Restructuring Paper" in the title
  (P176543, 2024-05-29); other Project Papers (additional financing) are skipped.
- WDS can hold the same ISR twice: P181456's 2025-02-20 ISR has ids 34458272 and 34458273 with identical text (same SHA-256) and same-size PDFs that differ only in bytes.
- Cancelled projects get a "Note on Cancelled Operation" (exact docty string confirmed: 191 documents) instead of an ICR. It contains the explanation and lessons.
- Scope: 3 to 4 projects (at least 8 hand-checked ISRs in total), including:
  - `P176543` Digital Nepal Acceleration (ISRs Sep 2022, Apr 2023, Aug 2023, Mar 2024; restructuring paper; cancellation note)
  - `P181456` Samoa Finance Sector Resilience and Development (ISRs Feb 2025, Jan 2026, Oct 2026)
  - 1 or 2 more projects with at least 3 ISRs each, mixing older and newer templates
- Reference data for evaluation: `reference/isr_reference.json` holds hand-verified ratings for the
  Nepal ISRs (from the other research agent; **verify each value against the PDF before using it**).
  Add the Samoa reports and at least 6 more, each checked by hand from the PDF.
- Optional cross-check: some ICRs include a table of all past ISR ratings (e.g. Jamaica `P129633`, page 3).

## 5. Optional
- IBRD loans `DS00047`/`RS00049` and IDA credits `DS00001`/`RS00001` on Finances One: disbursed,
  undisbursed and cancelled amounts. One row per loan/credit, so aggregate by `project_id`.
- World Development Indicators API: `https://api.worldbank.org/v2/country/all/indicator/SP.POP.TOTL?format=json&per_page=1000`
  (filter out regional aggregates like `AFE`; ISO3 is in `countryiso3code`).
- Data360 MCP server (DECDG) for indicators: https://worldbank.github.io/data360-mcp
- Governance context for the proposal (not built): CPIA indicators are in WDI (`IQ.CPA.*` codes; VERIFY), and the Worldwide Governance Indicators are published separately.

## Scope for the build
Lessons and ratings: load everything (small).
Completion-document text (ICR / ICR Review): closed projects in the **Digital**, **Water** and
**Agriculture** Global Practices (under both old and new names, see below), evaluated FY2015 or
later. Reason: stays inside Free Edition quotas and supports the Nepal digital demo.
Preflight count (2026-10-30, DS00053 GP + WDS, `scripts/verify_apis.py scope`): **1,214 documents**, under the
~1,500 threshold, so all three GPs stay.

| GP (DS00053 name)        | rated projects, eval FY2015+ | ICR docs (projects) | ICR Review docs (projects) |
|--------------------------|-----:|-----:|-----:|
| Farming and Agribusiness | 303 | 286 (264) | 302 (293) |
| Water                    | 287 | 279 (264) | 288 (285) |
| Digital & AI             |  30 |  28 (28)  |  31 (30)  |

Digital is small (30 projects), so the Nepal demo's "similar projects" pool will be thin; the thin-evidence rule matters there.

### Global Practice names (renamed by the Bank; confirmed 2026-10-30)
DS00053 uses only the new names; the lessons file mostly has the old ones. Map before joining or filtering (D26):

| old name (lessons file)            | new name (DS00053)                                           |
|------------------------------------|--------------------------------------------------------------|
| Agriculture and Food               | Farming and Agribusiness                                     |
| Digital Development                | Digital & AI                                                 |
| Transport                          | Transport and Logistics                                      |
| Energy & Extractives               | Energy                                                       |
| Urban, Resilience and Land         | Urban, Subnational Finance, Tourism, and Disaster Management |
| Social Protection & Jobs           | Social Policy                                                |
| Health                             | Health, Nutrition & Population                               |
| Environment                        | Environment, Natural Resources & the Blue Economy            |
| Urban, Subnational Finance, Disaster Management, Tourism | Urban, Subnational Finance, Tourism, and Disaster Management |
Water, Education, Governance, Poverty and Equity and others are unchanged. **Confirmed by data:** joining
the lessons file to DS00053 on project ID (8,011 of 8,104 lesson projects match) maps each old name to the
new one above in 97 to 100% of rows; the rest are NULL in DS00053 or a handful of one-off reassignments.
So the simplest correct rule is: take GP from DS00053 by project ID, and use this table only when DS00053 has none.
ISRs and cancellation notes: the 3 to 4 projects in section 4b only.
Contract awards: load all of DS00005 (about 296 API calls at 1,000 rows); it's small as a table.

## Licensing
Projects & Operations, IEG ratings, and IBRD/IDA statements: CC BY 4.0. Documents are public under the
Bank's Access to Information Policy; cite them. Put an attribution section in the README.
