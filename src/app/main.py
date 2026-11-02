"""FastAPI backend for the Lessons Copilot (phase 07; D10, D13).

# Plan
- GET  /api/health       liveness plus which agent mode is active.
- GET  /api/filters      allowed filter values for the UI's selects (from gold_filter_values).
- POST /api/understand   proposed filters, scope and suggested related projects for the user to edit.
- POST /api/ask          streams Server-Sent Events: one `step` event per graph event, then one `result`
                         event with the AgentOutput. Heartbeat comments keep proxies from dropping the stream.
- Static React build mounted last, so /api/* always wins over the catch-all.

Agent mode: `WB_AGENT_MODE=real` (default when deployed) builds the LangGraph agent with the real toolbox
on first use; `fake` streams five fake steps (the Step 0 hello world, still used by the tests). The graph
is synchronous, so its generator runs in a worker thread and hands events to the event loop through a queue.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
from collections.abc import AsyncIterator, Iterator
from datetime import date
from pathlib import Path
from typing import Any, Callable

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

log = logging.getLogger("app")
STATIC_DIR = Path(__file__).resolve().parent / "static"
HEARTBEAT_SECONDS = 15  # proxies drop idle SSE connections; a comment line keeps them open
FAKE_STEP_SECONDS = 0.6  # slow enough to see the steps arrive one by one in the demo
AGENT_MODE = os.environ.get("WB_AGENT_MODE", "real")
STEP_ORDER = ["understand", "find_similar", "procurement", "retrieve", "history", "synthesize", "verify", "respond"]

app = FastAPI(title="World Bank Lessons Copilot", version="0.2.0")


PROJECT_ID_PATTERN = r"^P\d{6}$"


class AskRequest(BaseModel):
    description: str = Field(min_length=1, max_length=5000)
    filters: dict = Field(default_factory=dict)
    # Project ids reach SQL function arguments; the shape is checked here so a malformed id is a 422, not a query.
    related_project_ids: list[str] = Field(default_factory=list, max_length=10)
    as_of_date: date | None = None
    exclude_project_id: str | None = Field(default=None, pattern=PROJECT_ID_PATTERN)

    @field_validator("related_project_ids")
    @classmethod
    def _project_ids(cls, ids: list[str]) -> list[str]:
        bad = [i for i in ids if not re.fullmatch(PROJECT_ID_PATTERN, i or "")]
        if bad:
            raise ValueError(f"not World Bank project ids (P followed by six digits): {bad}")
        return ids


class UnderstandRequest(BaseModel):
    description: str = Field(min_length=1, max_length=5000)


def sse(event: str, data: dict) -> str:
    """One SSE frame. `data` is one JSON line, so the client never has to join multi-line payloads."""
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


# ---------------------------------------------------------------------------------------------
# Agent access (lazy, swappable in tests)
# ---------------------------------------------------------------------------------------------

_agent = None
_agent_lock = threading.Lock()
EXPERIMENT_URL: str | None = None   # the experiment's traces page, shown next to the trace id in the UI


def experiment_traces_url(host: str | None, experiment_id: str | None) -> str | None:
    """https://<workspace>/ml/experiments/<id>/traces, or None when either part is missing.
    Databricks Apps inject DATABRICKS_HOST without a scheme."""
    if not host or not experiment_id:
        return None
    host = host.strip().rstrip("/")
    if "://" not in host:
        host = "https://" + host
    return f"{host}/ml/experiments/{experiment_id}/traces"


def get_agent():
    """Build the real agent once, on first request (warehouse, index, model and filter values)."""
    global _agent, EXPERIMENT_URL
    if _agent is None:
        with _agent_lock:
            if _agent is None:
                import mlflow
                experiment = os.environ.get("WB_MLFLOW_EXPERIMENT")
                if experiment:
                    try:
                        mlflow.set_tracking_uri("databricks")
                        found = mlflow.set_experiment(experiment)
                        EXPERIMENT_URL = experiment_traces_url(os.environ.get("DATABRICKS_HOST"), getattr(found, "experiment_id", None))
                    except Exception as error:  # noqa: BLE001  tracing is observability, not the product
                        log.warning("mlflow experiment not set: %s", error)
                from src.agent.graph import Agent, default_toolbox
                _agent = Agent(default_toolbox())
    return _agent


def set_agent(agent) -> None:
    """Tests inject a fake agent with `stream`, `understand_only` and `box.filter_values`."""
    global _agent
    _agent = agent


async def fake_agent_events(request: AskRequest) -> AsyncIterator[str]:
    """Step 0 stand-in: the graph steps as fake events, then a result shaped like AgentOutput."""
    steps = ["understand", "find_similar", "retrieve", "synthesize", "verify"]
    for index, step in enumerate(steps, start=1):
        await asyncio.sleep(FAKE_STEP_SECONDS)
        yield sse("step", {"step": step, "index": index, "total": len(steps), "status": "done",
                           "note": f"fake {step} for: {request.description[:60]}"})
    yield sse("result", {
        "fake": True,
        "findings": [{"type": "recurring_lesson", "text": "Hello from the Lessons Copilot (fake result).",
                      "basis": "interpretation", "citations": []}],
        "similar_projects": [],
        "how_made": {"model": "none (step 0)", "filters": request.filters, "as_of_date": request.as_of_date},
    })


async def iterate_in_thread(make_iterator: Callable[[], Iterator[dict]]) -> AsyncIterator[dict]:
    """Run a synchronous generator in a worker thread; yield its items on the event loop as they arrive."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    done = object()

    def worker() -> None:
        try:
            for item in make_iterator():
                loop.call_soon_threadsafe(queue.put_nowait, item)
        except Exception as error:  # noqa: BLE001  surfaced to the client as an error event
            loop.call_soon_threadsafe(queue.put_nowait, {"type": "error", "message": f"{type(error).__name__}: {error}"})
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, done)

    threading.Thread(target=worker, daemon=True, name="agent-run").start()
    while True:
        item = await queue.get()
        if item is done:
            return
        yield item


async def real_agent_events(request: AskRequest) -> AsyncIterator[str]:
    agent = get_agent()
    make = lambda: agent.stream(request.description, filters=request.filters or None,  # noqa: E731
                                related_project_ids=request.related_project_ids or None,
                                as_of_date=request.as_of_date, exclude_project_id=request.exclude_project_id)
    index = 0
    async for item in iterate_in_thread(make):
        if item.get("type") == "step":
            index += 1
            step = item.get("step")
            yield sse("step", {"step": step, "index": index, "total": len(STEP_ORDER), "status": item.get("status"),
                               "note": item.get("detail"), "node": item.get("node"),
                               **{k: v for k, v in item.items() if k not in ("type", "step", "status", "detail", "node")}})
        elif item.get("type") == "result":
            output = item["output"]
            if EXPERIMENT_URL and isinstance(output.get("how_made"), dict):
                output["how_made"]["experiment_url"] = EXPERIMENT_URL
            yield sse("result", output)
        elif item.get("type") == "error":
            yield sse("error", {"message": item.get("message")})


async def with_heartbeat(events: AsyncIterator[str]) -> AsyncIterator[str]:
    """Interleave `: ping` comments when the agent is quiet. A comment line is ignored by SSE parsers."""
    # The pending read is kept as a task across pings. `asyncio.wait_for` would cancel it on timeout, and a
    # cancelled `__anext__` closes the async generator, so the first ping ended the stream with no result and no
    # error (seen twice on Nov 1: every clean capture had 0 pings, the two cut ones had exactly 1).
    iterator = events.__aiter__()
    pending = asyncio.ensure_future(iterator.__anext__())
    while True:
        done, _ = await asyncio.wait({pending}, timeout=HEARTBEAT_SECONDS)
        if not done:
            yield ": ping\n\n"
            continue
        try:
            item = pending.result()
        except StopAsyncIteration:
            return
        yield item
        pending = asyncio.ensure_future(iterator.__anext__())


# ---------------------------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------------------------

@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "version": app.version, "agent_mode": AGENT_MODE, "static_built": (STATIC_DIR / "index.html").exists()}


@app.get("/api/filters")
async def filters() -> dict[str, Any]:
    """Allowed values per field for the UI's selects: {field: [{value, label, n_projects}]}."""
    if AGENT_MODE != "real" and _agent is None:
        return {"global_practice": [], "region": [], "country": [], "instrument": []}
    try:
        values = (await asyncio.to_thread(get_agent)).box.filter_values
    except Exception as error:  # noqa: BLE001  a bare 500 hid the cause on the first deploy (service-principal grants)
        log.exception("filters failed")
        raise HTTPException(status_code=502, detail=f"{type(error).__name__}: {str(error)[:600]}") from error
    out: dict[str, list] = {}
    for row in values.rows:
        out.setdefault(row["field"], []).append({"value": row["value"], "label": row["label"], "n_projects": row["n_projects"]})
    for field in out:
        out[field].sort(key=lambda r: (-int(r["n_projects"] or 0), r["label"]))
    return out


@app.post("/api/understand")
async def understand(request: UnderstandRequest) -> dict:
    if AGENT_MODE != "real" and _agent is None:
        raise HTTPException(status_code=503, detail="agent is in fake mode")
    try:
        return await asyncio.to_thread(lambda: get_agent().understand_only(request.description))
    except Exception as error:  # noqa: BLE001
        log.exception("understand failed")
        raise HTTPException(status_code=502, detail=f"{type(error).__name__}: {error}") from error


@app.post("/api/ask")
async def ask(request: AskRequest) -> StreamingResponse:
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
    source = real_agent_events(request) if (AGENT_MODE == "real" or _agent is not None) else fake_agent_events(request)
    return StreamingResponse(with_heartbeat(source), media_type="text/event-stream", headers=headers)


# Mounted after the API routes on purpose: StaticFiles(html=True) serves index.html for unknown paths,
# which would shadow /api/* if it came first.
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
