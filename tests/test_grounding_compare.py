from eval.grounding_compare import draft_stats, summarize, thaw


def test_draft_stats_count_causal_wording_outside_interpretation():
    findings = [
        {"type": "success_factor", "basis": "documented", "text": "The PBF system was a key driver of the outcome."},
        {"type": "risk", "basis": "interpretation", "text": "One reading is that delays contributed to the cancellation."},
        {"type": "recurring_lesson", "basis": "documented", "text": "Projects that secured budgets were rated Satisfactory."},
    ]
    s = draft_stats(findings)
    assert s == {"n_findings": 3, "interpretation": 1, "interpretation_share": 0.333, "causal_wording": 2, "causal_wording_not_interpretation": 1}


def test_summary_keys_runs_by_version_and_repeat():
    runs = [
        {"id": "a", "version": "v1.1", "repeat": 1, "seconds": 10.0, "verification": {"passed": True},
         "findings": [{"type": "risk", "basis": "documented", "text": "x", "support": "supported"}, {"type": "design_question", "basis": "interpretation", "text": "y?", "support": "unsupported"}],
         "anticipation": {"gpt-oss-120b": {"score": 1}, "llama-3-3-70b": {"score": 2}}},
        {"id": "a", "version": "v1.2", "repeat": 1, "seconds": 12.0, "verification": {"passed": False},
         "findings": [{"type": "risk", "basis": "interpretation", "text": "because z", "support": "partial"}],
         "anticipation": {"gpt-oss-120b": {"score": 0}, "llama-3-3-70b": {"score": 1}}},
    ]
    s = summarize(runs)
    assert s["v1.1 rep 1"]["first_draft_pass"] == 1.0 and s["v1.1 rep 1"]["support_supported_share"] == 0.5 and s["v1.1 rep 1"]["support_supported_share_no_questions"] == 1.0
    assert s["v1.2 rep 1"]["interpretation_share"] == 1.0 and s["v1.2 rep 1"]["causal_wording_share"] == 1.0 and s["v1.2 rep 1"]["causal_not_interpretation"] == 0
    assert s["v1.1 rep 1"]["anticipation_llama-3-3-70b"] == 2.0 and s["v1.2 rep 1"]["anticipation_gpt-oss-120b"] == 0.0
    assert thaw({"as_of_date": "2022-07-01"})["as_of_date"].year == 2022
