# Data sources

All public. Everything joins on the World Bank **project ID** (`P` + 6 digits, e.g. `P160274`).
Items marked **VERIFY** were not confirmed live during research; the preflight step checks them.

## 1. IEG project lessons (core unstructured + structured)
- Page: https://ieg.worldbankgroup.org/page/ieg-data-world-bank-project-lessons
- How: click "DOWNLOAD DATA" on that page in a browser (no direct URL is exposed). Save to `data/raw/ieg_lessons.*`.
- Content: lesson text from IEG ICR Reviews (ICRRs) and Project Performance Assessment Reports (PPARs).
- Fields (per IEG job aid): Project ID, Project Name, Global Practice, Country, Agreement Type,
  Lending Type, Evaluation Type, Evaluation FY, Closing FY, lesson text, links to ICRR/PPAR.
- Last updated: September 3, 2025 (per the page).
- VERIFY: file format, one row per lesson or per project, row count.

## 2. IEG project performance ratings (structured)
- Dataset: Finances One `DS00053`, resource `RS00055` (about 12,641 rows, updated quarterly; latest evaluation per project).
- Page: https://financesone.worldbank.org/d/DS00053
- API pattern (max 1,000 rows per call, page with `skip`):
  `https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice?datasetId=DS00053&resourceId=RS00055&type=json&top=1000&skip=0`
- Fields: `project_id, project_name, outcome, bank_performance, quality_at_entry, quality_of_supervision,
  me_quality, evaluation_type, evaluation_fy, approval_fy, final_closing_fy, global_practice,
  practice_group, lending_instrument_type, agreement_type, wb_region, country, country_lending_group,
  country_fcs_status, country_fcs_lending_group, as_of_date`
- No "risk to development outcome" column.
- Outcome scale: Highly Satisfactory, Satisfactory, Moderately Satisfactory, Moderately Unsatisfactory,
  Unsatisfactory, Highly Unsatisfactory (VERIFY exact strings).
- License: CC BY 4.0.

## 2b. Contract Awards in Investment Project Financing (structured procurement)
- Dataset: Finances One `DS00005`, resource `RS00005`. About 296,000 rows, 21 columns, updated daily, CC BY 4.0. **Covers contracts signed since FY2020 only.**
- API: `https://datacatalogapi.worldbank.org/dexapps/fone/api/apiservice?datasetId=DS00005&resourceId=RS00005&type=json&top=1000&skip=0` (max 1,000 rows per call). Metadata: `https://datacatalogapi.worldbank.org/dexapps/fone/api/metadata?assetId=DS00005`
- Fields: `as_of_date, borrower_contract_reference_number, borrower_country, borrower_country_code, contract_description, contract_signing_date, fiscal_year, contract_signed___calendar_year, procurement_category, procurement_method, project_global_practice, project_id, project_name, region, review_type, supplier, supplier_contract_amount_usd, supplier_country, supplier_country_code, supplier_id, wb_contract_number`
- One row per contract (per supplier). Joins to projects on `project_id`.
- **Coverage trap:** contracts signed before FY2020 (before July 1, 2019) are missing. Timeline benchmarks must only use projects approved on or after July 1, 2019, or the "first contract" for older projects will look later than it was (left truncation).
- **What it can't tell us:** tender start dates, number of bids, re-bids or amendments. Predictions of tender duration or re-bid risk need notice-level data; that's in the proposal as future work, not in the build.

## 3. Projects API (structured metadata)
- Base: `https://search.worldbank.org/api/v2/projects`
- Params: `format=json`, `rows` (page size, default 10; use 500 to 1,000), `os` (0-based offset),
  `fl` (field list), `qterm`, `countrycode_exact=KE`, `status_exact=Active^Closed`, `id=P######`.
  Multiple values join with `^` (`%5E`).
- Response: `{rows, os, page, total, projects: {P######: {...}}, facets}`. `projects` is a dict keyed by ID.
- About 23,000 projects in total.
- Useful fields: `id, project_name, status, regionname, countryname, countrycode (ISO2), countryshortname,
  lendinginstr, prodline, totalamt, totalcommamt, ibrdcommamt, idacommamt, boardapprovaldate, closingdate,
  approvalfy, borrower, impagency, sector1, theme1, mjtheme_namecode, theme_list, projectdocs`.
- VERIFY via `fl` or `id` query: `pdo`, `project_abstract`, `sector` (array), `mjsector_namecode`, `envassesmentcategorycode`.
- Gotchas:
  - Amounts are strings with commas (`"280,000,000"`); `total`, `os`, `page` are strings.
  - `boardapprovaldate` is ISO (`2024-12-19T00:00:00Z`) but `closingdate` is `12/31/2030 12:00:00 AM`.
  - `!$!` used as a delimiter in some fields; `sector1` can be `{Name:"",Percent:0}`.
  - `teamleadname` comma-joined, may contain `NIL`; `borrower`/`impagency` sometimes missing.
  - `source:["IBRD"]` appears on IDA-only projects; don't treat it as the lender.

## 4. Documents & Reports API (unstructured text)
- Base: `https://search.worldbank.org/api/v3/wds` (v2 likely still works; VERIFY).
- Params: `format=json`, `rows`, `os`, `fl`, `qterm`, `proid` (project ID), `docty_exact`,
  `majdocty_exact`, `lang_exact`, `strdate`/`enddate` (`YYYY-MM-DD`), `sort=docdt&order=desc`, `fct` (facets).
- Fields: `id, display_title, docdt, docty, majdocty, projectid, repnb, abstracts, pdfurl, txturl, url, lang, count`.
- Response: `documents` is a dict keyed like `D29336934`, with an empty `facets` key inside it. Skip it when looping.
- Full text: `txturl` points to extracted plain text (VERIFY). Older scanned documents may have poor OCR; fall back to PDF parsing only if needed.
- Find exact document type names with one call (VERIFY):
  `https://search.worldbank.org/api/v3/wds?format=json&rows=0&fct=docty_exact,majdocty_exact`
- Types we care about (VERIFY exact strings): `Implementation Completion and Results Report` (ICR),
  `ICR Review` (IEG's review), `Project Appraisal Document` (PAD).
- Example (VERIFY):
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
- Cancelled projects get a "Note on Cancelled Operation" (VERIFY the exact docty string) instead of an ICR. It contains the explanation and lessons.
- Scope: 3 to 4 projects (at least 8 hand-checked ISRs in total), including:
  - `P176543` Digital Nepal Acceleration (ISRs Sep 2022, Apr 2023, Aug 2023, Mar 2024; restructuring paper; cancellation note)
  - `P181456` Samoa Finance Sector Resilience and Development (ISRs Feb 2025, Jan 2026)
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
Completion-document text (ICR / ICR Review): closed projects in **Digital Development**, **Water** and
**Agriculture and Food** Global Practices (use the exact strings from the data), evaluated FY2015 or
later. Check the count in preflight; if it's above about 1,500 documents, keep Digital Development and
one other. Reason: stays inside Free Edition quotas and supports the Nepal digital demo.
ISRs and cancellation notes: the 3 to 4 projects in section 4b only.
Contract awards: load all of DS00005 (about 296 API calls at 1,000 rows); it's small as a table.

## Licensing
Projects & Operations, IEG ratings, and IBRD/IDA statements: CC BY 4.0. Documents are public under the
Bank's Access to Information Policy; cite them. Put an attribution section in the README.
