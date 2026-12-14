# %% Setup: mount Drive, copy code and the database, install extras.
MODEL_ID = "llama3.1:8b"  # Placeholder: swap for a current instruct tag from
# https://ollama.com/library that produces reliable JSON.
# Code-only copy from Drive. Keep the CSV/dataset out of /content.

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from google.colab import drive

drive.mount("/content/drive")

DRIVE_ROOT = Path("/content/drive/MyDrive/avero_spike")
WORK_ROOT = Path("/content/avero")
DB_RELATIVE = Path("data/database/avero.db")

CODE_DIRS = ["core", "services", "evaluation", "scripts", "notebooks", "config", "intelligence"]
CODE_FILES = ["main.py", "requirements.txt", "pytest.ini"]

if WORK_ROOT.exists():
    shutil.rmtree(WORK_ROOT)
WORK_ROOT.mkdir(parents=True, exist_ok=True)
for name in CODE_DIRS:
    source = DRIVE_ROOT / name
    if source.exists():
        shutil.copytree(source, WORK_ROOT / name)
for name in CODE_FILES:
    source = DRIVE_ROOT / name
    if source.exists():
        shutil.copy2(source, WORK_ROOT / name)
(WORK_ROOT / DB_RELATIVE).parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(DRIVE_ROOT / DB_RELATIVE, WORK_ROOT / DB_RELATIVE)

# Make imports resolve to /content/avero and use it as the working directory.
if str(WORK_ROOT) not in sys.path:
    sys.path.insert(0, str(WORK_ROOT))
os.chdir(WORK_ROOT)

try:
    import pydantic_settings  # noqa: F401
except ImportError:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "pydantic-settings"],
        check=False,
    )

try:
    import sentence_transformers  # noqa: F401
except ImportError:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "sentence-transformers"],
        check=False,
    )

print("Work directory:", Path.cwd())
print("Database:", (WORK_ROOT / DB_RELATIVE).stat().st_size, "bytes")

# %% Model: install and start Ollama, pull MODEL_ID, print the GPU.


def install_ollama() -> None:
    subprocess.run(
        "curl -fsSL https://ollama.com/install.sh | sh",
        shell=True,
        check=True,
    )


# Retry once with zstd installed, which some Colab images miss.
try:
    install_ollama()
except subprocess.CalledProcessError as exc:
    print("Ollama install failed; installing zstd and retrying:", exc)
    subprocess.run("apt-get update && apt-get install -y zstd", shell=True, check=True)
    install_ollama()

ollama_log = open("/content/ollama.log", "w")
server = subprocess.Popen(
    ["ollama", "serve"],
    stdout=ollama_log,
    stderr=subprocess.STDOUT,
)


def wait_for_ollama(timeout_s: int = 90) -> None:
    import socket
    import time
    import urllib.request

    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                "http://localhost:11434/api/tags", timeout=2
            ) as response:
                response.read()
            return
        except (OSError, socket.timeout):
            time.sleep(1)
    raise RuntimeError("Ollama API did not start in time")


wait_for_ollama()
subprocess.run(["ollama", "pull", MODEL_ID], check=True)
print("Ollama is serving", MODEL_ID)
if shutil.which("nvidia-smi") is None:
    raise RuntimeError("No GPU detected: nvidia-smi is not available")
print("GPU found:")
result = subprocess.run(["nvidia-smi"], capture_output=True, text=True)
print(result.stdout)

# %% Smoke test: one chat call and its latency.
import time

from core.model import OllamaModel

model = OllamaModel(MODEL_ID, timeout_s=600)

started = time.perf_counter()
smoke_reply = model.chat(
    [{"role": "user", "content": "Reply with the single word: ready"}],
    temperature=0,
    max_tokens=32,
)
elapsed_s = time.perf_counter() - started
print("Smoke reply:", smoke_reply)
print(f"Latency: {elapsed_s:.2f}s")

# %% Pipeline test: five sample messages through SalesSession.
import time

from core.database import connect, init_db
from intelligence.embeddings import (
    TEXT_TEMPLATE_VERSION,
    EmbeddingIndex,
    SentenceTransformerEmbedder,
    build_index,
)
from services.intent import extract_intent
from services.sales_spike import SalesSession
from services.search import SearchFilters, search_products
from services.search_index import rebuild_search_index

conn = connect(WORK_ROOT / DB_RELATIVE)
init_db(conn)

fts_count = conn.execute("SELECT COUNT(*) FROM product_fts").fetchone()[0]
canonical_count = conn.execute(
    "SELECT COUNT(*) FROM product_canonical_listing"
).fetchone()[0]
print("product_fts rows:", fts_count)
print("product_canonical_listing rows:", canonical_count)
if fts_count == 0 or canonical_count == 0:
    report = rebuild_search_index(conn)
    print("Rebuilt search index:", report)

# Use the E2 benchmark recommendation when available; otherwise a safe default.
EMBEDDING_RESULTS = DRIVE_ROOT / "evaluation" / "embedding_benchmark_results.json"
DEFAULT_EMBEDDING = {
    "model": "BAAI/bge-small-en-v1.5",
    "query_prefix": "Represent this sentence for searching relevant passages: ",
    "document_prefix": "",
    "min_similarity": 0.0,
}


def load_embedding_config() -> dict:
    if not EMBEDDING_RESULTS.exists():
        print("WARNING: benchmark results missing; using default embedding config")
        return dict(DEFAULT_EMBEDDING)
    payload = json.loads(EMBEDDING_RESULTS.read_text(encoding="utf-8"))
    model_name = payload.get("recommended_model")
    entry = next(
        (m for m in payload.get("models", []) if m.get("model_name") == model_name),
        None,
    )
    if entry is None:
        print("WARNING: recommended model missing from benchmark results; using default")
        return dict(DEFAULT_EMBEDDING)
    threshold = (
        entry.get("threshold_recommendation", {}).get("recommended_min_similarity")
        or 0.0
    )
    return {
        "model": model_name,
        "query_prefix": entry.get("query_prefix", ""),
        "document_prefix": entry.get("document_prefix", ""),
        "min_similarity": float(threshold),
    }


embedding_config = load_embedding_config()
print("Embedding config:", json.dumps(embedding_config, indent=2))
embedder = SentenceTransformerEmbedder(
    embedding_config["model"],
    query_prefix=embedding_config["query_prefix"],
    document_prefix=embedding_config["document_prefix"],
)
embedding_slug = "".join(
    ch if ch.isalnum() or ch in ("-", "_", ".") else "_"
    for ch in embedding_config["model"]
)
embedding_dir = WORK_ROOT / "data" / "embeddings" / embedding_slug

embedding_index = None
if (embedding_dir / "meta.json").is_file():
    try:
        embedding_index = EmbeddingIndex.load(embedding_dir)
    except ValueError as exc:
        print("Cached index unusable; rebuilding:", exc)
    else:
        if (
            embedding_index.meta.get("model") != embedding_config["model"]
            or embedding_index.meta.get("template_version") != TEXT_TEMPLATE_VERSION
            or embedding_index.meta.get("dim") != embedder.dim
        ):
            print("Cached index does not match the configured model; rebuilding")
            embedding_index = None
if embedding_index is None:
    embedding_index = build_index(conn, embedder, embedding_dir)
print(
    "Embedding index:",
    len(embedding_index.ids),
    "products, dim",
    embedding_index.vectors.shape[1],
)
hybrid = (embedder, embedding_index, float(embedding_config["min_similarity"]))

# Warm the OS file cache and SQLite page cache before the first sample message:
# read avero.db sequentially in 64 MB chunks, then run and discard three searches.
warmup_started = time.perf_counter()
with (WORK_ROOT / DB_RELATIVE).open("rb") as db_file:
    while db_file.read(64 * 1024 * 1024):
        pass
for warmup_query in ("desk lamp", "bookcase", "sofa"):
    search_products(conn, warmup_query, SearchFilters(country="GB"), limit=10)
warmup_seconds = time.perf_counter() - warmup_started
print(f"cache warm-up and 3 searches: {warmup_seconds:.2f} s")

session = SalesSession(conn, model, country="GB", hybrid=hybrid)
SAMPLE_MESSAGES = [
    "a desk lamp under \u00a330",
    "something cozy for a small bedroom",
    "keep my kids' toys tidy",
    "a place to sit and read",
    "make my balcony nice",
]

for message in SAMPLE_MESSAGES:
    session.reset()
    reply = session.handle(message)
    print("=" * 72)
    print("MESSAGE:", message)
    print("ROUTE:", reply.route)
    print("INTENT:", json.dumps(reply.intent.model_dump(mode="json"), indent=2))
    print("STATUS:", reply.intent_status)
    print("FILTERS:", reply.filters)
    print("HITS:", [hit.product_name for hit in reply.hits])
    print("ANSWER:", reply.text)
    print("UNGROUNDED:", reply.ungrounded)
    print("TIMINGS_MS:", json.dumps(reply.timings_ms, indent=2))

for probe in ["table", "coffee table", "wardrobe", "a rug for my living room", "lamp"]:
    probe_intent, probe_status = extract_intent(model, probe, default_country="GB")
    print(f"{probe} -> {probe_intent.query}, {probe_status}")

# %% Gradio chat: chatbot, country selector and a JSON inspection panel.
subprocess.run(
    [sys.executable, "-m", "pip", "install", "-q", "gradio"],
    check=False,
)

import sqlite3

import gradio as gr

ui_conn = sqlite3.connect(WORK_ROOT / DB_RELATIVE, check_same_thread=False)
ui_conn.row_factory = sqlite3.Row
ui_conn.execute("PRAGMA foreign_keys=ON")

countries = [
    str(row[0])
    for row in ui_conn.execute(
        "SELECT DISTINCT country FROM product_listings ORDER BY country"
    ).fetchall()
]
default_country = "GB"

state: dict[str, object] = {
    "country": default_country,
    "session": SalesSession(ui_conn, model, default_country, hybrid=hybrid),
}


def jsonable(value: object) -> object:
    return json.loads(json.dumps(value, default=str))


def respond(
    message: str, history: list[dict[str, str]] | None, country: str
) -> tuple[str, list[dict[str, str]], object]:
    history = list(history or [])
    if country != state["country"]:
        state["country"] = country
        state["session"] = SalesSession(ui_conn, model, country, hybrid=hybrid)
    active = state["session"]
    if not message.strip():
        return "", history, None

    reply = active.handle(message)
    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": reply.text})
    panel = jsonable(
        {
            "route": reply.route,
            "intent": reply.intent.model_dump(mode="json"),
            "intent_status": reply.intent_status,
            "filters": reply.filters,
            "retrieved_products": [hit.product_name for hit in reply.hits],
            "ungrounded": reply.ungrounded,
            "timings_ms": reply.timings_ms,
        }
    )
    return "", history, panel


def change_country(country: str) -> tuple[list[dict[str, str]], object]:
    state["country"] = country
    state["session"] = SalesSession(ui_conn, model, country, hybrid=hybrid)
    return [], None


with gr.Blocks(title="Avero sales spike") as demo:
    gr.Markdown("# Avero sales spike\nAsk for a product; the JSON panel shows the last turn.")
    chatbot = gr.Chatbot(label="Conversation")
    message_box = gr.Textbox(
        label="Your message",
        placeholder="e.g. a desk lamp under \u00a330",
    )
    country_dropdown = gr.Dropdown(
        choices=countries,
        value=default_country,
        label="Market (set by the shop in production)",
    )
    panel = gr.JSON(label="Last intent, filters, hits and timings")

    send = gr.Button("Send")
    send.click(
        respond,
        inputs=[message_box, chatbot, country_dropdown],
        outputs=[message_box, chatbot, panel],
    )
    message_box.submit(
        respond,
        inputs=[message_box, chatbot, country_dropdown],
        outputs=[message_box, chatbot, panel],
    )
    country_dropdown.change(
        change_country,
        inputs=country_dropdown,
        outputs=[chatbot, panel],
    )

demo.launch(share=True)
