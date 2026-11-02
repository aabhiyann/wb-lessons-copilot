"""Failure analysis of the citation-support measurement (Abhiyan's Nov 2 brief, step 1). Existing files only, no model calls.

    .venv/bin/python eval/support_failures.py [support results json] [labels json]

Reads the support judge's rows (eval/results/support_*.json), the cached passage texts (data/logs/support_passages.json,
for the project id behind each passage citation) and the AI assistant's reading of each failing full-agent finding
(eval/results/support_failure_labels.json). Prints the four tables as markdown and writes
eval/support_failure_taxonomy.csv with an empty `judge_disagreement` column for Abhiyan's hand check.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SUPPORT = REPO / "eval" / "results" / "support_meta-llama-3-3-70b-instruct_results_20261101T212926Z.json"
DEFAULT_LABELS = REPO / "eval" / "results" / "support_failure_labels.json"
PASSAGES = REPO / "data" / "logs" / "support_passages.json"
OUT_CSV = REPO / "eval" / "support_failure_taxonomy.csv"

JUDGED = ("supported", "partial", "unsupported")
CATEGORIES = ["topic_not_conclusion", "outcome_attribution", "combined_link", "should_be_question", "judge_blind",
              "question_premise_stated"]
# Rating words the synthesize prompt gets from the outcome-facts line, which the support judge never saw.
# "Substantial / Modest / Negligible / High" are only ratings next to a rating noun; on their own they are ordinary words.
OUTCOME_RATING = re.compile(r"\b(Highly |Moderately )?(Un)?[Ss]atisfactory\b")
SUB_RATING = re.compile(r"\b(efficacy|efficiency|M&E|quality|risk|rated|rating|outcome)\b[^.]{0,40}\b(Substantial|Modest|Negligible|High)\b|"
                        r"\b(Substantial|Modest|Negligible|High)\b[^.]{0,40}\b(efficacy|efficiency|M&E|rating|outcome)\b")


def cited_projects(row: dict, passages: dict) -> set[str]:
    """Project ids behind a finding's citations: passage ids via the cache, proc rows via the id, benchmark none."""
    found = set()
    for cid in row["citations"]:
        kind = cid.split(":")[0]
        if kind == "proc":
            found.add(cid.split(":")[1])
        elif kind == "bench":
            continue
        elif cid in passages:
            found.add(passages[cid]["project_id"])
        else:
            m = re.match(r"lesson:(P\d{6})_", cid)
            found.add(m.group(1) if m else "?" + cid)
    return found


def mentions_rating(text: str) -> bool:
    return bool(OUTCOME_RATING.search(text) or SUB_RATING.search(text))


def shares(rows: list[dict]) -> dict:
    n = len(rows)
    s = sum(r["label"] == "supported" for r in rows)
    sp = sum(r["label"] != "unsupported" for r in rows)
    return {"n": n, "supported": s, "partial": sp - s, "unsupported": n - sp,
            "share_supported": round(s / n, 3) if n else None, "share_supported_or_partial": round(sp / n, 3) if n else None}


def analyse(support: dict, passages: dict, labels: dict) -> dict:
    rows = [r for r in support["rows"] if r["label"] in JUDGED]
    out = {"by_system": {}}
    for system in ("full", "baseline"):
        rs = [r for r in rows if r["system"] == system]
        no_q = [r for r in rs if r["type"] != "design_question"]
        no_q_sf = [r for r in no_q if r["type"] != "success_factor"]
        one = [r for r in rs if len(cited_projects(r, passages)) == 1]
        multi = [r for r in rs if len(cited_projects(r, passages)) >= 2]
        fails = [r for r in rs if r["label"] != "supported"]
        blind_row = [r for r in fails if r["structured"]]
        blind_rating = [r for r in fails if mentions_rating(r["text"])]
        blind_either = [r for r in fails if r["structured"] or mentions_rating(r["text"])]
        out["by_system"][system] = {
            "all": shares(rs), "questions_out": shares(no_q), "questions_and_success_factors_out": shares(no_q_sf),
            "by_type": {t: shares([r for r in rs if r["type"] == t]) for t in sorted({r["type"] for r in rs})},
            "one_project": shares(one), "two_or_more_projects": shares(multi),
            "one_project_questions_out": shares([r for r in one if r["type"] != "design_question"]),
            "two_or_more_projects_questions_out": shares([r for r in multi if r["type"] != "design_question"]),
            "blind_spot": {"partial_or_unsupported": len(fails), "cite_structured_row": len(blind_row),
                           "quote_outcome_rating": len(blind_rating), "either": len(blind_either),
                           "either_by_type": dict(Counter(r["type"] for r in blind_either))},
        }
    fails = [r for r in rows if r["system"] == "full" and r["label"] != "supported"]
    cats = Counter(labels.get(f"{r['case_id']}:{r['index']}", "unlabelled") for r in fails)
    by_type = {t: dict(Counter(labels.get(f"{r['case_id']}:{r['index']}", "unlabelled") for r in fails if r["type"] == t))
               for t in sorted({r["type"] for r in fails})}
    out["taxonomy"] = {"n": len(fails), "categories": {c: cats.get(c, 0) for c in CATEGORIES + ["unlabelled"]}, "by_type": by_type}
    return out


def write_csv(support: dict, passages: dict, labels: dict, path: Path = OUT_CSV) -> int:
    fails = sorted((r for r in support["rows"] if r["system"] == "full" and r["label"] in ("partial", "unsupported")),
                   key=lambda r: (r["case_id"], r["index"]))
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case_id", "finding_index", "type", "basis", "judge_label", "finding_text", "citations", "projects_cited",
                    "cites_structured_row", "quotes_outcome_rating", "judge_reasoning", "ai_category", "judge_disagreement", "note"])
        for r in fails:
            w.writerow([r["case_id"], r["index"], r["type"], r["basis"], r["label"], r["text"], " ".join(r["citations"]),
                        " ".join(sorted(cited_projects(r, passages))), "yes" if r["structured"] else "",
                        "yes" if mentions_rating(r["text"]) else "", r["reasoning"],
                        labels.get(f"{r['case_id']}:{r['index']}", ""), "", ""])
    return len(fails)


def pct(x):
    return "n/a" if x is None else f"{x:.0%}"


def render(a: dict) -> str:
    lines = ["| system | subset | judged | supported | partial | unsupported | supported | supported or partial |", "|---|---|---:|---:|---:|---:|---:|---:|"]
    for system in ("full", "baseline"):
        b = a["by_system"][system]
        for key, name in (("all", "all judged"), ("questions_out", "questions out"), ("questions_and_success_factors_out", "questions and success factors out"),
                          ("one_project_questions_out", "questions out, cites one project"), ("two_or_more_projects_questions_out", "questions out, cites two or more projects"),
                          ("one_project", "all, cites one project"), ("two_or_more_projects", "all, cites two or more projects")):
            s = b[key]
            lines.append(f"| {system} | {name} | {s['n']} | {s['supported']} | {s['partial']} | {s['unsupported']} | {pct(s['share_supported'])} | {pct(s['share_supported_or_partial'])} |")
    lines.append("")
    lines.append("| system | partial or unsupported | cite a structured row | quote an outcome-facts rating | either |")
    lines.append("|---|---:|---:|---:|---:|")
    for system in ("full", "baseline"):
        bs = a["by_system"][system]["blind_spot"]
        lines.append(f"| {system} | {bs['partial_or_unsupported']} | {bs['cite_structured_row']} | {bs['quote_outcome_rating']} | {bs['either']} |")
    lines.append("")
    t = a["taxonomy"]
    lines.append(f"| category (the AI assistant's reading, n = {t['n']}) | count | by type |")
    lines.append("|---|---:|---|")
    for c in CATEGORIES + ["unlabelled"]:
        n = t["categories"].get(c, 0)
        if n == 0 and c == "unlabelled":
            continue
        parts = ", ".join(f"{ty} {v[c]}" for ty, v in t["by_type"].items() if v.get(c))
        lines.append(f"| {c} | {n} | {parts} |")
    return "\n".join(lines)


def main() -> None:
    support = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SUPPORT).read_text())
    labels = json.loads(Path(sys.argv[2] if len(sys.argv) > 2 else DEFAULT_LABELS).read_text())
    passages = json.loads(PASSAGES.read_text()) if PASSAGES.exists() else {}
    a = analyse(support, passages, labels)
    print(render(a))
    n = write_csv(support, passages, labels)
    print(f"\nwrote {OUT_CSV} ({n} rows)")
    print(json.dumps(a, indent=1))


if __name__ == "__main__":
    main()
