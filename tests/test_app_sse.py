"""The SSE contract between backend and frontend: event order, final payload, health."""

import json

from fastapi.testclient import TestClient

from src.app import main


def parse_sse(body: str) -> list[tuple[str, dict]]:
    """Split a raw SSE body into (event, data) pairs, ignoring comment lines like ': ping'."""
    frames = []
    for block in body.strip().split("\n\n"):
        lines = [line for line in block.splitlines() if not line.startswith(":")]
        if not lines:
            continue
        event = next(line[len("event: "):] for line in lines if line.startswith("event: "))
        data = next(line[len("data: "):] for line in lines if line.startswith("data: "))
        frames.append((event, json.loads(data)))
    return frames


def test_health_reports_ok():
    client = TestClient(main.app)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_ask_streams_steps_then_one_result(monkeypatch):
    monkeypatch.setattr(main, "FAKE_STEP_SECONDS", 0)  # don't wait in tests
    monkeypatch.setattr(main, "AGENT_MODE", "fake")
    main.set_agent(None)
    client = TestClient(main.app)
    with client.stream("POST", "/api/ask", json={"description": "Nepal rural water supply"}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-cache"
        assert response.headers["x-accel-buffering"] == "no"
        frames = parse_sse("".join(response.iter_text()))

    events = [event for event, _ in frames]
    assert events == ["step"] * 5 + ["result"]
    assert [data["step"] for _, data in frames[:5]] == ["understand", "find_similar", "retrieve", "synthesize", "verify"]
    result = frames[-1][1]
    assert result["fake"] is True
    assert {"findings", "similar_projects", "how_made"} <= result.keys()


def test_ask_rejects_empty_description():
    client = TestClient(main.app)
    assert client.post("/api/ask", json={"description": ""}).status_code == 422


class FakeAgent:
    """Stands in for src.agent.graph.Agent: a sync generator of graph events, then the output."""
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []
        self.box = type("Box", (), {"filter_values": type("V", (), {"rows": [
            {"field": "global_practice", "value": "Water", "label": "Water", "n_projects": 5}]})()})()

    def stream(self, description, filters=None, related_project_ids=None, as_of_date=None, exclude_project_id=None):
        self.calls.append({"description": description, "filters": filters, "as_of_date": as_of_date,
                           "related_project_ids": related_project_ids, "exclude_project_id": exclude_project_id})
        yield {"type": "step", "node": "understand", "step": "understand", "status": "done", "detail": "in scope", "filters": {"global_practice": "Water"}}
        yield {"type": "step", "node": "find_similar", "step": "find_similar", "status": "relaxing", "detail": "2 close matches"}
        if self.fail:
            raise RuntimeError("warehouse unavailable")
        yield {"type": "result", "output": {"in_scope": True, "findings": [], "coverage": "incomplete", "similar_projects": [], "how_made": {}}}

    def understand_only(self, description):
        return {"in_scope": True, "filters": {"global_practice": "Water"}, "related_project_ids": [], "suggested_related_projects": []}


def test_real_mode_streams_graph_events_and_result(monkeypatch):
    monkeypatch.setattr(main, "AGENT_MODE", "real")
    agent = FakeAgent()
    main.set_agent(agent)
    client = TestClient(main.app)
    body = {"description": "Nepal rural water", "filters": {"global_practice": "Water"}, "as_of_date": "2024-06-30",
            "related_project_ids": ["P143036"]}
    with client.stream("POST", "/api/ask", json=body) as response:
        frames = parse_sse("".join(response.iter_text()))
    assert [e for e, _ in frames] == ["step", "step", "result"]
    assert frames[0][1]["step"] == "understand" and frames[0][1]["index"] == 1 and frames[0][1]["total"] == 8
    assert frames[1][1]["status"] == "relaxing" and frames[1][1]["note"] == "2 close matches"
    assert frames[2][1]["coverage"] == "incomplete"
    call = agent.calls[0]
    assert call["filters"] == {"global_practice": "Water"} and str(call["as_of_date"]) == "2024-06-30"
    assert call["related_project_ids"] == ["P143036"]
    main.set_agent(None)


def test_real_mode_agent_crash_becomes_error_event(monkeypatch):
    monkeypatch.setattr(main, "AGENT_MODE", "real")
    main.set_agent(FakeAgent(fail=True))
    client = TestClient(main.app)
    with client.stream("POST", "/api/ask", json={"description": "x"}) as response:
        frames = parse_sse("".join(response.iter_text()))
    assert [e for e, _ in frames] == ["step", "step", "error"]
    assert "warehouse unavailable" in frames[-1][1]["message"]
    main.set_agent(None)


def test_understand_and_filters_endpoints(monkeypatch):
    monkeypatch.setattr(main, "AGENT_MODE", "real")
    main.set_agent(FakeAgent())
    client = TestClient(main.app)
    assert client.post("/api/understand", json={"description": "Nepal water"}).json()["filters"] == {"global_practice": "Water"}
    assert client.get("/api/filters").json()["global_practice"][0]["value"] == "Water"
    main.set_agent(None)
    monkeypatch.setattr(main, "AGENT_MODE", "fake")
    assert client.post("/api/understand", json={"description": "x"}).status_code == 503


def test_heartbeat_pings_keep_the_stream_alive_until_the_result(monkeypatch):
    """A quiet gap longer than HEARTBEAT_SECONDS must produce pings and still deliver every later frame.
    The old wait_for-based wrapper closed the generator on the first ping (two cut streams on Nov 1)."""
    import asyncio

    monkeypatch.setattr(main, "HEARTBEAT_SECONDS", 0.05)

    async def slow_events():
        yield "event: step\ndata: {}\n\n"
        await asyncio.sleep(0.18)          # three or four heartbeats' worth of silence
        yield "event: result\ndata: {}\n\n"

    async def collect():
        return [frame async for frame in main.with_heartbeat(slow_events())]

    frames = asyncio.run(collect())
    assert frames[0].startswith("event: step") and frames[-1].startswith("event: result")
    assert frames.count(": ping\n\n") >= 2


def test_experiment_traces_url_adds_scheme_and_handles_missing_parts():
    assert main.experiment_traces_url("dbc-123.cloud.databricks.com", "42") == "https://dbc-123.cloud.databricks.com/ml/experiments/42/traces"
    assert main.experiment_traces_url("https://x.databricks.com/", "42") == "https://x.databricks.com/ml/experiments/42/traces"
    assert main.experiment_traces_url(None, "42") is None and main.experiment_traces_url("h", None) is None


def test_ask_rejects_malformed_project_ids():
    client = TestClient(main.app)
    bad = client.post("/api/ask", json={"description": "x", "related_project_ids": ["P1765"]})
    assert bad.status_code == 422 and "six digits" in bad.text
    bad2 = client.post("/api/ask", json={"description": "x", "exclude_project_id": "P176543'); DROP TABLE t; --"})
    assert bad2.status_code == 422
