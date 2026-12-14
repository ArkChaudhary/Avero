
# Avero

An intelligent business assistant designed to simplify business
operations, improve customer engagement, and support data-driven
decisions.

## Current Development Stage

Foundation setup.

## Technology Stack

- Python
- Pandas
- Pydantic
- SQLAlchemy
- SQLite
- FastAPI
- Pytest

## Project Modules

- Sales Agent: Product discovery and customer assistance.
- Reviews Agent: Review collection and analysis.
- Catalogue pipeline: Validated, idempotent imports and search-index refresh.
- Analyst Agent: Business analytics and insights.

## Quick start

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

- `docs/architecture.md` - architecture, layout, derived objects, and the sales
  message flow.
- `docs/sales_spike.md` - spike flow, notebook cell order, Drive layout, and the
  M1 checklist.
- `docs/execution_outcomes.md` - measured outcomes (E0 speed fix, P4B
  embeddings/hybrid, P4S spike findings).
- `docs/canonical_schema.md` / `docs/PRD.md` - data contract and product
  requirements.

## Development Principles

- Keep modules small and maintainable.
- Validate data before processing.
- Keep business logic separate from AI-generated responses.
- Require confirmation before administrative changes.
- Test functionality before integration.
