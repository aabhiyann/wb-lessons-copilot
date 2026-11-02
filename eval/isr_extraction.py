"""Write eval/ISR_RESULTS.md from the exit value of notebooks/03b_isr_history.py.

The numbers are copied as produced (project rules: real numbers only). Run after the notebook:
    .venv/bin/python eval/isr_extraction.py data/logs/isr_history_run_output.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT = REPO_ROOT / "eval" / "ISR_RESULTS.md"
FIELDS = ("pdo_progress", "implementation_progress", "overall_risk", "political_governance_risk", "sector_strategy_risk")


def load_report(path: Path) -> dict:
    payload = json.loads(path.read_text())
    if "notebook_output" in payload:   # raw `jobs get-run-output`
        payload = json.loads(payload["notebook_output"]["result"])
    return payload


def pct(numerator, denominator) -> str:
    return "n/a" if not denominator else f"{100 * numerator / denominator:.0f}% ({numerator}/{denominator})"


def render(report: dict) -> str:
    ref = report["reference"]
    acc = report["accuracy_vs_reference"]
    events = report["change_events"]
    lines = [
        "# ISR extraction results",
        "",
        f"Run: `{report['run_at']}` on serverless; model for the LLM method: `{report['model']}`.",
        f"Documents: {report['reports']['rows']} ({report['reports']['by_type']}); per project: {report['reports']['by_project']}.",
        "",
        "## Reference set",
        f"{ref['records']} hand-entered ISR records, **{ref['verified']} confirmed by Abhiyan against the PDF**.",
        f"Status recorded in the file: _{ref['status']}_",
        "",
        "Until Abhiyan confirms the records against the PDFs, the accuracy numbers below measure agreement with a hand entry",
        "made by an agent from the PDF pages (four records on Oct 30, nine on Nov 2), not with ground truth. Reported as produced.",
        "",
        "## Exact-match accuracy against the reference set (per method)",
        "",
        "| method | all fields | main three (PDO, IP, overall risk) | pages right | missing values |",
        "|---|---|---|---|---|",
    ]
    for method, a in acc.items():
        missing = sum(v["missing"] for v in a["per_field"].values())
        lines.append(f"| {method} | {pct(a['correct'], a['total'])} | {pct(a['main_three_correct'], a['main_three_total'])} | "
                     f"{pct(a['pages_correct'], a['pages_compared'])} | {missing} |")
    lines += ["", "Per field:", "", "| field | " + " | ".join(acc) + " |", "|---|" + "---|" * len(acc)]
    for field in FIELDS:
        lines.append(f"| {field} | " + " | ".join(pct(acc[m]["per_field"][field]["correct"], acc[m]["per_field"][field]["total"]) for m in acc) + " |")
    agreement = report.get("agreement_with_parser_all_isrs", {})
    lines += ["", "## Agreement with the parser over all ISRs (no labels needed)", ""]
    for method, a in agreement.items():
        lines.append(f"- {method} vs parser: {pct(a['agree_with_parser'], a['both_present'])} of fields where both produced a value.")
    if report.get("ai_extract_error"):
        lines += ["", f"`ai_extract` did not run: `{report['ai_extract_error']}`"]
    if report.get("llm_errors"):
        lines += ["", f"LLM responses that failed schema validation: {len(report['llm_errors'])}."]
    sc = events["self_consistency"]
    lines += [
        "", "## Self-consistency (each ISR's printed 'Previous' vs the prior ISR's 'Current')", "",
        f"{sc['previous_values_checked']} printed previous values checked; **{sc['disagreements']} disagreements**.",
    ]
    for d in sc["examples"]:
        lines.append(f"- {d['project_id']} {d['field']} on {d['report_date']}: printed previous `{d['printed_previous']}`, prior report said `{d['prior_report_current']}`")
    lines += [
        "", "## Change events (deterministic, `src/history/change_detector.py`)", "",
        f"{events['rows']} events: {events['by_type']}; per project {events['by_project']}; invalid values excluded: {events['invalid_values']}.",
        f"Primary method per field value: {events['primary_method_per_field_value']}.",
        f"Reference change events reproduced: **{events['reference_events_reproduced']} of {events['reference_events']}**"
        + (f" (events between the {report['reference_pairs']} pairs of reference records with consecutive sequence numbers)." if report.get("reference_pairs") is not None else "."),
    ]
    if events["missing_reference_events"]:
        lines.append("Missing: " + "; ".join(events["missing_reference_events"]))
    if events["extra_events_on_reference_projects"]:
        lines.append("Extra events on reference projects (not in the hand-entered set): " + "; ".join(events["extra_events_on_reference_projects"]))
    lines += ["", "## History chunks", "", f"{report['history_chunks']['rows']} chunks added to `gold_knowledge_chunks` "
              f"({report['history_chunks']['by_type']}); table total {report['history_chunks']['table_total']:,}. Index sync: {report.get('index_sync')}.",
              "", f"Timings (seconds): {report.get('timings_seconds')}."]
    return "\n".join(lines) + "\n"


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "data" / "logs" / "isr_history_run_output.json"
    OUT.write_text(render(load_report(source)), encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
