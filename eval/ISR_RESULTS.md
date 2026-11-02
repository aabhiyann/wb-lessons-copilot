# ISR extraction results

Run: `2026-11-02T15:55:54.952672+00:00` on serverless; model for the LLM method: `databricks-gpt-oss-120b`.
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
| llm | 100% (65/65) | 100% (39/39) | 100% (65/65) | 0 |
| ai_extract | 100% (65/65) | 100% (39/39) | n/a | 0 |

Per field:

| field | parser | llm | ai_extract |
|---|---|---|---|
| pdo_progress | 100% (13/13) | 100% (13/13) | 100% (13/13) |
| implementation_progress | 100% (13/13) | 100% (13/13) | 100% (13/13) |
| overall_risk | 100% (13/13) | 100% (13/13) | 100% (13/13) |
| political_governance_risk | 100% (13/13) | 100% (13/13) | 100% (13/13) |
| sector_strategy_risk | 100% (13/13) | 100% (13/13) | 100% (13/13) |

## Agreement with the parser over all ISRs (no labels needed)

- llm vs parser: 100% (200/200) of fields where both produced a value.
- ai_extract vs parser: 100% (205/205) of fields where both produced a value.

LLM responses that failed schema validation: 1.

## Self-consistency (each ISR's printed 'Previous' vs the prior ISR's 'Current')

191 printed previous values checked; **1 disagreements**.
- P158364 political_governance_risk on 2022-09-26: printed previous `Substantial`, prior report said `High`

## Change events (deterministic, `src/history/change_detector.py`)

37 events: {'appeared': 2, 'worsened': 21, 'improved': 14}; per project {'P143036': 21, 'P158364': 10, 'P176543': 5, 'P181456': 1}; invalid values excluded: 0.
Primary method per field value: {'parser': 205, 'llm': 10}.
Reference change events reproduced: **9 of 9** (events between the 7 pairs of reference records with consecutive sequence numbers).

## History chunks

151 chunks added to `gold_knowledge_chunks` ({'isr': 89, 'restructuring': 54, 'nco': 8}); table total 43,418. Index sync: triggered.

Timings (seconds): {'parser': 0.0, 'llm': 421.6, 'ai_extract': 20.4}.
