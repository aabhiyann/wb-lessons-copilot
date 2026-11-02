"""Merge Abhiyan's answers from the blind sheets back into the scored files, and report judge-vs-human agreement.

    .venv/bin/python eval/merge_hand_checks.py            # merge what is filled in, report agreement
    .venv/bin/python eval/merge_hand_checks.py --report   # agreement only, no writes

Answers are read from the blind .md ("Your label:" / "Your score:" / "Confirmed by:" lines) and the blind .csv
(`your_label` / `your_score` columns); when both carry a value for the same row they must agree. Only rows with an answer
are written: human_label/human_note in eval/support_hand_check.csv, human_score/human_note in eval/hand_check.csv, and
verified_by in reference/isr_reference.json (the text after "Confirmed by:", as written). The judge's labels and scores are
never touched; they stay in their own columns for the agreement calculation. Nothing here invents a value.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SUPPORT = REPO / "eval" / "support_hand_check.csv"
ANTICIPATION = REPO / "eval" / "hand_check.csv"
REFERENCE = REPO / "reference" / "isr_reference.json"
SUPPORT_LABELS = {"supported", "partial", "unsupported"}


def _read_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open(newline=""))) if path.exists() else []


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def md_answers(text: str, heading_re: str, label_key: str, note_key: str = "Your note") -> dict[str, tuple[str, str]]:
    """Answers per '## n. ...' section: {section key: (answer, note)}; sections with an empty answer are left out."""
    out = {}
    current = None
    for line in text.splitlines():
        m = re.match(heading_re, line)
        if m:
            current = m.groups() if len(m.groups()) > 1 else m.group(1)  # (case_id, index) for the support sheet
            continue
        if current and line.startswith(f"{label_key}:"):
            answer = line[len(label_key) + 1:].strip()
            if answer:
                out[current] = (answer, out.get(current, ("", ""))[1])
        elif current and line.startswith(f"{note_key}:") and current in out:
            out[current] = (out[current][0], line[len(note_key) + 1:].strip())
    return out


def collect(md_path: Path, csv_path: Path, heading_re: str, label_key: str, csv_key_cols: tuple[str, ...], csv_answer: str,
            md_key_from_csv_row) -> dict[tuple, tuple[str, str]]:
    """Answers keyed like the scored file, from the md and the csv; a disagreement between the two is an error."""
    answers: dict[tuple, tuple[str, str]] = {}
    if md_path.exists():
        for key, (ans, note) in md_answers(md_path.read_text(), heading_re, label_key).items():
            answers[key] = (ans, note)
    merged: dict[tuple, tuple[str, str]] = {}
    for row in _read_csv(csv_path):
        key = tuple(row[c] for c in csv_key_cols)
        md_key = md_key_from_csv_row(row)
        from_md = answers.get(md_key)
        from_csv = (row.get(csv_answer, "").strip(), row.get("your_note", "").strip())
        if from_md and from_csv[0] and from_md[0].lower() != from_csv[0].lower():
            raise SystemExit(f"{csv_path.name} row {key}: md says {from_md[0]!r}, csv says {from_csv[0]!r}; fix one")
        chosen = from_md or (from_csv if from_csv[0] else None)
        if chosen:
            merged[key] = chosen
    return merged


def merge_support(write: bool = True) -> int:
    ans = collect(REPO / "eval" / "support_hand_check_blind.md", REPO / "eval" / "support_hand_check_blind.csv",
                  r"^## \d+\. (\S+), finding (\d+)", "Your label", ("case_id", "finding_index"), "your_label",
                  lambda row: (row["case_id"], row["finding_index"]))
    rows = _read_csv(SUPPORT)
    n = 0
    for row in rows:
        key = (row["case_id"], row["finding_index"])
        hit = ans.get(key)
        if hit:
            label = hit[0].lower()
            if label not in SUPPORT_LABELS:
                raise SystemExit(f"support {key}: {hit[0]!r} is not supported / partial / unsupported")
            row["human_label"], row["human_note"] = label, hit[1]
            n += 1
    if write and n:
        _write_csv(SUPPORT, rows, list(rows[0].keys()))
    return n


def merge_anticipation(write: bool = True) -> int:
    ans = collect(REPO / "eval" / "hand_check_blind.md", REPO / "eval" / "hand_check_blind.csv",
                  r"^## \d+\. (\S+) \(", "Your score", ("case_id",), "your_score", lambda row: row["case_id"])
    rows = _read_csv(ANTICIPATION)
    n = 0
    for row in rows:
        hit = ans.get((row["case_id"],))
        if hit:
            if hit[0] not in {"0", "1", "2"}:
                raise SystemExit(f"anticipation {row['case_id']}: {hit[0]!r} is not 0, 1 or 2")
            row["human_score"], row["human_note"] = hit[0], hit[1]
            n += 1
    if write and n:
        _write_csv(ANTICIPATION, rows, list(rows[0].keys()))
    return n


def merge_reference(write: bool = True) -> int:
    md = REPO / "reference" / "VERIFY_CHECKLIST_short.md"
    if not md.exists():
        return 0
    confirmed = md_answers(md.read_text(), r"^## \d+\. (P\d{6} seq \d+),", "Confirmed by", note_key="Differs")
    data = json.loads(REFERENCE.read_text())
    n = 0
    for rec in data["records"]:
        hit = confirmed.get(f"{rec['project_id']} seq {rec['sequence_number']}")
        if hit:
            rec["verified_by"] = hit[0]
            if hit[1]:
                rec["verification_note"] = hit[1]
            n += 1
    if write and n:
        REFERENCE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return n


def _kappa_linear(pairs: list[tuple[int, int]], levels: int = 3) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    w = [[abs(i - j) / (levels - 1) for j in range(levels)] for i in range(levels)]
    obs = [[0.0] * levels for _ in range(levels)]
    for a, b in pairs:
        obs[a][b] += 1
    ra = [sum(obs[i]) / n for i in range(levels)]
    rb = [sum(obs[i][j] for i in range(levels)) / n for j in range(levels)]
    po = sum(w[i][j] * obs[i][j] / n for i in range(levels) for j in range(levels))
    pe = sum(w[i][j] * ra[i] * rb[j] for i in range(levels) for j in range(levels))
    return None if pe == 0 else round(1 - po / pe, 3)


def agreement() -> dict:
    out = {}
    srows = [r for r in _read_csv(SUPPORT) if r.get("human_label")]
    if srows:
        exact = sum(r["human_label"] == r["judge_label"] for r in srows)
        order = {"unsupported": 0, "partial": 1, "supported": 2}
        pairs = [(order[r["judge_label"]], order[r["human_label"]]) for r in srows if r["judge_label"] in order]
        out["support"] = {"scored": len(srows), "exact_agreement": exact, "exact_share": round(exact / len(srows), 3),
                          "weighted_kappa": _kappa_linear(pairs), "judge_labels": dict(Counter(r["judge_label"] for r in srows)),
                          "human_labels": dict(Counter(r["human_label"] for r in srows)),
                          "disagreements": [(r["case_id"], r["finding_index"], r["judge_label"], r["human_label"]) for r in srows if r["human_label"] != r["judge_label"]]}
    arows = [r for r in _read_csv(ANTICIPATION) if r.get("human_score")]
    if arows:
        pairs = [(int(r["judge_score"]), int(r["human_score"])) for r in arows]
        exact = sum(a == b for a, b in pairs)
        out["anticipation"] = {"scored": len(arows), "exact_agreement": exact, "exact_share": round(exact / len(arows), 3),
                               "within_one": sum(abs(a - b) <= 1 for a, b in pairs), "weighted_kappa": _kappa_linear(pairs),
                               "judge_mean": round(sum(a for a, _ in pairs) / len(pairs), 2), "human_mean": round(sum(b for _, b in pairs) / len(pairs), 2),
                               "disagreements": [(r["case_id"], r["judge_score"], r["human_score"]) for r in arows if r["judge_score"] != r["human_score"]]}
    recs = json.loads(REFERENCE.read_text())["records"]
    out["reference"] = {"records": len(recs), "verified": sum(1 for r in recs if r.get("verified_by"))}
    return out


def main() -> None:
    write = "--report" not in sys.argv
    if write:
        print(f"merged: support {merge_support()} findings, anticipation {merge_anticipation()} cases, reference {merge_reference()} records")
    print(json.dumps(agreement(), indent=1))


if __name__ == "__main__":
    main()
