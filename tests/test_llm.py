"""Llm client (src/agent/llm.py): a rate-limited call is retried after a wait, other errors are not."""

from types import SimpleNamespace

import pytest

from src.agent import llm as llm_module
from src.agent.llm import Llm


class FlakyChat:
    """Fails the first `failures` calls with the given error, then answers."""
    def __init__(self, failures: int, error: Exception):
        self.failures, self.error, self.calls = failures, error, 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": true}'))], usage=None)


def test_rate_limited_call_is_retried_after_a_wait(monkeypatch):
    waits = []
    monkeypatch.setattr(llm_module, "_sleep", waits.append)
    chat = FlakyChat(2, RuntimeError("Error code: 429 - REQUEST_LIMIT_EXCEEDED: Exceeded workspace output tokens per minute rate limit"))
    content, _ = Llm(model="fake", chat=chat)._complete("s", "u")
    assert content == '{"ok": true}' and chat.calls == 3 and waits == list(llm_module.RATE_LIMIT_WAITS)


def test_rate_limit_gives_up_after_the_configured_waits(monkeypatch):
    monkeypatch.setattr(llm_module, "_sleep", lambda s: None)
    chat = FlakyChat(10, RuntimeError("429 rate limit"))
    with pytest.raises(RuntimeError):
        Llm(model="fake", chat=chat)._complete("s", "u")
    assert chat.calls == len(llm_module.RATE_LIMIT_WAITS) + 1


def test_other_errors_are_not_retried(monkeypatch):
    monkeypatch.setattr(llm_module, "_sleep", lambda s: pytest.fail("must not wait"))
    chat = FlakyChat(1, RuntimeError("Error code: 400 - messages must contain the word json"))
    with pytest.raises(RuntimeError):
        Llm(model="fake", chat=chat)._complete("s", "u")
    assert chat.calls == 1


def test_every_completion_carries_a_timeout():
    seen = {}

    class Chat:
        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        def _create(self, **kwargs):
            seen.update(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))], usage=None)

    Llm(model="fake", chat=Chat())._complete("s", "u")
    assert seen["timeout"] == llm_module.LLM_TIMEOUT_SECONDS > 0
