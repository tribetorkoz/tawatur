"""The boundary between tawatur and whatever model sits underneath it.

The cognitive layer never talks to a provider directly.  It asks for a
structured completion and gets back text plus provenance.  That keeps the
governance logic identical whether the base model is GPT, Claude, Gemini, a
local 7B, or a scripted fixture in a test.

Design notes:

* ``BaseLLMAdapter`` is abstract and tiny.  A new provider is ~40 lines.
* Providers are implemented with ``urllib`` so the core has no dependencies.
  If the provider is unreachable, the adapter raises ``AdapterUnavailable``
  and the caller degrades to the deterministic path rather than crashing.
* ``ScriptedAdapter`` is first-class, not a test hack.  The whole point of a
  deterministic-probabilistic layer is that the deterministic half must be
  testable without a model.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

__all__ = [
    "Message",
    "CompletionRequest",
    "CompletionResult",
    "BaseLLMAdapter",
    "ScriptedAdapter",
    "OpenAIAdapter",
    "AnthropicAdapter",
    "AdapterUnavailable",
    "AdapterError",
]


class AdapterError(RuntimeError):
    """The adapter failed in a way the caller cannot paper over."""


class AdapterUnavailable(AdapterError):
    """No model is reachable.  Callers should degrade deterministically."""


@dataclass(frozen=True, slots=True)
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True, slots=True)
class CompletionRequest:
    messages: tuple[Message, ...]
    temperature: float = 0.2
    max_tokens: int = 4096
    json_schema: Mapping[str, Any] | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def system(self) -> str:
        return "\n\n".join(m.content for m in self.messages if m.role == "system")

    @property
    def user(self) -> str:
        return "\n\n".join(m.content for m in self.messages if m.role == "user")


@dataclass(frozen=True, slots=True)
class CompletionResult:
    text: str
    model_id: str
    latency_ms: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    raw: Mapping[str, Any] | None = None
    #: Adapter-reported cost in abstract "budget units".  The controller uses
    #: this as ``Cost_t(a|G)``; when a provider reports nothing, we fall back
    #: to a token-count proxy.
    cost: float | None = None

    def json(self) -> Any:
        return parse_json_loose(self.text)


def parse_json_loose(text: str) -> Any:
    """Parse JSON that a model wrapped in prose or fences.

    Models routinely emit ```json fences or a sentence before the object.
    Failing the whole run over that would make the layer brittle for no
    epistemic gain, so we recover the outermost object/array.
    """
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    if text.startswith("```"):
        body = text.split("```")
        for chunk in body:
            chunk = chunk.strip()
            if chunk.startswith("json"):
                chunk = chunk[4:].strip()
            if chunk.startswith("{") or chunk.startswith("["):
                try:
                    return json.loads(chunk)
                except json.JSONDecodeError:
                    continue

    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue

    raise AdapterError("model output contained no parseable JSON")


class BaseLLMAdapter(ABC):
    """Plug any model in here.

    Subclasses must be honest about ``model_id`` and ``is_available``: the
    lattice records provenance, and a wrong provenance string is a lie in the
    audit trail.
    """

    #: Rough cost per 1k completion tokens, in budget units.  Overridden.
    cost_per_1k_tokens: float = 0.0

    @property
    @abstractmethod
    def model_id(self) -> str:
        """Stable identifier recorded against every graded claim."""

    @abstractmethod
    def complete(self, request: CompletionRequest) -> CompletionResult:
        """Return a completion or raise ``AdapterError``."""

    def is_available(self) -> bool:
        """Cheap probe used before a run.  Never raises."""
        return True

    def _estimate_cost(self, result: CompletionResult) -> float:
        if result.cost is not None:
            return result.cost
        tokens = (result.completion_tokens or 0) + (result.prompt_tokens or 0)
        if tokens == 0:
            tokens = max(1, len(result.text) // 4)
        return (tokens / 1000.0) * self.cost_per_1k_tokens

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return f"<{type(self).__name__} model_id={self.model_id!r}>"


# ---------------------------------------------------------------------------
# Scripted adapter -- deterministic, used by tests and by offline demos
# ---------------------------------------------------------------------------


class ScriptedAdapter(BaseLLMAdapter):
    """Returns canned responses in order, matched by a predicate if given.

    This is how the suite proves the governance layer behaves identically
    with a model that always says the same thing.  It is also the adapter you
    use to reproduce a bug report.
    """

    def __init__(
        self,
        responses: Sequence[str] | Callable[[CompletionRequest], str],
        *,
        model_id: str = "scripted",
        cost_per_call: float = 0.01,
    ) -> None:
        self._responses = responses
        self._model_id = model_id
        self._cost_per_call = cost_per_call
        self._index = 0
        self.calls: list[CompletionRequest] = []

    @property
    def model_id(self) -> str:
        return self._model_id

    def complete(self, request: CompletionRequest) -> CompletionResult:
        self.calls.append(request)
        started = time.perf_counter()

        if callable(self._responses):
            text = self._responses(request)
        else:
            if self._index >= len(self._responses):
                raise AdapterUnavailable(
                    f"scripted adapter exhausted after {len(self._responses)} response(s)"
                )
            text = self._responses[self._index]
            self._index += 1

        return CompletionResult(
            text=text,
            model_id=self._model_id,
            latency_ms=(time.perf_counter() - started) * 1000.0,
            cost=self._cost_per_call,
        )


# ---------------------------------------------------------------------------
# HTTP providers
# ---------------------------------------------------------------------------


def _post_json(url: str, payload: Mapping[str, Any], headers: Mapping[str, str], *, timeout: float) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=dict(headers), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # pragma: no cover - network
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise AdapterError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:  # pragma: no cover - network
        raise AdapterUnavailable(f"cannot reach {url}: {exc.reason}") from exc


class OpenAIAdapter(BaseLLMAdapter):
    """Chat Completions over plain HTTPS.  No SDK required."""

    cost_per_1k_tokens = 0.6

    def __init__(
        self,
        model: str = "gpt-4.1-mini",
        *,
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1/chat/completions",
        timeout: float = 60.0,
    ) -> None:
        self.model = model
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self._url = base_url
        self._timeout = timeout

    @property
    def model_id(self) -> str:
        return f"openai:{self.model}"

    def is_available(self) -> bool:
        return bool(self._api_key)

    def complete(self, request: CompletionRequest) -> CompletionResult:
        if not self._api_key:
            raise AdapterUnavailable("OPENAI_API_KEY is not set")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.json_schema is not None:
            payload["response_format"] = {"type": "json_object"}

        started = time.perf_counter()
        body = _post_json(
            self._url,
            payload,
            {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
            timeout=self._timeout,
        )
        latency = (time.perf_counter() - started) * 1000.0
        choice = body.get("choices", [{}])[0]
        usage = body.get("usage", {})
        return CompletionResult(
            text=choice.get("message", {}).get("content", ""),
            model_id=self.model_id,
            latency_ms=latency,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            raw=body,
        )


class AnthropicAdapter(BaseLLMAdapter):
    """Messages API over plain HTTPS."""

    cost_per_1k_tokens = 0.8

    def __init__(
        self,
        model: str = "claude-sonnet-4-20250514",
        *,
        api_key: str | None = None,
        base_url: str = "https://api.anthropic.com/v1/messages",
        timeout: float = 60.0,
    ) -> None:
        self.model = model
        self._api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self._url = base_url
        self._timeout = timeout

    @property
    def model_id(self) -> str:
        return f"anthropic:{self.model}"

    def is_available(self) -> bool:
        return bool(self._api_key)

    def complete(self, request: CompletionRequest) -> CompletionResult:
        if not self._api_key:
            raise AdapterUnavailable("ANTHROPIC_API_KEY is not set")
        payload: dict[str, Any] = {
            "model": self.model,
            "system": request.system,
            "messages": [
                {"role": m.role, "content": m.content}
                for m in request.messages
                if m.role in {"user", "assistant"}
            ],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }

        started = time.perf_counter()
        body = _post_json(
            self._url,
            payload,
            {
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            timeout=self._timeout,
        )
        latency = (time.perf_counter() - started) * 1000.0
        blocks = body.get("content", [])
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = body.get("usage", {})
        return CompletionResult(
            text=text,
            model_id=self.model_id,
            latency_ms=latency,
            prompt_tokens=usage.get("input_tokens"),
            completion_tokens=usage.get("output_tokens"),
            raw=body,
        )
