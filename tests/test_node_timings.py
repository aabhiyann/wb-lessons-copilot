from eval.node_timings import node_durations


def test_node_durations_are_gaps_between_events_and_name_the_retry():
    steps = [
        {"step": "find_similar", "status": "relaxing", "elapsed_s": 1.0},
        {"step": "find_similar", "status": "done", "elapsed_s": 2.5},
        {"step": "procurement", "status": "done", "elapsed_s": 4.0},
        {"step": "synthesize", "status": "done", "elapsed_s": 30.0},
        {"step": "verify", "status": "retry", "elapsed_s": 30.2},
        {"step": "synthesize", "status": "done", "elapsed_s": 60.0},
        {"step": "verify", "status": "passed", "elapsed_s": 60.1},
    ]
    d = node_durations(steps)
    assert list(d.items()) == [("find_similar", 2.5), ("procurement", 1.5), ("synthesize", 26.0), ("verify", 0.2),
                               ("synthesize (attempt 2)", 29.8), ("verify (attempt 2)", 0.1), ("total", 60.1)]
