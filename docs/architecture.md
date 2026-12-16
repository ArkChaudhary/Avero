# Avero: Initial Architecture

## Design Principles

1. Modular architecture.
2. Python handles deterministic business logic.
3. AI handles language understanding and communication.
4. Structured data is the source of truth.
5. Customer and administrative permissions remain separate.

## Planned Components

- Agents: Sales, Reviews, Analyst (all paused, see PRD Revision 1.3).
- Intelligence: Retrieval, embeddings, recommendations.
- Services: Catalogue, orders, reviews, analytics.
- Core: Configuration, database, schemas, logging.

## Initial Infrastructure

- Database: SQLite
- API: FastAPI
- Data processing: Pandas
- Validation: Pydantic
- Testing: Pytest

## Layout

- `core/` - configuration, SQLite connection/migrations, schemas, logging, model client.
- `core/sql/` - versioned schema migrations (`001_init.sql`, `002_search.sql`, `003_fts_prefix.sql`).
- `intelligence/` - search/retrieval primitives: `embeddings.py` (embedding text + exact NumPy index) and `retrieval.py` (hybrid keyword+vector fusion).
- `services/` - deterministic business logic: catalogue import/mapping, search/index, price/flag parsing (`price_parse.py`, `message_parse.py`), intent extraction (`intent.py`), grounded answers (`sales_answer.py`), and the stateful sales turn (`sales_spike.py`).
- `evaluation/` - retrieval cases, evaluation runner, and measured baseline/benchmark JSON outputs.
- `notebooks/` - Colab spike source (`avero_spike.py`) and generated notebook (`avero_spike.ipynb`).
- `scripts/` - CLI entry points (import, search index, search CLI, notebook generation).

## Derived objects and index files

- `product_canonical_listing` - one row per product (country-agnostic canonical text/metadata) used to build search and embedding inputs.
- `product_fts` - FTS5 index over canonical product text, kept in sync with the canonical listing (rebuilt via `scripts/build_search_index.py` / `services.search_index.rebuild_search_index`).
- Schema v3 (`003_fts_prefix.sql`) adds the FTS5 prefix index `2 3 4` for faster prefix matching.
- Embedding index files (per model, under `data/embeddings/<model-slug>/`): `vectors.npy` (float32, L2-normalised), `ids.json` (product ids aligned to vector rows), and `meta.json` (model, template version, dim, count).

## Sales message flow

`SalesSession.handle` (services/sales_spike.py) processes one message in this order:

1. Trim the message to 500 characters.
2. Empty message -> return the clarifying `ASK_REPLY` (`route=ask`), no model call and no search.
3. Parse deterministic flags from the message (`parse_flags`).
4. Prompt injection -> return the canned injection reply (`route=injection`), no model call and no search.
5. Smalltalk -> return the canned smalltalk reply (`route=smalltalk`), no model call and no search.
6. Refinement-only (and a previous intent exists) -> apply flags to the previous intent with no model call (cheaper/pricier derived from the last shown hits, online-only/min-rating carried over), run search, and answer; if there is no previous intent, return `ASK_REPLY`.
7. Otherwise call `extract_intent` (model) to get a fresh intent, merge with previous context per code rules, then overwrite flags/prices from code and enforce the session market (country). If the message names a currency different from the market, surface a currency notice and drop the invented budget (do not convert).
8. If no usable constraint remains (no query/price/rating/online filter), return `ASK_REPLY`.
9. Run retrieval (`search_products`, or `hybrid_search` when a hybrid embedder/index is configured) using the intent query plus the original message as semantic text.
10. Compose a grounded answer from the retrieved hits, remember the intent and shown hits, and return a `SalesReply` with `route` in {`search`, `refinement`, `smalltalk`, `injection`, `ask`} and timings.

Rule: customer-visible facts (names, prices, currency, links, which items are shown) are rendered by code from retrieved catalogue rows; the model only supplies intent/choice text that is validated against those rows.

## Website FAQ chatbot

Flow: browser -> \POST /api/chat\ -> \services/faq.py\ -> hosted model behind \ChatModel\. Knowledge comes only from \content/*.md\, loaded at startup. No database or retrieval. Sessions are in memory, so run one worker. The sales flow is separate and not exposed.

- \services/faq.py\ - loads approved content (\content/policies.md\, \content/products.md\), removes TODO lines, answers via \ChatModel\ (last 3 exchanges), and falls back on model failure or ungrounded numbers/links. Empty/smalltalk/injection messages return canned replies with no model call.
- \content/\ - approved FAQ content (demo data). Content limit 30,000 characters (configurable); message limit 500 characters.
- `main.py` - Starlette app (ASGI) built from env settings. Endpoints: `GET /` serves `web/index.html`, `GET /api/health`, `POST /api/chat` (`{session_id?, message}` -> `{session_id, reply, route}`). Sessions are in-memory (TTL/cap), per-IP rate limit, global daily model-call limit. Message text is not logged. Fails at startup if `MODEL_API_KEY`/`MODEL_ID` is missing.
- `web/` - static site files: `index.html` (placeholder home + chat mount), `chat.js` (self-contained widget, DOM/textContent only, no innerHTML), `chat.css` (responsive layout).

## Database Tables

The schema is defined in `core/sql/001_init.sql` (plus search migrations in
`core/sql/002_search.sql` and `core/sql/003_fts_prefix.sql`) and applied by
`core/database.py`.

| Table | Purpose |
|---|---|
| `shops` | Avero shops that carry products. |
| `products` | Shared product identities, unique per `(source_system, source_product_id)`. |
| `product_listings` | Market-specific source rows (country, currency, price, URL, descriptions, and audit data). |
| `shop_products` | Which shared products are assigned to which shops. |
| `import_runs` | One row per import execution, including its JSON report. |
| `import_rejects` | Source rows rejected during an import, with row number and reason. |
| `product_canonical_listing` | One canonical listing per product for search/embedding text. |
| `product_fts` | FTS5 index over canonical listing text (prefix `2 3 4`, schema v3). |

Storage conventions:

- UUIDs are stored as `TEXT`.
- Timestamps are ISO-8601 UTC `TEXT`.
- Booleans are stored as `0`/`1`/`NULL`.
- JSON payloads are stored as `TEXT`.
- `price` is exact `Decimal` text and `price_num` is `REAL` for range queries.

Relationships:

- `product_listings.product_id` references `products.id`.
- `shop_products` references both `shops.id` and `products.id`.
- `import_rejects.run_id` references `import_runs.id`.