# Product-quality review of the deployed app (Nov 2, 2026; Step 5 of Abhiyan's brief)

Scope: the real deployed app with the real Nepal digital result, desktop width (1920 px window, 1568 px screenshot
frame), light and dark. Captures are in `docs/screenshots/review_*.jpg`. Reviewed as a team leader would use it:
describe, accept filters, run, read, open a source, export. Each item names the component, what a reader expects,
the value of fixing it, the effort and the risk. Priority 1 items go into Step 6 (time-boxed to half a day); the
rest are listed so the cut is explicit.

## Acceptance criteria for Step 6 (written before coding)

- **a. Executive summary.** The first thing under the as-of line is a block of three or four sentences built only
  from verified findings and counts: how many comparable projects (successful / unsuccessful), how many sources are
  cited, the coverage state, and the lead finding of each of the strongest groups quoted verbatim with its chips.
  No sentence may contain a number or rating that is not already in the findings or the counts (no new model call).
  The findings keep their groups below it; details (similar projects, procurement, history, how made) are collapsible
  and collapsed by default except the contrast panel.
- **b. Contrast as the main insight.** The "Successful beside unsuccessful" panel sits directly under the summary,
  above the full findings list, with the thin-side note unchanged.
- **c. Progress.** Already shipped (counts, elapsed clock, verify loop in words): verified in Step 7, not rebuilt.
- **d. Source drawer.** Every passage shows: the exact excerpt (full chunk text), a document title (type and id,
  because the chunk table carries no title), project id (linked), date, page where known (change events only), the
  document link, the retrieval route, and the basis label of the finding that cited it.
- **e. Procurement and timeline.** The benchmark card leads with the one sentence a reader needs (share with a first
  contract by 12 months, n, the as-of cutoff) before the chart; the timeline's rating cells carry the rating word in
  the cell, not only a colour, and the change list says "from X to Y on date".
- **f. Copy as PAD notes.** Shipped; keep.

## Captures (deployed app, v19, Nepal digital preset, run of Nov 2 18:36 UTC, 8 findings, first draft passed, 32 s)

| file | what |
|---|---|
| `review_01_light_top.jpg` | first screen after the result: as-of line, thin-contrast banner, findings |
| `review_02_light_contrast.jpg` | the contrast panel, 3 successful projects beside 1 |
| `review_03_light_similar.jpg` | the similar-projects table, 25 rows |
| `review_04_light_history_procurement.jpg` | the predecessor timeline and the procurement lead |
| `review_05_light_benchmark.jpg` | the time-to-first-contract chart |
| `review_06_light_how_made.jpg` | the How-made panel open |
| `review_07_light_drawer.jpg` | the evidence drawer on the first citation (a cancellation-note passage) |
| `review_08_dark_top.jpg`, `review_09_dark_history.jpg`, `review_10_dark_drawer.jpg` | the same in dark |

## Findings, in priority order

Value: what a reader gains. Effort: hours. Risk: what could break or mislead.

### Priority 1 (Step 6)

1. **No summary; the first thing read is a caveat.** `App.tsx` renders the as-of line, then the coverage banner (a yellow
   "Thin contrast" warning), then the findings list. A team leader gets no count of comparables, sources or coverage
   before the detail, and the strongest statements sit in the middle of six groups. Expected: a block of three or four
   sentences built from verified findings and counts, with the lead finding of the strongest groups quoted with its chips.
   Value: high (the answer in ten seconds). Effort: 2 h. Risk: low if every number comes from the result object and no
   sentence is generated (acceptance criterion a).
2. **The main insight is third-screen.** The contrast panel (`ContrastPanel.tsx`) sits below all findings, 1,100 px down.
   Expected: directly under the summary, above the findings list (criterion b). Effort: 0.2 h. Risk: none.
3. **Details compete with the answer.** Similar projects (25 rows, `SimilarProjects.tsx`), the timeline, the procurement
   block and the How-made panel are all open; the page is about 4,000 px. Expected: each as a collapsible section with a
   one-line summary that carries its counts ("Similar projects: 25, 20 rated MS or better"; "Predecessor history:
   P176543, 4 reports, 5 changes"; "Procurement: 18 of 25 with contracts, benchmark n = 5"), collapsed by default, with
   the demo script updated to open them. Effort: 1 h. Risk: the demo must open the timeline on purpose (one click).
4. **The drawer buries the link and names no document.** `EvidenceDrawer.tsx` shows project, source type and section,
   date, outcome, route and chunk id, then the full passage; the document link comes after the passage, below the fold
   for a long one (review_07). No document title (the chunk table has none) and no page. Expected (criterion d): a
   header with the document named by type and id ("IEG Implementation Completion Report Review 34169556"), the project id
   linked, the date, the page where known (change events carry one; passages do not), the link at the top, the route, and
   the basis of the finding that cited it. Effort: 1.5 h. Risk: low; pages are shown only where the data has them.
5. **Timeline cells abbreviate.** `HistoryTimeline.tsx` prints S / MS / U / Sub / H / M with the word in a tooltip
   (review_04). Expected (criterion e): the word in the cell at a small size (four to five columns fit), and the change
   list under the table in words ("PDO progress: Satisfactory to Unsatisfactory on 2023-08-28"). Effort: 1 h. Risk: wider
   columns on long timelines (P143036 has 18 reports; the table already scrolls inside its wrapper).
6. **Procurement leads with a sentence of percentages.** `ProcurementPanel.tsx` opens with "18 of 25 similar projects
   have contract awards: 669 contracts (28% goods, 5% works, ...)" and the benchmark sentence lists three horizons.
   Expected (criterion e): the benchmark first, as the one number a reader wants ("20% of 5 comparable projects had signed
   a first contract by 12 months after approval, as of 2025-10-01; contracts data from FY2020; small sample"), then the
   chart, then the mix. Effort: 0.5 h. Risk: none.
7. **"prompts understand —" in How-made** (review_06): when the browser runs with proposed filters, the understand node
   does not run again in `/api/ask`, so `how_made.prompt_versions.understand` is null and the panel prints a dash, and an
   em dash at that. Expected: the version in use. Effort: 0.2 h (backend fallback to the loaded prompt's version). Risk: none.

### Priority 2 (after Step 6 if the half day allows)

8. **The step list is below the fold while running.** The aside is sticky and scrolls inside itself; with the filters
   panel open the "Steps" heading sits at the bottom edge of a 746 px viewport (every capture). The results column shows
   the building state, so the run is not invisible, but the verify-loop sentences are. Expected: when a run starts, the
   aside scrolls the step list into view. Effort: 0.3 h. Risk: none.
9. **The wrong button looks primary at step 2.** "Find lessons" keeps its filled style after step 1, and "Run", the
   action at step 2, renders as a plain outline button (computed background white): `.addRow button` in
   `FilterChips.module.css` outranks `.run` by specificity. Expected: once filters exist, Run is the primary button and
   Find lessons steps down. Effort: 0.3 h. Risk: none.
10. **25-row table.** Similar projects shows all rows; the Evidence column reads "lessons, reports" on nearly every row.
    Expected: 8 rows and a "show all 25" control; the column collapsed to icons or dropped. Effort: 0.5 h.
11. **Duplicate chip labels** under the timeline ("nco 2024-11-22 context" twice: two chunks of one section). Expected: a
    part number. Effort: 0.2 h.

### Not changed, by decision

- Error, cancel and retry states were not captured in this pass (they need a forced failure); the Stop button, the error
  line in the aside and the retry sentences were verified earlier today (`docs/DATA_NOTES.md`, Nov 2).
- Dark mode (review_08 to 10): no defects found; the audit is clean in both themes.
- Mobile: low priority per the brief; the one-column layout exists and is unit-tested.
- The yellow coverage banner stays: it is the honest state. It moves under the summary and loses its emphasis when a
  summary carries the counts.

## Outcome (Step 6 and 7, Nov 2 evening)

Done: items 1 to 9 (all of Priority 1 and the two cheapest of Priority 2). Not done: 10 (the 25-row table stays whole
inside its collapsed section) and 11 (duplicate chip labels). After captures: `docs/screenshots/after_01` to `after_06`.
Verified on the deployed app (v20): the summary's counts match the How-made panel; the contrast panel sits under the
summary; similar projects, history and procurement are collapsed with their counts in the row; the drawer names the
document, links the project, gives the date, the page rule and the link before the excerpt, and says which kind of
finding cited it; the timeline prints the rating words and lists the changes in words with the page; the procurement
section opens with the 12-month sentence; Run is the filled button once filters exist; the step list is in view when
the run starts. axe-core: 0 violations in light and dark with the result on screen. Page width 1,905 px in a 1,920 px
window (no horizontal scroll). UI clock 1:05 against the app's own 1:04 at the respond step: the browser adds about a
second end to end.
