import csv
import json

import pytest

from eval import merge_hand_checks as m
from eval.make_blind_sheets import split_passages


def test_split_passages_keeps_ids_and_text():
    cited = "[lesson:P1_ICRR_2020_01:0] First passage text.\n\n[icrr:123:4] Second one\nwith a newline."
    assert split_passages(cited) == [("lesson:P1_ICRR_2020_01:0", "First passage text."), ("icrr:123:4", "Second one\nwith a newline.")]


def test_md_answers_reads_filled_sections_only():
    text = "## 1. bt_P1, finding 0 (risk)\nYour label: supported\nYour note: fine\n\n## 2. bt_P2, finding 3 (risk)\nYour label: \nYour note: skipped\n"
    got = m.md_answers(text, r"^## \d+\. (\S+), finding (\d+)", "Your label")
    assert got == {("bt_P1", "0"): ("supported", "fine")}


def _setup(tmp_path, monkeypatch, md_label="partial", csv_label=""):
    support = tmp_path / "support_hand_check.csv"
    with support.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["case_id", "finding_index", "type", "basis", "finding_text", "citations", "cited_passages", "judge_label", "judge_reasoning", "human_label", "human_note"])
        w.writerow(["bt_P1", "0", "risk", "documented", "f", "c", "[c] p", "supported", "r", "", ""])
        w.writerow(["bt_P1", "2", "risk", "documented", "g", "c", "[c] p", "unsupported", "r", "", ""])
    blind_csv = tmp_path / "support_hand_check_blind.csv"
    with blind_csv.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["n", "case_id", "finding_index", "type", "basis", "finding", "cited_passages", "your_label", "your_note"])
        w.writerow([1, "bt_P1", "0", "risk", "documented", "f", "[c] p", csv_label, ""])
        w.writerow([2, "bt_P1", "2", "risk", "documented", "g", "[c] p", "", ""])
    (tmp_path / "support_hand_check_blind.md").write_text(f"## 1. bt_P1, finding 0 (risk, documented)\nYour label: {md_label}\nYour note: n\n\n## 2. bt_P1, finding 2 (risk, documented)\nYour label: \nYour note: \n")
    monkeypatch.setattr(m, "REPO", tmp_path)
    monkeypatch.setattr(m, "SUPPORT", support)
    monkeypatch.setattr(m, "ANTICIPATION", tmp_path / "hand_check.csv")
    ref = tmp_path / "isr_reference.json"
    ref.write_text(json.dumps({"records": [{"project_id": "P176543", "sequence_number": 1, "verified_by": None}]}))
    monkeypatch.setattr(m, "REFERENCE", ref)
    # the module reads blind files under REPO/eval and REPO/reference
    (tmp_path / "eval").mkdir(exist_ok=True)
    (tmp_path / "reference").mkdir(exist_ok=True)
    for name in ("support_hand_check_blind.csv", "support_hand_check_blind.md"):
        (tmp_path / "eval" / name).write_text((tmp_path / name).read_text())
    return support, ref


def test_merge_support_writes_only_answered_rows_and_keeps_judge(tmp_path, monkeypatch):
    support, _ = _setup(tmp_path, monkeypatch)
    assert m.merge_support() == 1
    rows = list(csv.DictReader(support.open()))
    assert rows[0]["human_label"] == "partial" and rows[0]["human_note"] == "n" and rows[0]["judge_label"] == "supported"
    assert rows[1]["human_label"] == "" and rows[1]["judge_label"] == "unsupported"
    agr = m.agreement()["support"]
    assert agr["scored"] == 1 and agr["exact_agreement"] == 0 and agr["disagreements"] == [("bt_P1", "0", "supported", "partial")]


def test_merge_support_refuses_a_bad_label_and_a_conflict(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, md_label="maybe")
    with pytest.raises(SystemExit):
        m.merge_support()
    _setup(tmp_path, monkeypatch, md_label="partial", csv_label="supported")
    with pytest.raises(SystemExit):
        m.merge_support()


def test_merge_reference_copies_confirmed_by_only(tmp_path, monkeypatch):
    _, ref = _setup(tmp_path, monkeypatch)
    (tmp_path / "reference" / "VERIFY_CHECKLIST_short.md").write_text(
        "## 1. P176543 seq 1, 2022-09-21 (ISR52926, Digital Nepal Acceleration)\nConfirmed by: Abhiyan Sainju, Nov 3 2026\nDiffers: \n")
    assert m.merge_reference() == 1
    assert json.loads(ref.read_text())["records"][0]["verified_by"] == "Abhiyan Sainju, Nov 3 2026"
    (tmp_path / "reference" / "VERIFY_CHECKLIST_short.md").write_text("## 1. P176543 seq 1, 2022 (x)\nConfirmed by: \nDiffers: \n")
    assert m.merge_reference() == 0


def test_kappa_perfect_and_none():
    assert m._kappa_linear([(0, 0), (1, 1), (2, 2)]) == 1.0
    assert m._kappa_linear([]) is None
