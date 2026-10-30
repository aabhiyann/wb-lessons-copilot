"""FastAPI backend for the Lessons Copilot.

# Plan (Step 0, hello world)
- GET  /api/health      liveness for Databricks Apps and for us.
- POST /api/ask         streams Server-Sent Events: fake step events, then one final `result` event.
                        Same wire format the real agent will use, so the frontend hook is built once.
- Static React build mounted last, so /api/* always wins over the catch-all.

The real graph replaces `fake_agent_events` in phase 07; nothing else here should need to change.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

STATIC_DIR = Path(__file__).resolve().parent / "static"
HEARTBEAT_SECONDS = 15  # proxies drop idle SSE connections; a comment line keeps them open
FAKE_STEP_SECONDS = 0.6  # slow enough to see the steps arrive one by one in the demo

app = FastAPI(title="World Bank Lessons Copilot", version="0.0.1")


class AskRequest(BaseModel):
    description: str = Field(min_length=1, max_length=5000)
    filters: dict = Field(default_factory=dict)
    as_of_date: date | None = None


def sse(event: str, data: dict) -> str:
    """One SSE frame. `data` is one JSON line, so the client never has to join multi-line payloads."""
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def fake_agent_events(request: AskRequest) -> AsyncIterator[str]:
    """Stand-in for the LangGraph run: the five graph steps, then a result shaped like AgentOutput."""
    steps = ["understand", "find_similar", "retrieve", "synthesize", "verify"]
    for index, step in enumerate(steps, start=1):
        await asyncio.sleep(FAKE_STEP_SECONDS)
        yield sse("step", {"step": step, "index": index, "total": len(steps),
                           "note": f"fake {step} for: {request.description[:60]}"})
    yield sse("result", {
        "fake": True,
        "findings": [{"type": "recurring_lesson", "text": "Hello from the Lessons Copilot (fake result).",
                      "basis": "interpretation", "citations": []}],
        "similar_projects": [],
        "how_made": {"model": "none (step 0)", "filters": request.filters, "as_of_date": request.as_of_date},
    })


async def with_heartbeat(events: AsyncIterator[str]) -> AsyncIterator[str]:
    """Interleave `: ping` comments when the agent is quiet. A comment line is ignored by SSE parsers."""
    iterator = events.__aiter__()
    while True:
        try:
            yield await asyncio.wait_for(iterator.__anext__(), timeout=HEARTBEAT_SECONDS)
        except asyncio.TimeoutError:
            yield ": ping\n\n"
        except StopAsyncIteration:
            return


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "version": app.version, "static_built": (STATIC_DIR / "index.html").exists()}


@app.post("/api/ask")
async def ask(request: AskRequest) -> StreamingResponse:
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
    return StreamingResponse(with_heartbeat(fake_agent_events(request)), media_type="text/event-stream", headers=headers)


# Mounted after the API routes on purpose: StaticFiles(html=True) serves index.html for unknown paths,
# which would shadow /api/* if it came first.
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
