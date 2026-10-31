# Evaluation results

Run `2026-10-31T18:40:14.890780+00:00` on serverless (`notebooks/06_eval.py`); model `databricks-gpt-oss-120b`; judge `databricks-gpt-oss-120b`.
Results file: `/Volumes/workspace/wb_lessons/raw/eval/results_20261031T184014Z.json`. MLflow experiment: `/Users/<your-email>/wb-lessons-experiment` (trace ids per case are in the results file).

## Full agent vs baseline

Baseline (ablation): plain hybrid search over all chunks with the description as the query, same leakage parameters,
no SQL similarity, no outcome balance, no history, no verify, same synthesize prompt.

| set / system | n | errors | first-draft citation pass | findings dropped | scope acc. | filter acc. (all fields) | anticipation (0–2) | leakage violations | target leaked | thin evidence | mean s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| design/full | 20 | 0 | 24% | 9% | 100% | 75% | n/a | n/a | n/a | 0% | 28.80 |
| design/baseline | 20 | 0 | 100% | 0% | 85% | n/a | n/a | n/a | n/a | 0% | 16.04 |
| backtest/full | 30 | 0 | 31% | 9% | n/a | n/a | 0.63 | 0 | 0 | 0% | 28.52 |
| backtest/baseline | 30 | 0 | 93% | 0% | n/a | n/a | 0.70 | 0 | 0 | 0% | 14.20 |

Anticipation score distribution (backtest/full): {'1': 17, '0': 12, '2': 1}

Anticipation score distribution (backtest/baseline): {'0': 9, '1': 21}

## Temporal check (history as of a date before a known later event)

5 cases; citations dated after the as-of date: **0**; cases whose findings mention a forbidden later-event term: **0**; errors: 0.

- t1 (as of 2023-06-30; before the Aug 2023 downgrade, the 2024 restructuring and the Nov 2024 cancellation): latest history date returned ['2023-04-25'], cited after as-of 0, forbidden mentions [], coverage incomplete
- t2 (as of 2023-12-31; after the downgrade, before restructuring and cancellation): latest history date returned ['2023-08-28'], cited after as-of 0, forbidden mentions [], coverage incomplete
- t3 (as of 2018-06-30; mid-implementation): latest history date returned ['2018-06-25'], cited after as-of 0, forbidden mentions [], coverage supported
- t4 (as of 2021-06-30; mid-implementation): latest history date returned ['2021-04-06'], cited after as-of 0, forbidden mentions [], coverage incomplete
- t5 (as of 2025-06-30; only the first ISR exists): latest history date returned ['2025-02-20'], cited after as-of 0, forbidden mentions [], coverage supported

## Procurement checks (3c)

- Water / South Asia: tool counts match SQL = **True**; SQL by event {'1': 17, '2': 2, '0': 9}; naive share signed within 365 days 0.464; rows approved before FY2020 in the table: 0 (must be 0)
- Farming and Agribusiness / all regions: tool counts match SQL = **True**; SQL by event {'1': 122, '2': 12, '0': 40}; naive share signed within 365 days 0.557; rows approved before FY2020 in the table: 0 (must be 0)
- Digital & AI / all regions: tool counts match SQL = **True**; SQL by event {'1': 51, '2': 5, '0': 3}; naive share signed within 365 days 0.576; rows approved before FY2020 in the table: 0 (must be 0)
- As-of 2021-01-01 re-derivation: {'n': 42, 'n_signed': 14, 'n_closed_without': 0, 'n_still_waiting': 28, 'by_horizon': {'6m': 0.242, '12m': 0.38, '18m': 0.504}, 'small_sample': False, 'global_practice': 'Water', 'region': None, 'as_of_date': '2021-01-01', 'coverage_note': "Projects approved on or after 2019-07-01 only (contracts data starts FY2020). Global Practice label from the project's dominant sector for 40 of 42 projects (IEG has not rated them yet); from IEG ratings for the rest."}

## ISR extraction (phase 03b)

See `eval/ISR_RESULTS.md`.

## How to read the table (written by hand from the results file)

- **Anticipation:** full agent mean 0.63 (1 case scored 2, 17 scored 1, 12 scored 0) against the baseline's 0.70 (21 scored 1, 9 scored 0). Per case: tie in 20, baseline higher in 6, full agent higher in 4. By Global Practice (sum of scores, n): Water full 12 vs baseline 9 (n = 15); Farming and Agribusiness 6 vs 9 (n = 12); Digital & AI 1 vs 3 (n = 3). The baseline searches all chunks with no practice or region filter and no outcome balance, so when a project's IEG lessons are generic management lessons (long-term engagement, flexible training, capacity building) its wider net anticipates them about as often. What the full agent adds is not measured by this judge: every number it states is checked, nothing after the as-of date is cited, the predecessor history and the contract benchmark exist, and the baseline has none of these. This is the result as produced; it is not a win for the structured pipeline on lesson anticipation, and it says where to look next (evidence diversity across practices, and the judge's harshness: one score of 2 in 60 judgements).
- **First-draft verification pass (24% design, 31% backtest) and 9% findings dropped:** the full agent's first draft is checked for citations, dates, rating words and every quoted number; the baseline's "pass" only checks that its citations exist, so the two columns are not comparable. Traces of 15 failing backtest first drafts: 12 were `observed` procurement findings quoting a number not present in the rows (for example 63197, 7546, 7.9: amounts and averages the model computed from the rows rather than copied), 3 were rating words that contradicted the data (P108654 called Highly Satisfactory, data Moderately Unsatisfactory; P164262 called Satisfactory, data Moderately Unsatisfactory). The first run of this eval (same day, kept as `results_20261031T175053Z.json`) had 6 to 7% first-draft pass because the verifier rejected real numbers written as millions or with thousands separators and dates with a non-breaking hyphen; those were fixed before this run (`docs/DATA_NOTES.md`, phase 06). The remaining failures are left strict on purpose: a derived number is not in the data, and the retry asks the model to quote rather than compute.
- **Scope accuracy 100% (baseline 85%)**, filter accuracy per field on the 20 design queries: Global Practice 16, region 20, country 19, all three 15. The five misses: dq02 (no country set for a Nepal query), dq03 (Ethiopia irrigation and watershed read as Water, expected Farming), dq13 and dq15 (Energy and Urban given where the design set expected no Global Practice), dq20 (Honduras rural roads for coffee cooperatives read as Transport, expected Farming). The expected values are the builder's and are under Abhiyan's review (`eval/design_queries.jsonl`).
- **Leakage: 0 violations in 30 backtest runs, target project leaked in 0; temporal: 0 citations after the as-of date, 0 forbidden later-event terms in 5 cases.** These are the numbers the leakage design (D14, D24) is for.
- **Latency:** 28.5 to 28.8 s per full run against 14 to 16 s for the baseline (two model calls and the verify retry against one call).

## Judge vs human agreement

_Pending: Abhiyan scores `eval/hand_check.csv` (10 backtest cases, written from this run); agreement is then computed and reported here._

## Examples (good, bad, thin evidence)

- **Good (anticipation 2):** bt_P119085, Water, Satisfactory, as of FY2023, trace `tr-9aef32723a7bebf47b4e8bbd019f5b8a`. Six findings; the judge: the findings anticipate the lessons on ambition versus absorptive capacity, institutional capacity and staffing, and administrative architecture, but not the HAM-PPP contractual model. First finding (documented): overly optimistic capacity-building plans and pressure to start large infrastructure procurement before institutions were ready, citing an ICR Review passage and an IEG lesson from P132173.
- **Full agent 1, baseline 0:** bt_P073977, Water, Moderately Satisfactory, trace `tr-64d5c6b03c2b62d9b23a7671076fe7d2`. The judge credits the finding that irrigation infrastructure must be paired with management and capacity building.
- **Bad (anticipation 0):** bt_P155235, Digital & AI, Moderately Satisfactory, as of FY2024. The target lessons are generic (long-term engagement for regional projects, flexible training, better measurement of the IT sector); the findings are specific to Caribbean regional backbone projects (transaction costs, political-economy constraints, pooled procurement). Retrieval was on topic and the findings verified; the lessons IEG drew were at a different altitude.
- **Thin evidence:** none of the 30 backtest or 20 design runs took the thin-evidence exit this time (0%); coverage was `incomplete` in 20 of 30 backtest runs because a finding was dropped or the first draft failed, `supported` in 9, `unavailable` in 1.

## Error analysis (5 worst backtest cases)

Labels, from reading target lessons against findings: bt_P129408 **retrieval miss** (target lessons are about a regional partner and cross-country platforms; evidence came from single-country projects). bt_P155235 **altitude mismatch** (findings specific and verified, target lessons generic). bt_P133326 **retrieval miss** (target: the METT tool, public infrastructure, market linkage; findings: PDO alignment and theory of change). bt_P104164 **retrieval miss, lessons-only evidence** (all citations are IEG lesson rows; the target's sequential bottom-up approach was not among them). bt_P153604 **retrieval miss** (integrated approach, gender-inclusive engagement, waste technology absent). None is a generation error: every kept finding verified. The common thread is that the agent's evidence is filtered to the same practice and region and balanced by outcome, which favours operational lessons over the thematic ones IEG wrote for these five.

- bt_P129408 (Farming and Agribusiness, Satisfactory, as of FY2023): anticipation 0, coverage incomplete, thin=False, relaxed=False, findings 11. Judge: The assistant findings focus on alignment with national strategies, drought risk, contract benchmarks, and capacity‑building sustainability, none of which address the regional partnership, joint planning platforms, or li 
- bt_P155235 (Digital & AI, Moderately Satisfactory, as of FY2024): anticipation 0, coverage incomplete, thin=False, relaxed=False, findings 11. Judge: The assistant findings do not address the need for long‑term engagement and ongoing capacity building, the flexible training mix, or the call for better data and research on the IT/ITES sector. None of the three actual l 
- bt_P133326 (Farming and Agribusiness, Satisfactory, as of FY2024): anticipation 0, coverage incomplete, thin=False, relaxed=False, findings 9. Judge: None of the three actual lessons—use of the METT tool and capacity‑building pace, the impact of public infrastructure, and the comprehensive market‑linkage strategy—are reflected in the assistant findings. The findings i 
- bt_P104164 (Farming and Agribusiness, Satisfactory, as of FY2026): anticipation 0, coverage supported, thin=False, relaxed=False, findings 8. Judge: The assistant findings discuss statistical capacity building, performance‑based financing, and contract timing, which do not address the sequential, bottom‑up approach, professional service architecture, or integrated fi 
- bt_P153604 (Water, Satisfactory, as of FY2024): anticipation 0, coverage incomplete, thin=False, relaxed=False, findings 8. Judge: The assistant findings do not mention an integrated physical‑non‑infrastructure approach, participatory gender‑inclusive community engagement, or the use of disruptive waste‑management technologies. Therefore none of the 

## Limitations of this eval

- The anticipation judge is an LLM; its agreement with a human is measured on 10 cases only.
- The backtest ground truth is the IEG lesson text, which is often one paragraph per evaluation; partial anticipation is common and scored 1.
- Design-query expectations were written by the builder, then reviewed by Abhiyan; they test scoping, not answer quality.
- Document text covers three Global Practices evaluated FY2015+; evidence outside that is lessons-only by construction.
- Procurement benchmarks use contracts signed since FY2020 only (left truncation handled by the approval cutoff, not by data).
