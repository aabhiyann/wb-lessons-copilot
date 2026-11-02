"""Merge hand-check answers from the blind sheets, per reader, and report agreement.

    .venv/bin/python eval/merge_hand_checks.py --reader second_reader [--set 1] [--kind human] [--note "..."] [--md path] [--csv path]
    .venv/bin/python eval/merge_hand_checks.py                 # anticipation + reference merge, then the report
    .venv/bin/python eval/merge_hand_checks.py --report        # report only, judge agreement hidden
    .venv/bin/python eval/merge_hand_checks.py --report --reveal   # report with judge agreement (only once Abhiyan says both readers are done)

Citation support: every reading goes to eval/support_hand_check_readings.csv, one row per reader and finding
(set, n, case_id, finding_index, reader, reader_kind human|ai, pass_note, label, note). The judge's labels stay in
eval/support_hand_check.csv and eval/support_hand_check_2.csv and are never copied into the readings file. Answers are read
from a blind .md ("Your label:" lines) and its .csv twin (`your_label`); when both carry a value they must agree.
Anticipation: "Your score:" lines from eval/hand_check_blind.md (or `your_score` in the csv) into human_score of
eval/hand_check.csv. Reference ISRs: "Confirmed by:" from reference/VERIFY_CHECKLIST_short.md into verified_by in
reference/isr_reference.json, as written. Only answered rows are written; nothing here invents a value.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SUPPORT_SCORED = {1: REPO / "eval" / "support_hand_check.csv", 2: REPO / "eval" / "support_hand_check_2.csv"}
SUPPORT_BLIND = {1: (REPO / "eval" / "support_hand_check_blind.md", REPO / "eval" / "support_hand_check_blind.csv"),
                 2: (REPO / "eval" / "support_hand_check_blind_2.md", REPO / "eval" / "support_hand_check_blind_2.csv")}
READINGS = REPO / "eval" / "support_hand_check_readings.csv"
READINGS_COLUMNS = ["set", "n", "case_id", "finding_index", "reader", "reader_kind", "pass_note", "label", "note"]
ANTICIPATION = REPO / "eval" / "hand_check.csv"
ANTICIPATION_BLIND = (REPO / "eval" / "hand_check_blind.md", REPO / "eval" / "hand_check_blind.csv")
REFERENCE = REPO / "reference" / "isr_reference.json"
CHECKLIST = REPO / "reference" / "VERIFY_CHECKLIST_short.md"
SUPPORT_LABELS = {"supported", "partial", "unsupported"}
SUPPORT_ORDER = {"unsupported": 0, "partial": 1, "supported": 2}
SUPPORT_HEADING = r"^## \d+\. (\S+), finding (\d+)"
ANTICIPATION_HEADING = r"^## \d+\. (\S+) \("
CHECKLIST_HEADING = r"^## \d+\. (P\d{6} seq \d+),"


def _read_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open(newline=""))) if path.exists() else []


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def md_answers(text: str, heading_re: str, label_key: str, note_key: str = "Your note") -> dict:
    """Answers per '## n. ...' section, keyed by the heading's groups; sections with an empty answer are left out."""
    out, current = {}, None
    for line in text.splitlines():
        m = re.match(heading_re, line)
        if m:
            current = m.groups() if len(m.groups()) > 1 else m.group(1)
            continue
        if current is not None and line.startswith(f"{label_key}:"):
            answer = line[len(label_key) + 1:].strip()
            if answer:
                out[current] = (answer, out.get(current, ("", ""))[1])
        elif current is not None and line.startswith(f"{note_key}:") and current in out:
            out[current] = (out[current][0], line[len(note_key) + 1:].strip())
    return out


def collect(md_path: Path | None, csv_path: Path | None, heading_re: str, label_key: str, csv_answer: str, key_of_row) -> dict:
    """Answers from the md and the csv twin, keyed like the heading groups; a disagreement between the two is an error."""
    from_md = md_answers(md_path.read_text(), heading_re, label_key) if md_path and md_path.exists() else {}
    merged = dict(from_md)
    for row in (_read_csv(csv_path) if csv_path else []):
        key = key_of_row(row)
        csv_ans = (row.get(csv_answer, "").strip(), row.get("your_note", "").strip())
        if key in from_md and csv_ans[0] and from_md[key][0].lower() != csv_ans[0].lower():
            raise SystemExit(f"{csv_path.name} {key}: md says {from_md[key][0]!r}, csv says {csv_ans[0]!r}; fix one")
        if key not in merged and csv_ans[0]:
            merged[key] = csv_ans
    return merged


def merge_support(reader: str, set_no: int = 1, kind: str = "human", pass_note: str = "", md_path: Path | None = None,
                  csv_path: Path | None = None) -> int:
    """Record one reader's labels for one set in the readings file (replacing that reader's earlier rows for the same findings)."""
    default_md, default_csv = SUPPORT_BLIND[set_no]
    answers = collect(md_path or default_md, csv_path or default_csv, SUPPORT_HEADING, "Your label", "your_label",
                      lambda row: (row["case_id"], row["finding_index"]))
    scored = _read_csv(SUPPORT_SCORED[set_no])
    existing = [r for r in _read_csv(READINGS)
                if not (r["reader"] == reader and r["set"] == str(set_no) and (r["case_id"], r["finding_index"]) in answers)]
    new = []
    for n, row in enumerate(scored, 1):
        key = (row["case_id"], row["finding_index"])
        hit = answers.get(key)
        if not hit:
            continue
        label = hit[0].lower()
        if label not in SUPPORT_LABELS:
            raise SystemExit(f"set {set_no} {key}: {hit[0]!r} is not supported / partial / unsupported")
        new.append({"set": str(set_no), "n": str(n), "case_id": key[0], "finding_index": key[1], "reader": reader,
                    "reader_kind": kind, "pass_note": pass_note, "label": label, "note": hit[1]})
    if new:
        rows = existing + new
        rows.sort(key=lambda r: (int(r["set"]), r["reader"], int(r["n"])))
        _write_csv(READINGS, rows, READINGS_COLUMNS)
    return len(new)


def merge_anticipation(write: bool = True) -> int:
    answers = collect(*ANTICIPATION_BLIND, ANTICIPATION_HEADING, "Your score", "your_score", lambda row: row["case_id"])
    rows = _read_csv(ANTICIPATION)
    n = 0
    for row in rows:
        hit = answers.get(row["case_id"])
        if hit:
            if hit[0] not in {"0", "1", "2"}:
                raise SystemExit(f"anticipation {row['case_id']}: {hit[0]!r} is not 0, 1 or 2")
            row["human_score"], row["human_note"] = hit[0], hit[1]
            n += 1
    if write and n:
        _write_csv(ANTICIPATION, rows, list(rows[0].keys()))
    return n


def merge_reference(write: bool = True) -> int:
    if not CHECKLIST.exists():
        return 0
    confirmed = md_answers(CHECKLIST.read_text(), CHECKLIST_HEADING, "Confirmed by", note_key="Differs")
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


def _pair_stats(a: dict, b: dict) -> dict:
    """Agreement between two label maps over the findings both labelled."""
    keys = sorted(set(a) & set(b))
    pairs = [(SUPPORT_ORDER[a[k]], SUPPORT_ORDER[b[k]]) for k in keys]
    exact = sum(x == y for x, y in pairs)
    return {"n": len(keys), "exact": exact, "exact_share": round(exact / len(keys), 3) if keys else None,
            "within_one": sum(abs(x - y) <= 1 for x, y in pairs), "weighted_kappa": _kappa_linear(pairs),
            "differ_on": [k for k in keys if a[k] != b[k]]}


def support_agreement(reveal: bool = False) -> dict:
    readings = _read_csv(READINGS)
    by_reader: dict[tuple[str, str], dict] = defaultdict(dict)   # (reader, set) -> {(case, idx): label}
    kinds: dict[str, str] = {}
    for r in readings:
        by_reader[(r["reader"], r["set"])][(r["case_id"], r["finding_index"])] = r["label"]
        kinds[r["reader"]] = r["reader_kind"]
    out = {"readers": {name: {"kind": kinds[name], "n_by_set": {s: len(by_reader[(n, s)]) for (n, s) in by_reader if n == name},
                             "labels": dict(Counter(l for (n, s) in by_reader if n == name for l in by_reader[(n, s)].values()))}
                       for name in sorted(kinds)}}
    humans = [n for n in sorted(kinds) if kinds[n] == "human"]
    ais = [n for n in sorted(kinds) if kinds[n] == "ai"]
    out["human_vs_human"] = {}
    for s in sorted({s for (_, s) in by_reader}):
        for a, b in combinations(humans, 2):
            if by_reader.get((a, s)) and by_reader.get((b, s)):
                out["human_vs_human"][f"set {s}: {a} vs {b}"] = _pair_stats(by_reader[(a, s)], by_reader[(b, s)])
    out["ai_vs_human"] = {}
    for s in sorted({s for (_, s) in by_reader}):
        for ai in ais:
            for h in humans:
                if by_reader.get((ai, s)) and by_reader.get((h, s)):
                    out["ai_vs_human"][f"set {s}: {ai} vs {h}"] = _pair_stats(by_reader[(ai, s)], by_reader[(h, s)])
    if reveal:
        out["judge_vs_reader"] = {}
        for s, path in SUPPORT_SCORED.items():
            judge = {(r["case_id"], r["finding_index"]): r["judge_label"] for r in _read_csv(path)}
            for name in sorted(kinds):
                if by_reader.get((name, str(s))):
                    out["judge_vs_reader"][f"set {s}: judge vs {name} ({kinds[name]})"] = _pair_stats(judge, by_reader[(name, str(s))])
    else:
        out["judge_vs_reader"] = "hidden until both human readers are done (run with --reveal)"
    return out


def agreement(reveal: bool = False) -> dict:
    out = {"support": support_agreement(reveal)}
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--reader", help="record this reader's citation-support labels from a blind sheet")
    ap.add_argument("--set", type=int, default=1, choices=(1, 2))
    ap.add_argument("--kind", default="human", choices=("human", "ai"))
    ap.add_argument("--note", default="", help="pass note stored with the reading (e.g. 'blind, Nov 3')")
    ap.add_argument("--md", type=Path, help="the reader's copy of the blind .md (default: the set's sheet in eval/)")
    ap.add_argument("--csv", type=Path, help="the reader's copy of the blind .csv")
    ap.add_argument("--report", action="store_true", help="no writes")
    ap.add_argument("--reveal", action="store_true", help="include judge-vs-reader agreement")
    args = ap.parse_args()
    if not args.report:
        if args.reader:
            print(f"support set {args.set}: {merge_support(args.reader, args.set, args.kind, args.note, args.md, args.csv)} labels recorded for {args.reader}")
        print(f"anticipation {merge_anticipation()} cases, reference {merge_reference()} records")
    print(json.dumps(agreement(args.reveal), indent=1))


if __name__ == "__main__":
    main()
