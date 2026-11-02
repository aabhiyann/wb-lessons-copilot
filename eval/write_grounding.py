"""Render eval/GROUNDING.md from a grounding_compare.py output file. Numbers are copied as produced.

    .venv/bin/python eval/write_grounding.py data/logs/grounding_<stamp>.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def render(d: dict) -> str:
    s = d["summary"]
    keys = [k for k in s if k != "seconds_total"]
    L = ["# Grounding of causal claims: prompt v1.1 against v1.2 on frozen inputs", "",
         f"Source: `{d['frozen']}` (30 run-4 backtest cases, pre-synthesize state replayed from the run-4 traces; 25 of 30 replayed "
         f"prompts byte-identical to the trace, mean similarity 0.999). Generator `{d['generator']}`; anticipation judges "
         f"{', '.join(f'`{v}`' for v in d['judges'].values())}; support judge `{d['support_judge']}`. Versions: "
         + ", ".join(f"{k} = `{v}`" for k, v in d["versions"].items()) + f". Wall time {s['seconds_total']} s on the laptop.", "",
         "Retrieval, ranking and verify untouched: each draft is normalised and verified exactly as the live node does. Two repeats per "
         "version, interleaved per case in one session. **The support judge is uncalibrated until Abhiyan's hand check "
         "(`eval/support_hand_check.csv`) is scored.**", "",
         "| run | cases (errors) | first-draft pass | findings / case | interpretation share | causal wording share | causal, not interpretation | synthesis s | support: supported | supported or partial | supported, questions out | anticipation gpt-oss | anticipation llama |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for k in keys:
        e = s[k]
        L.append(f"| {k} | {e['cases']} ({e['errors']}) | {pct(e['first_draft_pass'])} ({e['first_draft_pass_n']}) | {e['findings_per_case']} | {pct(e['interpretation_share'])} | "
                 f"{pct(e['causal_wording_share'])} | {e['causal_not_interpretation']} | {e['synthesis_seconds_mean']} | {pct(e['support_supported_share'])} | "
                 f"{pct(e['support_or_partial_share'])} | {pct(e['support_supported_share_no_questions'])} | {e['anticipation_gpt-oss-120b']} | {e['anticipation_llama-3-3-70b']} |")
    L += ["", "Support by finding type (supported / partial / unsupported):", ""]
    for k in keys:
        parts = []
        for t, c in s[k]["support_by_type"].items():
            parts.append(f"{t} {c.get('supported', 0)} / {c.get('partial', 0)} / {c.get('unsupported', 0)}")
        L.append(f"- {k}: " + "; ".join(parts))
    L += ["", "## Ship rule (Abhiyan, Nov 2)", "",
          "Deploy v1.2 only if support improves in both repeats, anticipation does not drop beyond the run-to-run spread, the "
          "interpretation share stays reasonable, and the hand check has been scored. _Verdict written by hand below after reading the table._", ""]
    return "\n".join(L)


def main() -> None:
    d = json.loads(Path(sys.argv[1]).read_text())
    out = REPO / "eval" / "GROUNDING.md"
    out.write_text(render(d))
    print("wrote", out)


if __name__ == "__main__":
    main()
