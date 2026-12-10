"""Chat-model interface and the two implementations used by the sales spike.

The HTTP client targets Ollama's ``POST /api/chat`` endpoint. The request shape
(``model``, ``messages``, ``stream``, ``options.temperature``,
``options.num_predict`` and the optional JSON-schema ``format``) follows the
current API documentation:
https://github.com/ollama/ollama/blob/main/docs/api.md#generate-a-chat-completion
(also served at https://docs.ollama.com/api).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Protocol

from core.exceptions import AveroError


class ModelError(AveroError):
    """Raised when a chat model cannot be reached or returns invalid output."""


class ChatModel(Protocol):
    """Minimal chat interface shared by real and stubbed models."""

    def chat(
        self,
        messages: list[dict[str, str]],
        json_schema: dict | None = None,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> str: ...


class OllamaModel:
    """Chat model backed by a locally running Ollama server."""

    def __init__(
        self,
        model: str,
        host: str = "http://localhost:11434",
        timeout_s: float = 120,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.timeout_s = timeout_s

    def chat(
        self,
        messages: list[dict[str, str]],
        json_schema: dict | None = None,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        if json_schema is not None:
            payload["format"] = json_schema

        request = urllib.request.Request(
            f"{self.host}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            response = urllib.request.urlopen(request, timeout=self.timeout_s)
            try:
                status = getattr(response, "status", None)
                if status is None:
                    getcode = getattr(response, "getcode", None)
                    if callable(getcode):
                        status = getcode()
                if isinstance(status, int) and status != 200:
                    raise ModelError(
                        f"Ollama returned HTTP {status} for {self.host}/api/chat"
                    )
                raw = response.read()
            finally:
                close = getattr(response, "close", None)
                if callable(close):
                    close()
        except ModelError:
            raise
        except urllib.error.HTTPError as exc:
            raise ModelError(
                f"Ollama returned HTTP {exc.code} for {self.host}/api/chat: "
                f"{exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise ModelError(
                f"Could not reach Ollama at {self.host}: {exc.reason}"
            ) from exc
        except TimeoutError as exc:
            raise ModelError(
                f"Ollama request to {self.host} timed out after {self.timeout_s}s"
            ) from exc
        except OSError as exc:
            raise ModelError(f"Ollama request to {self.host} failed: {exc}") from exc

        try:
            text = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
            data = json.loads(text)
        except (UnicodeDecodeError, ValueError) as exc:
            raise ModelError("Ollama returned a response that is not valid JSON") from exc

        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise ModelError(
                "Ollama response is missing the message.content field"
            ) from exc
        if not isinstance(content, str):
            raise ModelError("Ollama response message.content is not a string")
        return content


class StubModel:
    """Deterministic model used in tests; replays canned responses in order."""

    def __init__(self, responses: list[str]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self._next = 0

    def chat(
        self,
        messages: list[dict[str, str]],
        json_schema: dict | None = None,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> str:
        self.calls.append(
            {
                "messages": messages,
                "json_schema": json_schema,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        if self._next >= len(self.responses):
            raise ModelError(
                f"StubModel has no responses left (used {self._next} of "
                f"{len(self.responses)})"
            )
        response = self.responses[self._next]
        self._next += 1
        return response
