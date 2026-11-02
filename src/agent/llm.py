"""One way to call the model (D12): OpenAI-compatible client against a Databricks serving endpoint, JSON
mode, Pydantic validation, and exactly one repair retry that feeds the validation error back.

The client is injectable (`chat=`) so tests pass a fake. Tokens and latency are logged and returned.
"""

from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, TypeVar

import mlflow
from pydantic import BaseModel, ValidationError

log = logging.getLogger("agent.llm")

MODEL = os.environ.get("WB_MODEL_ENDPOINT", "databricks-gpt-oss-120b")
FALLBACK_MODELS = ("databricks-llama-4-maverick", "databricks-meta-llama-3-3-70b-instruct")
PROMPT_DIR = Path(__file__).resolve().parent / "prompt_templates"

T = TypeVar("T", bound=BaseModel)


@dataclass
class LlmCall:
    model: str
    seconds: float
    prompt_tokens: int | None
    completion_tokens: int | None
    retried: bool
    raw: str


class LlmError(RuntimeError):
    pass


def load_prompt(name: str) -> tuple[str, str]:
    """Read prompt_templates/<name>.md. The first line is 'version: X'; the rest is the template."""
    text = (PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    first, _, body = text.partition("\n")
    version = first.split(":", 1)[1].strip() if first.lower().startswith("version") else "unversioned"
    return version, body.strip()


def _default_chat():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient().serving_endpoints.get_open_ai_client()


RATE_LIMIT_WAITS = (20, 40)   # seconds before the 2nd and 3rd try of a rate-limited call
LLM_TIMEOUT_SECONDS = 120     # one chat completion; synthesize on a 60k-char context takes 10 to 30 s (D44)
_sleep = time.sleep           # module-level so tests can replace it


def _is_rate_limit(error: Exception) -> bool:
    text = f"{type(error).__name__}: {error}"
    return getattr(error, "status_code", None) == 429 or "429" in text or "REQUEST_LIMIT_EXCEEDED" in text or "rate limit" in text.lower()


class Llm:
    def __init__(self, model: str = MODEL, chat=None, temperature: float = 0.0, max_tokens: int = 3000):
        self.model = model
        self._chat = chat
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.calls: list[LlmCall] = []

    @property
    def chat(self):
        if self._chat is None:
            self._chat = _default_chat()
        return self._chat

    def _complete(self, system: str, user: str) -> tuple[str, dict]:
        started = time.monotonic()
        for attempt, wait in enumerate(RATE_LIMIT_WAITS + (None,)):
            try:
                response = self.chat.chat.completions.create(
                    model=self.model, temperature=self.temperature, max_tokens=self.max_tokens,
                    response_format={"type": "json_object"}, timeout=LLM_TIMEOUT_SECONDS,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
                break
            except Exception as error:  # noqa: BLE001
                # The workspace's per-minute token limit is shared by every caller (a running eval starved the
                # deployed app on Nov 1). One or two short waits beat failing the whole run.
                if wait is None or not _is_rate_limit(error):
                    raise
                log.warning("llm %s rate limited (attempt %d), waiting %ss: %s", self.model, attempt + 1, wait, str(error)[:120])
                _sleep(wait)
        seconds = time.monotonic() - started
        content = response.choices[0].message.content or ""
        usage = getattr(response, "usage", None)
        meta = {"seconds": seconds, "prompt_tokens": getattr(usage, "prompt_tokens", None),
                "completion_tokens": getattr(usage, "completion_tokens", None)}
        log.info("llm %s %.1fs tokens=%s/%s", self.model, seconds, meta["prompt_tokens"], meta["completion_tokens"])
        return content, meta

    @mlflow.trace(span_type="LLM", name="llm_json")
    def json(self, schema: type[T], system: str, user: str) -> tuple[T, LlmCall]:
        """Ask for JSON matching `schema`; on a validation error retry once with the error text. The word
        'json' must appear in the messages for the endpoint's JSON mode. The Databricks endpoint only checks
        the user message (seen in the 05_agent run on Oct 31: a system-prompt mention was rejected with
        400 'messages must contain the word json'), so both messages say so."""
        system = system + "\n\nRespond with a single json object and nothing else."
        user = user + "\n\nAnswer as json."
        content, meta = self._complete(system, user)
        try:
            parsed = schema.model_validate_json(_strip_fences(content))
            call = LlmCall(self.model, meta["seconds"], meta["prompt_tokens"], meta["completion_tokens"], False, content)
            self.calls.append(call)
            return parsed, call
        except (ValidationError, ValueError) as error:
            repair = (f"{user}\n\nYour previous json answer failed validation:\n{str(error)[:1500]}\n"
                      f"Previous answer:\n{content[:3000]}\n\nReturn a corrected json object that matches the schema exactly.")
            content2, meta2 = self._complete(system, repair)
            try:
                parsed = schema.model_validate_json(_strip_fences(content2))
            except (ValidationError, ValueError) as error2:
                raise LlmError(f"model output failed validation twice: {str(error2)[:500]}") from error2
            call = LlmCall(self.model, meta["seconds"] + meta2["seconds"], _add(meta["prompt_tokens"], meta2["prompt_tokens"]),
                           _add(meta["completion_tokens"], meta2["completion_tokens"]), True, content2)
            self.calls.append(call)
            return parsed, call


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        text = text.rsplit("```", 1)[0]
    return text.strip()


def _add(a, b):
    return None if a is None and b is None else (a or 0) + (b or 0)


def schema_hint(schema: type[BaseModel]) -> str:
    """Compact JSON schema for the prompt (titles and defaults removed to save tokens)."""
    def prune(node):
        if isinstance(node, dict):
            return {k: prune(v) for k, v in node.items() if k not in ("title", "default")}
        if isinstance(node, list):
            return [prune(v) for v in node]
        return node
    return json.dumps(prune(schema.model_json_schema()), ensure_ascii=False)
