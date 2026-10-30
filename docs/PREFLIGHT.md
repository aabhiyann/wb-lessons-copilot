# Preflight results

What we checked against the live systems before building, so later phases rest on facts.
Part A ran on the laptop on 2026-10-30 with `scripts/verify_apis.py` (raw responses cached in
`data/preflight/raw/`, facts in `data/preflight/summary.json`; both gitignored). Part B (workspace) has not run yet.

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

## Part B: workspace checks

Not run yet. Will fill: schema/Volume, outbound internet from notebooks (closes D3), model endpoints and JSON
behavior (closes D12), AI Search endpoint, AI Functions, MLflow tracing and judges.
