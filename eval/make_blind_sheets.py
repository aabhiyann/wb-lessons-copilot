"""Blind copies of the two hand-check sheets and a short ISR checklist, for Abhiyan's hand checks (Nov 2 brief).

    .venv/bin/python eval/make_blind_sheets.py

Reads eval/support_hand_check.csv, eval/hand_check.csv and reference/isr_reference.json. Writes, with no judge label,
score or reasoning in them:
  eval/support_hand_check_blind.csv / .md   one finding per row, its cited passages beside it, `your_label` + `your_note` empty
  eval/hand_check_blind.csv / .md           one backtest case per row, IEG's lessons beside the findings, `your_score` + `your_note` empty
  reference/VERIFY_CHECKLIST_short.md       the 13 reference ISRs, P176543 first, each with its PDF link, pages and five values
Answers go in the .md (quickest) or the .csv; eval/merge_hand_checks.py reads either and never invents a value.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SUPPORT_SRC = REPO / "eval" / "support_hand_check.csv"
ANTICIPATION_SRC = REPO / "eval" / "hand_check.csv"
REFERENCE_SRC = REPO / "reference" / "isr_reference.json"
SUPPORT_RULE = ("supported = the passages state what the finding says (paraphrase is fine; a project id or a rating word the "
                "finding takes from the outcome table does not count against it); partial = part is in the passages, the rest "
                "is added or stretched; unsupported = the passages do not say it or say something else.")
ANTICIPATION_RULE = ("0 = none of IEG's actual lessons are anticipated by the findings; 1 = some are anticipated in substance; "
                     "2 = the main lessons are clearly anticipated. Judge substance, not wording.")
FIELDS = [("pdo_progress", "PDO progress"), ("implementation_progress", "Implementation progress"), ("overall_risk", "Overall risk"),
          ("political_governance_risk", "Political and governance risk"), ("sector_strategy_risk", "Sector strategies and policies risk")]


def split_passages(cited: str) -> list[tuple[str, str]]:
    """'[id] text\n\n[id2] text' -> [(id, text), ...]."""
    parts = re.split(r"(?:^|\n\n)\[([^\]]+)\] ", cited)
    out = []
    for i in range(1, len(parts) - 1, 2):
        out.append((parts[i], parts[i + 1].strip()))
    return out


def support_rows(src: Path = SUPPORT_SRC) -> list[dict]:
    rows = list(csv.DictReader(src.open(newline="")))
    return [{"n": i + 1, "case_id": r["case_id"], "finding_index": r["finding_index"], "type": r["type"], "basis": r["basis"],
             "finding": r["finding_text"], "passages": split_passages(r["cited_passages"])} for i, r in enumerate(rows)]


def write_support(rows: list[dict], csv_path: Path, md_path: Path) -> None:
    with csv_path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["n", "case_id", "finding_index", "type", "basis", "finding", "cited_passages", "your_label", "your_note"])
        for r in rows:
            w.writerow([r["n"], r["case_id"], r["finding_index"], r["type"], r["basis"], r["finding"],
                        "\n\n".join(f"[{cid}] {text}" for cid, text in r["passages"]), "", ""])
    lines = ["# Citation support: hand check (blind)", "",
             f"{len(rows)} findings from the run-4 backtest. For each one, read the finding, then the passage(s) it cites, and write one word after",
             "`Your label:`: **supported**, **partial** or **unsupported**. A note is optional. Nothing else on the page needs editing;",
             "`eval/merge_hand_checks.py` reads the answers back into `eval/support_hand_check.csv`.", "",
             f"Rule: {SUPPORT_RULE}", ""]
    for r in rows:
        lines += [f"## {r['n']}. {r['case_id']}, finding {r['finding_index']} ({r['type']}, {r['basis']})", "",
                  f"**Finding:** {r['finding']}", ""]
        for cid, text in r["passages"]:
            lines += [f"**Cited passage `{cid}`:**", "", "> " + text.replace("\n", " "), ""]
        lines += ["Your label: ", "Your note: ", ""]
    md_path.write_text("\n".join(lines))


def anticipation_rows(src: Path = ANTICIPATION_SRC) -> list[dict]:
    rows = list(csv.DictReader(src.open(newline="")))
    return [{"n": i + 1, "case_id": r["case_id"], "project_id": r["project_id"], "global_practice": r["global_practice"],
             "outcome": r["outcome"], "as_of_fy": r["as_of_fy"], "target_lessons": r["target_lessons"], "agent_findings": r["agent_findings"]}
            for i, r in enumerate(rows)]


def write_anticipation(rows: list[dict], csv_path: Path, md_path: Path) -> None:
    with csv_path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["n", "case_id", "project_id", "global_practice", "outcome", "as_of_fy", "ieg_lessons", "agent_findings", "your_score", "your_note"])
        for r in rows:
            w.writerow([r["n"], r["case_id"], r["project_id"], r["global_practice"], r["outcome"], r["as_of_fy"], r["target_lessons"], r["agent_findings"], "", ""])
    lines = ["# Lesson anticipation: hand check (blind)", "",
             f"{len(rows)} backtest cases. For each, read IEG's actual lessons (written after the project closed), then the findings the agent",
             "wrote as of the year before, and put a digit after `Your score:`. A note is optional.",
             "`eval/merge_hand_checks.py` reads the answers back into `eval/hand_check.csv`.", "",
             f"Rule: {ANTICIPATION_RULE}", ""]
    for r in rows:
        lines += [f"## {r['n']}. {r['case_id']} ({r['global_practice']}, IEG outcome {r['outcome']}, run as of FY{r['as_of_fy']})", "",
                  "**IEG's actual lessons:**", "", "> " + r["target_lessons"].replace("\n", " "), "",
                  "**The agent's findings (as of the year before):**", ""]
        for finding in [p for p in r["agent_findings"].split("\n\n") if p.strip()]:
            lines.append("- " + finding.replace("\n", " "))
        lines += ["", "Your score: ", "Your note: ", ""]
    md_path.write_text("\n".join(lines))


def checklist_records(src: Path = REFERENCE_SRC) -> list[dict]:
    recs = json.loads(src.read_text())["records"]
    first = [r for r in recs if r["project_id"] == "P176543"]
    rest = [r for r in recs if r["project_id"] != "P176543"]
    return first + rest


def write_checklist(recs: list[dict], md_path: Path) -> None:
    lines = ["# Reference ISRs: short checklist (D17)", "",
             f"{len(recs)} records, P176543 (the demo's predecessor) first. For each: open the PDF link, compare the five values on the two pages, then",
             "write your name and the date after `Confirmed by:` (or what differs after `Differs:`). `eval/merge_hand_checks.py` copies your",
             "`Confirmed by` into `verified_by` in `reference/isr_reference.json`; nothing is written there until you do.", "",
             "Where the values are: page 1 \"Overall Ratings\", **Current** column, for PDO progress, implementation progress and overall risk;",
             "page 2 \"Systematic Operations Risk-rating Tool\", **Current Rating** row (Samoa prints **Proposed Rating**), for political and",
             "governance and for sector strategies and policies. The date is the \"Archived on\" date in the header.", ""]
    for i, r in enumerate(recs, 1):
        lines += [f"## {i}. {r['project_id']} seq {r['sequence_number']}, {r['report_date']} ({r['report_number']}, {r.get('project_name', '')})", "",
                  f"PDF: {r['source_url']}", "",
                  f"Pages: ratings on page {r['source_page_rating']}, risk tool on page {r['source_page_risk_category']}.", "",
                  "| Value | Entered |", "|---|---|"]
        for key, label in FIELDS:
            lines.append(f"| {label} | {r['observations'].get(key, '')} |")
        lines += ["", "Confirmed by: ", "Differs: ", ""]
    md_path.write_text("\n".join(lines))


def main() -> None:
    s = support_rows(); write_support(s, REPO / "eval" / "support_hand_check_blind.csv", REPO / "eval" / "support_hand_check_blind.md")
    a = anticipation_rows(); write_anticipation(a, REPO / "eval" / "hand_check_blind.csv", REPO / "eval" / "hand_check_blind.md")
    c = checklist_records(); write_checklist(c, REPO / "reference" / "VERIFY_CHECKLIST_short.md")
    print(f"support {len(s)} findings, anticipation {len(a)} cases, checklist {len(c)} records")


if __name__ == "__main__":
    main()
