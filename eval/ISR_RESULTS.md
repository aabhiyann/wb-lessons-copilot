# ISR extraction results

Run: `2026-11-02T15:32:22.196962+00:00` on serverless; model for the LLM method: `databricks-gpt-oss-120b`.
Documents: 53 ({'isr': 43, 'restructuring': 9, 'nco': 1}); per project: {'P143036': {'isr': 18, 'restructuring': 4}, 'P158364': {'isr': 18, 'restructuring': 4}, 'P176543': {'isr': 4, 'restructuring': 1, 'nco': 1}, 'P181456': {'isr': 3}}.

## Reference set
13 hand-entered ISR records, **0 confirmed by Abhiyan against the PDF**.
Status recorded in the file: _UNVERIFIED BY ABHIYAN. 4 records hand-entered by another research agent (Oct 30) and 9 entered by an AI assistant from the PDF page images (Nov 2), each independently of the parser output. Abhiyan confirms every value and page against the PDF (reference/VERIFY_CHECKLIST.md) and sets "verified_by" on each record._

Until Abhiyan confirms the records against the PDFs, the accuracy numbers below measure agreement with a hand entry
made by an agent from the PDF pages (four records on Oct 30, nine on Nov 2), not with ground truth. Reported as produced.

## Exact-match accuracy against the reference set (per method)

| method | all fields | main three (PDO, IP, overall risk) | pages right | missing values |
|---|---|---|---|---|
| parser | 100% (65/65) | 100% (39/39) | 100% (65/65) | 0 |
| llm | 92% (60/65) | 92% (36/39) | 100% (60/60) | 5 |
| ai_extract | n/a | n/a | n/a | 0 |

Per field:

| field | parser | llm | ai_extract |
|---|---|---|---|
| pdo_progress | 100% (13/13) | 92% (12/13) | n/a |
| implementation_progress | 100% (13/13) | 92% (12/13) | n/a |
| overall_risk | 100% (13/13) | 92% (12/13) | n/a |
| political_governance_risk | 100% (13/13) | 92% (12/13) | n/a |
| sector_strategy_risk | 100% (13/13) | 92% (12/13) | n/a |

## Agreement with the parser over all ISRs (no labels needed)

- llm vs parser: 100% (200/200) of fields where both produced a value.
- ai_extract vs parser: n/a of fields where both produced a value.

`ai_extract` did not run: `AttributeError: 'VariantVal' object has no attribute 'asDict'`

LLM responses that failed schema validation: 1.

## Self-consistency (each ISR's printed 'Previous' vs the prior ISR's 'Current')

191 printed previous values checked; **1 disagreements**.
- P158364 political_governance_risk on 2022-09-26: printed previous `Substantial`, prior report said `High`

## Change events (deterministic, `src/history/change_detector.py`)

37 events: {'appeared': 2, 'worsened': 21, 'improved': 14}; per project {'P143036': 21, 'P158364': 10, 'P176543': 5, 'P181456': 1}; invalid values excluded: 0.
Primary method per field value: {'parser': 205, 'llm': 10}.
Reference change events reproduced: **9 of 10**.
Missing: ('P158364', 'political_governance_risk', 'Substantial', 'High', '2022-03-28')
Extra events on reference projects (not in the hand-entered set): ('P143036', 'implementation_progress', 'Moderately Satisfactory', 'Moderately Unsatisfactory', '2016-10-17'); ('P143036', 'implementation_progress', 'Moderately Satisfactory', 'Moderately Unsatisfactory', '2017-12-08'); ('P143036', 'implementation_progress', 'Moderately Satisfactory', 'Unsatisfactory', '2018-12-21'); ('P143036', 'implementation_progress', 'Moderately Unsatisfactory', 'Moderately Satisfactory', '2017-05-09'); ('P143036', 'implementation_progress', 'Moderately Unsatisfactory', 'Moderately Satisfactory', '2018-06-25'); ('P143036', 'implementation_progress', 'Moderately Unsatisfactory', 'Moderately Satisfactory', '2019-10-31'); ('P143036', 'implementation_progress', 'Satisfactory', 'Moderately Satisfactory', '2015-09-17'); ('P143036', 'implementation_progress', 'Unsatisfactory', 'Moderately Unsatisfactory', '2019-07-17'); ('P143036', 'overall_risk', 'Moderate', 'Substantial', '2015-09-17'); ('P143036', 'pdo_progress', 'Moderately Satisfactory', 'Satisfactory', '2020-12-18'); ('P143036', 'pdo_progress', 'Moderately Satisfactory', 'Unsatisfactory', '2017-12-08'); ('P143036', 'pdo_progress', 'Moderately Satisfactory', 'Unsatisfactory', '2018-12-21'); ('P143036', 'pdo_progress', 'Moderately Unsatisfactory', 'Moderately Satisfactory', '2019-12-30'); ('P143036', 'pdo_progress', 'Satisfactory', 'Moderately Satisfactory', '2016-03-30'); ('P143036', 'pdo_progress', 'Satisfactory', 'Moderately Satisfactory', '2021-07-13'); ('P143036', 'pdo_progress', 'Unsatisfactory', 'Moderately Satisfactory', '2018-06-25'); ('P143036', 'pdo_progress', 'Unsatisfactory', 'Moderately Unsatisfactory', '2019-07-17'); ('P143036', 'political_governance_risk', 'Substantial', 'High', '2021-07-13'); ('P143036', 'political_governance_risk', None, 'Substantial', '2015-01-28'); ('P143036', 'sector_strategy_risk', 'Substantial', 'Moderate', '2015-09-17'); ('P143036', 'sector_strategy_risk', None, 'Substantial', '2015-01-28'); ('P158364', 'implementation_progress', 'Moderately Satisfactory', 'Moderately Unsatisfactory', '2019-11-08'); ('P158364', 'implementation_progress', 'Moderately Unsatisfactory', 'Moderately Satisfactory', '2023-06-21'); ('P158364', 'implementation_progress', 'Satisfactory', 'Moderately Satisfactory', '2019-05-21'); ('P158364', 'pdo_progress', 'Satisfactory', 'Moderately Unsatisfactory', '2019-11-08'); ('P158364', 'political_governance_risk', 'High', 'Substantial', '2023-06-21'); ('P158364', 'political_governance_risk', 'Substantial', 'High', '2021-04-06'); ('P158364', 'political_governance_risk', 'Substantial', 'High', '2023-03-22')

## History chunks

151 chunks added to `gold_knowledge_chunks` ({'isr': 89, 'restructuring': 54, 'nco': 8}); table total 43,418. Index sync: triggered.

Timings (seconds): {'parser': 0.0, 'llm': 537.7, 'ai_extract': 27.1}.
