# ISR extraction results

Run: `2026-10-30T23:01:20.225894+00:00` on serverless; model for the LLM method: `databricks-gpt-oss-120b`.
Documents: 53 ({'isr': 43, 'restructuring': 9, 'nco': 1}); per project: {'P143036': {'isr': 18, 'restructuring': 4}, 'P158364': {'isr': 18, 'restructuring': 4}, 'P176543': {'isr': 4, 'restructuring': 1, 'nco': 1}, 'P181456': {'isr': 3}}.

## Reference set
4 hand-entered ISR records, **0 confirmed by Abhiyan against the PDF**.
Status recorded in the file: _UNVERIFIED: hand-entered by another research agent from the published PDFs. Abhiyan must confirm every value and page against the PDF, then add the Samoa ISRs and at least 6 more. Set "verified_by" on each record once checked._

Until the reference set is confirmed and extended (Samoa + 6 more), the accuracy numbers below measure agreement with
another agent's hand entry, not with ground truth. They are reported as produced.

## Exact-match accuracy against the reference set (per method)

| method | all fields | main three (PDO, IP, overall risk) | pages right | missing values |
|---|---|---|---|---|
| parser | 100% (20/20) | 100% (12/12) | 100% (20/20) | 0 |
| llm | 100% (20/20) | 100% (12/12) | 100% (20/20) | 0 |
| ai_extract | n/a | n/a | n/a | 0 |

Per field:

| field | parser | llm | ai_extract |
|---|---|---|---|
| pdo_progress | 100% (4/4) | 100% (4/4) | n/a |
| implementation_progress | 100% (4/4) | 100% (4/4) | n/a |
| overall_risk | 100% (4/4) | 100% (4/4) | n/a |
| political_governance_risk | 100% (4/4) | 100% (4/4) | n/a |
| sector_strategy_risk | 100% (4/4) | 100% (4/4) | n/a |

## Agreement with the parser over all ISRs (no labels needed)

- llm vs parser: 100% (205/205) of fields where both produced a value.
- ai_extract vs parser: n/a of fields where both produced a value.

`ai_extract` did not run: `AnalysisException: [AI_FUNCTION_COMPILATION_ERROR] An error occurred while compiling the AI function: INVALID_ARGUMENT: Could not parse the provided schema: Property 'Progress towards achievement of PDO current rating' is invalid. Property names must not start with an underscore, must be 1-150 characters long, and can only contain Unicode letters, digits, underscores (_), dots (.), and hyphens (-). SQLSTATE: 42883; line 2 pos 23

JVM stacktrace:
org.apache.spark.sql.AnalysisException
	at org.apache.spark.sql.errors.QueryCompilationErrors$.aiFunctionCompileError(QueryCompilationErrors.scala:179)
	at com.databrick`

## Self-consistency (each ISR's printed 'Previous' vs the prior ISR's 'Current')

191 printed previous values checked; **3 disagreements**.
- P158364 pdo_progress on 2020-05-14: printed previous `Moderately Unsatisfactory`, prior report said `Moderately Satisfactory`
- P158364 political_governance_risk on 2020-05-14: printed previous `High`, prior report said `Substantial`
- P158364 political_governance_risk on 2022-09-26: printed previous `Substantial`, prior report said `High`

## Change events (deterministic, `src/history/change_detector.py`)

37 events: {'worsened': 21, 'appeared': 2, 'improved': 14}; per project {'P176543': 5, 'P181456': 1, 'P143036': 21, 'P158364': 10}; invalid values excluded: 0.
Primary method per field value: {'parser': 205, 'llm': 10}.
Reference change events reproduced: **5 of 5**.

## History chunks

151 chunks added to `gold_knowledge_chunks` ({'isr': 89, 'restructuring': 54, 'nco': 8}); table total 43,418. Index sync: skipped: AssertionError: Index name must be specified. (A stale message from the run before the index existed: the 151 history chunks are in the 43,418-row index that was built on Oct 31; see DATA_NOTES, phase 03 index build.)

Timings (seconds): {'parser': 0.0, 'llm': 359.2, 'ai_extract': 0.7}.
