# Avero

An intelligent business assistant designed to simplify business
operations, improve customer engagement, and support data-driven
decisions.

## Current goal

Website FAQ chatbot first (PRD Revision 1.3): answer questions about company
policies and product descriptions from approved content files, served by one
FastAPI app with a hosted model. The paused sales/search work remains in the
repo but is not exposed.

## Current development stage

FAQ chatbot (C0-C5). Sales/search pipeline is paused (see `docs/sales_spike.md`).

## Technology stack

- Python
- FastAPI
- Pydantic / pydantic-settings
- Pytest

## Quick start (FAQ chatbot)

1. Copy `.env.example` to `.env` and set `MODEL_API_KEY` and `MODEL_ID` (and
   optionally `MODEL_BASE_URL`).

2. Run the API (one worker; in-memory sessions). The app fails at startup with a
   clear message if `MODEL_API_KEY`/`MODEL_ID` is missing:

   ```bash
   python main.py
   ```

   (Or `uvicorn main:app --host 0.0.0.0 --port 8000`.)

3. Open `http://localhost:8000/` for the chat widget, or use the API directly:
   `GET /api/health`, `POST /api/chat` with
   `{"session_id": "...", "message": "..."}`.

Run the fast test suite (no real model calls; API tests use `StubModel`):

```bash
python -m pytest -m "not slow" -q
```

## Existing sales/search pipeline (paused)

1. Create and activate a Python 3.10 virtual environment, then install
   dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` (defaults are enough for local runs).

3. Import the catalogue into the local SQLite DB (idempotent; uses the
   configured source CSV/DB paths):

   ```bash
   python scripts/import_catalogue.py
   ```

4. Build the search/canonical index (required for keyword + hybrid search):

   ```bash
   python scripts/build_search_index.py
   ```

5. Try a search from the CLI:

   ```bash
   python scripts/search_cli.py "desk" --country GB
   ```

6. Run the fast test suite (the one this repo uses by default):

   ```bash
   python -m pytest -m "not slow" -q
   ```

## Notebooks

- `notebooks/avero_spike.py` is the source-of-truth (py:percent) Colab script for
  the sales spike; `notebooks/avero_spike.ipynb` is generated from it with
  `python scripts/make_notebook.py`. The notebook runs the end-to-end sales loop
  (Ollama + search + optional hybrid embeddings) and a small Gradio chat.

## Documentation

- `docs/PRD.md` - product requirements (Revision 1.3 sets the current goal).
- `docs/architecture.md` - architecture, layout, and the FAQ/sales flows.
- `docs/sales_spike.md` - paused spike notes and M1 checklist.
- `docs/execution_outcomes.md` - measured outcomes (E0 speed fix, P4B
  embeddings/hybrid, P4S spike findings).
- `docs/canonical_schema.md` - data contract.

## Development principles

- Keep modules small and maintainable.
- Validate data before processing.
- Keep business logic separate from AI-generated responses.
- Never invent company policies, prices, or product facts.
- Test functionality before integration.