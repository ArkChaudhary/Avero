from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from config.settings import settings
from core.logging_config import setup_logging
from core.model import ChatModel, OpenAICompatibleModel
from services.faq import FaqService, FaqSession

logger = logging.getLogger("avero")

MAX_MESSAGE_LEN = 500
DEFAULT_SESSION_TTL_S = 30 * 60
DEFAULT_MAX_SESSIONS = 1000
DEFAULT_RATE_LIMIT_PER_MINUTE = 20
DEFAULT_DAILY_MODEL_CALL_LIMIT = 1000


@dataclass
class _SessionEntry:
    session: FaqSession
    last_seen: float


class SessionStore:
    def __init__(self, *, ttl_s: int = DEFAULT_SESSION_TTL_S, max_sessions: int = DEFAULT_MAX_SESSIONS) -> None:
        self.ttl_s = ttl_s
        self.max_sessions = max_sessions
        self._items: dict[str, _SessionEntry] = {}
        self._lock = threading.Lock()

    def _prune_locked(self, now: float, *, keep: str | None = None) -> None:
        expired = [
            sid for sid, entry in self._items.items()
            if sid != keep and (now - entry.last_seen) > self.ttl_s
        ]
        for sid in expired:
            del self._items[sid]
        if len(self._items) > self.max_sessions:
            ordered = sorted(
                ((sid, e) for sid, e in self._items.items() if sid != keep),
                key=lambda kv: kv[1].last_seen,
            )
            to_drop = len(self._items) - self.max_sessions
            for sid, _ in ordered[:to_drop]:
                del self._items[sid]

    def get_or_create(self, session_id: str | None) -> tuple[str, FaqSession]:
        now = time.monotonic()
        with self._lock:
            self._prune_locked(now)
            if session_id and session_id in self._items:
                entry = self._items[session_id]
                entry.last_seen = now
                return session_id, entry.session
            new_id = uuid.uuid4().hex
            session = FaqSession()
            self._items[new_id] = _SessionEntry(session=session, last_seen=now)
            self._prune_locked(now, keep=new_id)
            return new_id, self._items[new_id].session

    def count(self) -> int:
        with self._lock:
            self._prune_locked(time.monotonic())
            return len(self._items)


class RateLimiter:
    def __init__(self, *, per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE, daily_limit: int = DEFAULT_DAILY_MODEL_CALL_LIMIT) -> None:
        self.per_minute = per_minute
        self.daily_limit = daily_limit
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._day: str | None = None
        self._daily_count = 0
        self._lock = threading.Lock()

    def _current_day(self) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime())

    def check_ip(self, ip: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        window = 60.0
        with self._lock:
            q = self._hits[ip]
            cutoff = now - window
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.per_minute:
                raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
            q.append(now)

    def check_and_count_global(self) -> None:
        day = self._current_day()
        with self._lock:
            if self._day != day:
                self._day = day
                self._daily_count = 0
            if self._daily_count >= self.daily_limit:
                raise HTTPException(status_code=429, detail="Service is busy. Please try again later.")
            self._daily_count += 1


def _client_ip(request: Request) -> str:
    # C5 will harden this to trust only the reverse proxy. For now use direct peer.
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def build_model_from_settings() -> OpenAICompatibleModel:
    api_key = (settings.model_api_key or "").strip()
    if not api_key:
        raise RuntimeError(
            "MODEL_API_KEY is missing. Set MODEL_API_KEY in the environment/.env before starting the FAQ app."
        )
    model_id = (settings.model_id or "").strip()
    if not model_id:
        raise RuntimeError(
            "MODEL_ID is missing. Set MODEL_ID in the environment/.env before starting the FAQ app."
        )
    return OpenAICompatibleModel(
        model=model_id,
        base_url=settings.model_base_url,
        api_key=api_key,
        timeout_s=30,
        max_tokens_cap=300,
    )


def create_app(
    *,
    model: ChatModel | None = None,
    content_dir: str | Path | None = None,
    web_dir: str | Path | None = None,
    session_ttl_s: int = DEFAULT_SESSION_TTL_S,
    max_sessions: int = DEFAULT_MAX_SESSIONS,
    rate_limit_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE,
    daily_model_call_limit: int = DEFAULT_DAILY_MODEL_CALL_LIMIT,
) -> Starlette:
    setup_logging()
    root = Path(__file__).resolve().parent
    resolved_web_dir = Path(web_dir) if web_dir is not None else root / "web"
    content_path = Path(content_dir) if content_dir is not None else root / "content"

    resolved_model = model if model is not None else build_model_from_settings()
    faq = FaqService(resolved_model, content_dir=content_path)
    sessions = SessionStore(ttl_s=session_ttl_s, max_sessions=max_sessions)
    limiter = RateLimiter(per_minute=rate_limit_per_minute, daily_limit=daily_model_call_limit)

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    async def chat(request: Request) -> JSONResponse:
        ip = _client_ip(request)
        limiter.check_ip(ip)

        try:
            payload = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid JSON body.")
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid JSON body.")

        session_id = payload.get("session_id")
        if session_id is not None and not isinstance(session_id, str):
            raise HTTPException(status_code=400, detail="session_id must be a string.")

        message = payload.get("message")
        if not isinstance(message, str):
            raise HTTPException(status_code=400, detail="message is required.")
        if len(message) > MAX_MESSAGE_LEN:
            raise HTTPException(status_code=422, detail="message is too long.")

        session_id, session = sessions.get_or_create(session_id)
        # only count model-consuming requests toward the global daily limit
        text = (message or "").strip()
        from services.message_parse import parse_flags
        flags = parse_flags(text[:MAX_MESSAGE_LEN]) if text else None
        will_call_model = bool(text) and flags is not None and not flags.injection and flags.smalltalk is None
        if will_call_model:
            limiter.check_and_count_global()

        result = faq.answer(message, session)
        # do not log message text
        logger.info("chat route=%s session=%s", result.route, session_id)
        return JSONResponse({"session_id": session_id, "reply": result.text, "route": result.route})

    async def index(_request: Request) -> FileResponse:
        index_path = resolved_web_dir / "index.html"
        if not index_path.exists():
            raise HTTPException(status_code=404, detail="Not found")
        return FileResponse(index_path)

    routes = [
        Route("/api/health", health, methods=["GET"]),
        Route("/api/chat", chat, methods=["POST"]),
        Route("/", index, methods=["GET"]),
    ]
    if resolved_web_dir.exists():
        routes.append(Mount("/static", app=StaticFiles(directory=resolved_web_dir), name="static"))

    app = Starlette(routes=routes)
    app.state.faq = faq
    app.state.sessions = sessions
    app.state.limiter = limiter
    app.state.model = resolved_model
    return app


def create_app_from_env() -> Starlette:
    """Build the app from environment settings. Fails clearly if model config is missing."""
    return create_app()


# Lazy app for `uvicorn main:app`. Does not build at import time so tests can
# import helpers without MODEL_API_KEY. Building happens on first real use.
class _LazyApp:
    def __init__(self) -> None:
        self._app: Starlette | None = None
        self._lock = threading.Lock()

    def _get(self) -> Starlette:
        if self._app is None:
            with self._lock:
                if self._app is None:
                    self._app = create_app_from_env()
        return self._app

    async def __call__(self, scope, receive, send):
        app = self._get()
        await app(scope, receive, send)


app = _LazyApp()


def main() -> None:
    setup_logging()
    # Fail fast with a clear message before starting the server.
    build_model_from_settings()
    logger.info("%s starting...", settings.app_name)
    logger.info("Environment: %s", settings.environment)
    # Run with: uvicorn main:app --host 0.0.0.0 --port 8000
    try:
        import uvicorn
    except Exception as exc:
        raise RuntimeError("uvicorn is required to run the server. Install dependencies from requirements.txt.") from exc
    uvicorn.run(create_app_from_env(), host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
