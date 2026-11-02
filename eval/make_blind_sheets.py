"""Blind copies of the two hand-check sheets and a short ISR checklist, for Abhiyan's hand checks (Nov 2 brief).

    .venv/bin/python eval/make_blind_sheets.py

Reads eval/support_hand_check.csv, eval/hand_check.csv and reference/isr_reference.json. Writes, with no judge label,
score or reasoning in them:
  eval/support_hand_check_blind.csv / .md   one finding per row, its cited passages beside it, `your_label` + `your_note` empty
  eval/hand_check_blind.csv / .md           one backtest case per row, IEG's lessons beside the findings, `your_score` + `your_note` empty
  reference/VERIFY_CHECKLIST_short.md       the 13 reference ISRs, P176543 first, each with its PDF link, pages and five values
  eval/support_hand_check_blind_2.md / .csv  set 2: SET2_SIZE full-agent findings not in set 1 that cite one passage shorter than
                                            SET2_MAX_PASSAGE characters, drawn with a fixed seed (SET2_SEED)
Passages are the exact text the support judge saw (the chunk text cut at JUDGE_CUT characters, from the passage cache);
when the cache is absent the text already in the scored csv is used. Answers go in the .md (quickest) or the .csv;
eval/merge_hand_checks.py reads either, per reader, and never invents a value.
"""
from __future__ import annotations

import csv
import json
import random
import re
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SUPPORT_SRC = REPO / "eval" / "support_hand_check.csv"
ANTICIPATION_SRC = REPO / "eval" / "hand_check.csv"
REFERENCE_SRC = REPO / "reference" / "isr_reference.json"
SUPPORT_RESULTS = REPO / "eval" / "results" / "support_meta-llama-3-3-70b-instruct_results_20261101T212926Z.json"
PASSAGE_CACHE = REPO / "data" / "logs" / "support_passages.json"
JUDGE_CUT = 3500        # eval/support_check.py quotes text[:3500] to the judge
SET2_SEED = 20261102    # set 2 draw (Nov 2, 2026); re-running gives the same findings
SET2_SIZE = 8
SET2_MAX_PASSAGE = 1500  # set 2 rule (Abhiyan, Nov 2): one cited passage only, shorter than this, so a reader can judge it fast.
                         # Abhiyan asked for 800; only 2 of the 101 single-passage findings have a passage that short (the chunker
                         # targets about 1,000 to 1,500 characters), so the AI assistant set 1,500 (18 eligible) and flagged it. Eligible by
                         # threshold, Nov 2: 800 -> 2, 1000 -> 4, 1100 -> 6, 1200 -> 8, 1500 -> 18.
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


def load_cache() -> dict:
    return json.loads(PASSAGE_CACHE.read_text()) if PASSAGE_CACHE.exists() else {}


def judge_passages(citations: str, cache: dict, fallback: str = "") -> list[tuple[str, str]]:
    """What the judge saw for these citations: cache text cut at JUDGE_CUT; else the text already in the sheet."""
    ids = [c for c in citations.split() if c.split(":")[0] in ("lesson", "icr", "icrr", "isr", "restructuring", "nco")]
    if cache and all(c in cache for c in ids):
        return [(c, cache[c]["text"][:JUDGE_CUT]) for c in ids]
    return split_passages(fallback)


def support_rows(src: Path = SUPPORT_SRC, cache: dict | None = None) -> list[dict]:
    cache = load_cache() if cache is None else cache
    rows = list(csv.DictReader(src.open(newline="")))
    return [{"n": i + 1, "case_id": r["case_id"], "finding_index": r["finding_index"], "type": r["type"], "basis": r["basis"],
             "finding": r["finding_text"], "passages": judge_passages(r["citations"], cache, r["cited_passages"])} for i, r in enumerate(rows)]


def refresh_scored_passages(src: Path, cache: dict) -> int:
    """Put the judge's exact passage text into the scored csv's cited_passages column (labels untouched)."""
    rows = list(csv.DictReader(src.open(newline="")))
    changed = 0
    for r in rows:
        text = "\n\n".join(f"[{c}] {t}" for c, t in judge_passages(r["citations"], cache, r["cited_passages"]))
        if text != r["cited_passages"]:
            r["cited_passages"] = text
            changed += 1
    if changed:
        with src.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    return changed


def set2_pool(results: dict, exclude: set[tuple[str, str]], cache: dict, max_chars: int = SET2_MAX_PASSAGE) -> list[dict]:
    """Judged full-agent findings not in set 1 that cite exactly one passage (no structured rows) shorter than max_chars."""
    pool = []
    for r in results["rows"]:
        if r["system"] != "full" or r["label"] not in ("supported", "partial", "unsupported") or (r["case_id"], str(r["index"])) in exclude:
            continue
        if len(r["citations"]) != 1 or r["structured"]:
            continue
        cid = r["citations"][0]
        if cid in cache and len(cache[cid]["text"][:JUDGE_CUT]) < max_chars:
            pool.append(r)
    pool.sort(key=lambda r: (r["case_id"], r["index"]))
    return pool


def draw_set2(results: dict, exclude: set[tuple[str, str]], cache: dict, seed: int = SET2_SEED, size: int = SET2_SIZE) -> list[dict]:
    """A plain random sample of the pool, fixed seed, sorted by id for the sheet."""
    chosen = random.Random(seed).sample(set2_pool(results, exclude, cache), size)
    chosen.sort(key=lambda r: (r["case_id"], r["index"]))
    return chosen


def write_set2_scored(chosen: list[dict], cache: dict, path: Path) -> None:
    """Set 2 in the scored-csv format (judge label and reasoning included; not for the readers)."""
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case_id", "finding_index", "type", "basis", "finding_text", "citations", "cited_passages", "judge_label", "judge_reasoning", "human_label", "human_note"])
        for r in chosen:
            cites = " ".join(r["citations"])
            texts = "\n\n".join(f"[{c}] {t}" for c, t in judge_passages(cites, cache))
            w.writerow([r["case_id"], r["index"], r["type"], r["basis"], r["text"], cites, texts, r["label"], r["reasoning"], "", ""])


def write_support(rows: list[dict], csv_path: Path, md_path: Path, set_no: int = 1) -> None:
    with csv_path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["n", "case_id", "finding_index", "type", "basis", "finding", "cited_passages", "your_label", "your_note"])
        for r in rows:
            w.writerow([r["n"], r["case_id"], r["finding_index"], r["type"], r["basis"], r["finding"],
                        "\n\n".join(f"[{cid}] {text}" for cid, text in r["passages"]), "", ""])
    lines = [f"# Citation support: hand check, set {set_no} (blind)", "",
             f"{len(rows)} findings from the run-4 backtest" + (f", drawn at random (seed {SET2_SEED}) from the findings not in set 1 that cite one passage shorter than {SET2_MAX_PASSAGE} characters" if set_no == 2 else "") +
             f". The passages are exactly the text the support judge saw (chunk text cut at {JUDGE_CUT} characters). For each one, read the finding, then the passage(s) it cites, and write one word after",
             "`Your label:`: **supported**, **partial** or **unsupported**. A note is optional. Nothing else on the page needs editing;",
             "`eval/merge_hand_checks.py --reader <name>` reads the answers into `eval/support_hand_check_readings.csv`.", "",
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
    cache = load_cache()
    if cache:
        print(f"set 1 scored csv: {refresh_scored_passages(SUPPORT_SRC, cache)} rows now carry the judge's exact passage text")
        set1 = {(r["case_id"], r["finding_index"]) for r in csv.DictReader(SUPPORT_SRC.open(newline=""))}
        results = json.loads(SUPPORT_RESULTS.read_text())
        eligible = set2_pool(results, set1, cache)
        chosen = draw_set2(results, set1, cache)
        write_set2_scored(chosen, cache, REPO / "eval" / "support_hand_check_2.csv")
        s2 = support_rows(REPO / "eval" / "support_hand_check_2.csv", cache)
        write_support(s2, REPO / "eval" / "support_hand_check_blind_2.csv", REPO / "eval" / "support_hand_check_blind_2.md", set_no=2)
        print(f"set 2: {len(s2)} of {len(eligible)} eligible findings (one passage under {SET2_MAX_PASSAGE} chars, not in set 1), "
              f"types {dict(Counter(r['type'] for r in s2))}, eligible types {dict(Counter(r['type'] for r in eligible))}, seed {SET2_SEED}")
    s = support_rows(cache=cache); write_support(s, REPO / "eval" / "support_hand_check_blind.csv", REPO / "eval" / "support_hand_check_blind.md")
    a = anticipation_rows(); write_anticipation(a, REPO / "eval" / "hand_check_blind.csv", REPO / "eval" / "hand_check_blind.md")
    c = checklist_records(); write_checklist(c, REPO / "reference" / "VERIFY_CHECKLIST_short.md")
    print(f"support {len(s)} findings, anticipation {len(a)} cases, checklist {len(c)} records")


if __name__ == "__main__":
    main()
