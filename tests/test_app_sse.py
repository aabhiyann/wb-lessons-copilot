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
