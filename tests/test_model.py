from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from core.exceptions import AveroError
from core.model import ModelError, OllamaModel, OpenAICompatibleModel, StubModel


class _FakeResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status
        self.closed = False

    def read(self) -> bytes:
        return self._body

    def close(self) -> None:
        self.closed = True


def _install_fake_urlopen(
    monkeypatch: pytest.MonkeyPatch, outcome: Any
) -> list[urllib.request.Request]:
    requests: list[urllib.request.Request] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float = 0) -> Any:
        requests.append(request)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return requests


def _ok_response(content: str) -> _FakeResponse:
    body = json.dumps({"message": {"role": "assistant", "content": content}})
    return _FakeResponse(body.encode("utf-8"))


def test_model_error_is_an_avero_error() -> None:
    assert issubclass(ModelError, AveroError)


def test_request_payload_without_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    requests = _install_fake_urlopen(monkeypatch, _ok_response("hello"))
    model = OllamaModel("llama3.1:8b", host="http://example.test:11434/")

    result = model.chat(
        [{"role": "user", "content": "hi"}], temperature=0.1, max_tokens=64
    )

    assert result == "hello"
    assert len(requests) == 1
    request = requests[0]
    assert request.full_url == "http://example.test:11434/api/chat"
    assert request.get_method() == "POST"
    payload = json.loads(request.data.decode("utf-8"))
    assert payload["model"] == "llama3.1:8b"
    assert payload["messages"] == [{"role": "user", "content": "hi"}]
    assert payload["stream"] is False
    assert payload["options"] == {"temperature": 0.1, "num_predict": 64}
    assert "format" not in payload


def test_request_payload_includes_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    requests = _install_fake_urlopen(monkeypatch, _ok_response("{}"))
    model = OllamaModel("llama3.1:8b")
    schema = {"type": "object", "properties": {}}

    model.chat([{"role": "user", "content": "hi"}], json_schema=schema)

    payload = json.loads(requests[0].data.decode("utf-8"))
    assert payload["format"] == schema
    assert payload["stream"] is False


def test_http_error_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(
        monkeypatch,
        urllib.error.HTTPError("http://x", 500, "boom", {}, io.BytesIO(b"")),
    )
    with pytest.raises(ModelError):
        OllamaModel("m").chat([{"role": "user", "content": "hi"}])


def test_non_200_response_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, _FakeResponse(b"{}", status=503))
    with pytest.raises(ModelError):
        OllamaModel("m").chat([{"role": "user", "content": "hi"}])


def test_url_error_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, urllib.error.URLError("no route"))
    with pytest.raises(ModelError):
        OllamaModel("m").chat([{"role": "user", "content": "hi"}])


def test_timeout_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, TimeoutError("slow"))
    with pytest.raises(ModelError):
        OllamaModel("m").chat([{"role": "user", "content": "hi"}])


def test_bad_json_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, _FakeResponse(b"not json"))
    with pytest.raises(ModelError):
        OllamaModel("m").chat([{"role": "user", "content": "hi"}])


def test_missing_keys_are_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, _FakeResponse(b'{"message": {}}'))
    with pytest.raises(ModelError):
        OllamaModel("m").chat([{"role": "user", "content": "hi"}])


def test_stub_model_replays_and_records_calls() -> None:
    model = StubModel(["first", "second"])
    messages = [{"role": "user", "content": "hi"}]

    assert model.chat(messages) == "first"
    assert model.chat(messages, temperature=0) == "second"

    assert len(model.calls) == 2
    assert model.calls[0]["messages"] == messages
    assert model.calls[0]["temperature"] == 0.2
    assert model.calls[1]["temperature"] == 0


def test_stub_model_raises_when_exhausted() -> None:
    model = StubModel(["only"])
    model.chat([{"role": "user", "content": "hi"}])
    with pytest.raises(ModelError):
        model.chat([{"role": "user", "content": "again"}])


def _openai_ok(content: str) -> _FakeResponse:
    body = json.dumps({"choices": [{"message": {"role": "assistant", "content": content}}]})
    return _FakeResponse(body.encode("utf-8"))


def test_openai_request_payload_and_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    requests = _install_fake_urlopen(monkeypatch, _openai_ok("hello"))
    model = OpenAICompatibleModel(
        "gpt-test", base_url="https://api.example.test/v1/", api_key="secret-key"
    )

    result = model.chat([{"role": "user", "content": "hi"}], temperature=0.1, max_tokens=64)

    assert result == "hello"
    req = requests[0]
    assert req.full_url == "https://api.example.test/v1/chat/completions"
    payload = json.loads(req.data.decode("utf-8"))
    assert payload["model"] == "gpt-test"
    assert payload["messages"] == [{"role": "user", "content": "hi"}]
    assert payload["temperature"] == 0.1
    assert payload["max_tokens"] == 64
    assert req.get_header("Authorization") == "Bearer secret-key"
    assert req.get_header("Content-type") == "application/json"


def test_openai_caps_max_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    requests = _install_fake_urlopen(monkeypatch, _openai_ok("ok"))
    model = OpenAICompatibleModel("gpt-test", "https://api.example.test/v1", "k", max_tokens_cap=100)
    model.chat([{"role": "user", "content": "hi"}], max_tokens=999)
    payload = json.loads(requests[0].data.decode("utf-8"))
    assert payload["max_tokens"] == 100


def test_openai_success(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, _openai_ok("  answer  "))
    model = OpenAICompatibleModel("gpt-test", "https://api.example.test/v1", "k")
    assert model.chat([{"role": "user", "content": "hi"}]) == "  answer  "


def test_openai_http_error_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(
        monkeypatch,
        urllib.error.HTTPError("http://x", 500, "boom", {}, io.BytesIO(b"")),
    )
    model = OpenAICompatibleModel("gpt-test", "https://api.example.test/v1", "k")
    with pytest.raises(ModelError) as err:
        model.chat([{"role": "user", "content": "hi"}])
    assert "500" in str(err.value)
    assert "k" not in str(err.value)


def test_openai_timeout_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, TimeoutError("slow"))
    model = OpenAICompatibleModel("gpt-test", "https://api.example.test/v1", "k")
    with pytest.raises(ModelError) as err:
        model.chat([{"role": "user", "content": "hi"}])
    assert "timed out" in str(err.value).lower()


def test_openai_malformed_missing_choices(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, _FakeResponse(b'{"oops": 1}'))
    model = OpenAICompatibleModel("gpt-test", "https://api.example.test/v1", "k")
    with pytest.raises(ModelError):
        model.chat([{"role": "user", "content": "hi"}])


def test_openai_malformed_bad_json(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_urlopen(monkeypatch, _FakeResponse(b"not json"))
    model = OpenAICompatibleModel("gpt-test", "https://api.example.test/v1", "k")
    with pytest.raises(ModelError):
        model.chat([{"role": "user", "content": "hi"}])


def test_openai_non_string_content_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    body = json.dumps({"choices": [{"message": {"content": {"no": "str"}}}]}).encode("utf-8")
    _install_fake_urlopen(monkeypatch, _FakeResponse(body))
    model = OpenAICompatibleModel("gpt-test", "https://api.example.test/v1", "k")
    with pytest.raises(ModelError):
        model.chat([{"role": "user", "content": "hi"}])
