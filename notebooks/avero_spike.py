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

CODE_DIRS = ["core", "services", "evaluation", "scripts", "notebooks", "config"]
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
from core.database import connect, init_db
from services.intent import extract_intent
from services.sales_spike import SalesSession
from services.search_index import rebuild_search_index

conn = connect(WORK_ROOT / DB_RELATIVE)
init_db(conn)

fts_count = conn.execute("SELECT COUNT(*) FROM product_fts").fetchone()[0]
canonical_count = conn.execute(
    "SELECT COUNT(*) FROM product_canonical_listing"
).fetchone()[0]
print("product_fts rows:", fts_count)
print("product_canonical_listing rows:", canonical_count)
if fts_count == 0:
    report = rebuild_search_index(conn)
    print("Rebuilt search index:", report)

session = SalesSession(conn, model, country="GB")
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
default_country = "GB" if "GB" in countries else (countries[0] if countries else "GB")

state: dict[str, object] = {
    "country": default_country,
    "session": SalesSession(ui_conn, model, default_country),
}


def jsonable(value: object) -> object:
    return json.loads(json.dumps(value, default=str))


def respond(
    message: str, history: list[dict[str, str]] | None, country: str
) -> tuple[str, list[dict[str, str]], object]:
    history = list(history or [])
    if country != state["country"]:
        state["country"] = country
        state["session"] = SalesSession(ui_conn, model, country)
    active = state["session"]
    if not message.strip():
        return "", history, None

    reply = active.handle(message)
    history.append({"role": "user", "content": message})
    history.append({"role": "assistant", "content": reply.text})
    panel = jsonable(
        {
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
    state["session"] = SalesSession(ui_conn, model, country)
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
        label="Country",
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
