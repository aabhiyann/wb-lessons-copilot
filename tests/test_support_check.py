from eval.support_check import split_citations, summarize


def test_passage_and_structured_citations_are_told_apart():
    passages, structured = split_citations(["icrr:1:0", "proc:P000001", "bench:time_to_first_contract", "lesson:P1_PPAR_2021_01:0", "event:P176543:2"])
    assert passages == ["icrr:1:0", "lesson:P1_PPAR_2021_01:0"] and structured == ["proc:P000001", "bench:time_to_first_contract", "event:P176543:2"]


def test_summary_counts_shares_over_judged_findings_only():
    rows = [
        {"system": "full", "basis": "documented", "label": "supported"},
        {"system": "full", "basis": "documented", "label": "partial"},
        {"system": "full", "basis": "interpretation", "label": "unsupported"},
        {"system": "full", "basis": "observed", "label": "structured only"},
        {"system": "baseline", "basis": "documented", "label": "supported"},
    ]
    s = summarize(rows)
    assert s["full"]["findings"] == 4 and s["full"]["judged"] == 3 and s["full"]["structured_only"] == 1
    assert s["full"]["share_supported"] == round(1 / 3, 3) and s["full"]["share_supported_or_partial"] == round(2 / 3, 3)
    assert s["full"]["by_basis"]["documented"] == {"n": 2, "supported": 1, "partial": 1, "unsupported": 0}
    assert s["baseline"]["share_supported"] == 1.0
