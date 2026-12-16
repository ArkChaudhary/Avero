from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from core.model import StubModel
from main import RateLimiter, SessionStore, build_model_from_settings, create_app


def _write_content(dir_path: Path) -> Path:
    dir_path.mkdir(parents=True, exist_ok=True)
    (dir_path / "policies.md").write_text(
        "# Company policies\n## Contact\n- Email: support@example.com\n- WhatsApp: +91 00000 00000\n## Returns\n- Unused products can be returned within 7 days of delivery.\n",
        encoding="utf-8",
    )
    (dir_path / "products.md").write_text(
        "# Products\n## Kitchen\n| Product | Material | Size | What it is for |\n|---|---|---|---|\n| Soup spoon | Stainless steel | 18 cm | Serving soup |\n",
        encoding="utf-8",
    )
    return dir_path


def _make_client(tmp_path: Path, responses: list[str] | None = None, **kwargs):
    content = _write_content(tmp_path / "content")
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<h1>Avero</h1>", encoding="utf-8")
    model = StubModel(responses or [])
    app = create_app(model=model, content_dir=content, web_dir=web, **kwargs)
    return TestClient(app), model


def test_health(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_index_served(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    r = client.get("/")
    assert r.status_code == 200
    assert "Avero" in r.text


def test_chat_empty_returns_ask_and_session_id(tmp_path: Path) -> None:
    client, model = _make_client(tmp_path)
    r = client.post("/api/chat", json={"message": "   "})
    assert r.status_code == 200
    data = r.json()
    assert data["route"] == "ask"
    assert data["reply"]
    assert len(data["session_id"]) >= 16
    assert model.calls == []


def test_chat_smalltalk_no_model_call(tmp_path: Path) -> None:
    client, model = _make_client(tmp_path)
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.status_code == 200
    assert r.json()["route"] == "smalltalk"
    assert model.calls == []


def test_chat_answer_uses_model(tmp_path: Path) -> None:
    client, model = _make_client(tmp_path, responses=["Returns are accepted within 7 days."])
    r = client.post("/api/chat", json={"message": "What is the return policy?"})
    assert r.status_code == 200
    data = r.json()
    assert data["route"] == "answer"
    assert "7 days" in data["reply"]
    assert len(model.calls) == 1


def test_two_sessions_do_not_share_history(tmp_path: Path) -> None:
    client, model = _make_client(
        tmp_path,
        responses=[
            "Returns are accepted within 7 days.",
            "Contact support@example.com for help.",
            "Returns are accepted within 7 days for unused products.",
            "The Soup spoon is stainless steel.",
        ],
    )
    r1 = client.post("/api/chat", json={"message": "What is the return policy?"})
    s1 = r1.json()["session_id"]
    r2 = client.post("/api/chat", json={"message": "How do I contact you?"})
    s2 = r2.json()["session_id"]
    assert s1 != s2

    # follow-up on session 1 should include only session 1 history
    r1b = client.post("/api/chat", json={"session_id": s1, "message": "How long again?"})
    assert r1b.status_code == 200
    # 3rd model call (index 2) corresponds to r1b
    third_call_msgs = model.calls[2]["messages"]
    contents = [m["content"] for m in third_call_msgs if m["role"] in {"user", "assistant"}]
    assert "What is the return policy?" in contents
    assert "How do I contact you?" not in contents

    # follow-up on session 2 should not see session 1
    r2b = client.post("/api/chat", json={"session_id": s2, "message": "What material is it?"})
    assert r2b.status_code == 200
    fourth_call_msgs = model.calls[3]["messages"]
    contents2 = [m["content"] for m in fourth_call_msgs if m["role"] in {"user", "assistant"}]
    assert "How do I contact you?" in contents2
    assert "What is the return policy?" not in contents2


def test_unknown_session_gets_new_id(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    r = client.post("/api/chat", json={"session_id": "nonexistent", "message": "hello"})
    assert r.status_code == 200
    assert r.json()["session_id"] != "nonexistent"


def test_message_too_long_rejected(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    r = client.post("/api/chat", json={"message": "a" * 501})
    assert r.status_code == 422


def test_per_ip_rate_limit(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path, rate_limit_per_minute=2)
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 200
    assert client.post("/api/chat", json={"message": "hello"}).status_code == 200
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.status_code == 429


def test_global_daily_model_call_limit(tmp_path: Path) -> None:
    client, model = _make_client(
        tmp_path,
        responses=["Returns are accepted within 7 days."] * 5,
        daily_model_call_limit=1,
    )
    r1 = client.post("/api/chat", json={"message": "What is the return policy?"})
    assert r1.status_code == 200
    r2 = client.post("/api/chat", json={"message": "Tell me about returns"})
    assert r2.status_code == 429
    # only 1 model call was made
    assert len(model.calls) == 1


def test_session_store_caps_and_expires() -> None:
    store = SessionStore(ttl_s=10, max_sessions=2)
    s1, _ = store.get_or_create(None)
    s2, _ = store.get_or_create(None)
    s3, _ = store.get_or_create(None)
    assert store.count() == 2
    # oldest (s1) should be gone
    s1_again, _ = store.get_or_create(s1)
    assert s1_again != s1

    # expiry
    store2 = SessionStore(ttl_s=-1, max_sessions=10)
    sid, _ = store2.get_or_create(None)
    sid2, _ = store2.get_or_create(sid)
    assert sid2 != sid


def test_build_model_from_settings_requires_key(monkeypatch) -> None:
    from config.settings import settings as real_settings
    monkeypatch.setattr(real_settings, "model_api_key", "")
    monkeypatch.setattr(real_settings, "model_id", "gpt-test")
    with pytest.raises(RuntimeError, match="MODEL_API_KEY"):
        build_model_from_settings()


def test_build_model_from_settings_requires_model_id(monkeypatch) -> None:
    from config.settings import settings as real_settings
    monkeypatch.setattr(real_settings, "model_api_key", "secret")
    monkeypatch.setattr(real_settings, "model_id", "")
    with pytest.raises(RuntimeError, match="MODEL_ID"):
        build_model_from_settings()
