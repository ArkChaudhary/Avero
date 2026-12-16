# Sales spike (S0-S3, D3, N1, P4B)

> Paused. See PRD Revision 1.3.

A small, dependency-free spike that proves the sales loop end to end: extract
intent, search the real catalogue (keyword or hybrid), and compose a grounded
answer. It deliberately excludes promotions, admin actions, reviews and FastAPI.
Embeddings/hybrid retrieval are included as the P4B path (exact NumPy index, no
FAISS).

## Layout

| Path | Purpose |
|---|---|
| `core/model.py` | `ChatModel` protocol, `OllamaModel`, `StubModel`, `ModelError`. |
| `intelligence/embeddings.py` | Embedding text builder and exact NumPy embedding index. |
| `intelligence/retrieval.py` | Hybrid keyword+vector retrieval (RRF fusion). |
| `services/intent.py` | `SalesIntent`, `extract_intent`, `intent_to_filters`, merge/flag rules. |
| `services/price_parse.py` | Deterministic price/currency parsing (`under`/`over`/`between`, currency guard). |
| `services/message_parse.py` | Deterministic flags (online-only, best-rated, smalltalk, injection, refinement). |
| `services/sales_answer.py` | Grounded answer composition and hallucinated/unsupported-claim checks. |
| `services/sales_spike.py` | `SalesSession` / `SalesReply`: the stateful sales turn. |
| `services/search.py` / `services/search_index.py` | Keyword search and FTS/canonical index build. |
| `evaluation/vague_cases.jsonl` | Ten vague customer queries for retrieval evaluation. |
| `evaluation/baseline_vague.json` | Keyword-search baseline on the real database. |
| `notebooks/avero_spike.py` | Colab py:percent script, the source of truth. |
| `notebooks/avero_spike.ipynb` | Generated notebook (`scripts/make_notebook.py`). |

The Ollama client follows the current `POST /api/chat` contract documented at
<https://github.com/ollama/ollama/blob/main/docs/api.md#generate-a-chat-completion>
(also served at <https://docs.ollama.com/api>).

## Current sales flow

`SalesSession.handle` runs: trim to 500 chars -> empty asks for clarification ->
parse deterministic flags -> injection canned reply (no model/search) -> smalltalk
canned reply (no model/search) -> refinement-only applies flags to the previous
intent with no model call (or asks if there is no previous intent) -> otherwise
`extract_intent` (model), then code overwrites flags/prices, enforces the session
market (country) and currency notice, remembers intent/shown hits, composes a
grounded answer, and returns a route in {`search`, `refinement`, `smalltalk`,
`injection`, `ask`}. Customer-visible facts are rendered by code from retrieved
rows.

## Notebook cell order (`avero_spike.ipynb`, generated from `avero_spike.py`)

1. **Setup** - mount Drive, copy code/DB into `/content/avero` (code-only copy;
   dataset/CSV stays out of `/content`), install extras (`pydantic-settings`,
   `sentence-transformers`), set working dir.
2. **Model** - install/start Ollama (retry with `zstd` if needed), wait for the
   API, `ollama pull MODEL_ID`, print GPU (`nvidia-smi` required).
3. **Smoke test** - one chat call and its latency.
4. **Pipeline test** - connect/init DB, rebuild the search index if empty, load
   embedding benchmark config (fallback to a safe default), load/build the
   embedding index, warm the DB/cache, run five sample messages through
   `SalesSession` (hybrid), and probe a few intent extractions.
5. **Gradio chat** - install Gradio, open a DB connection, build a chatbot +
   market selector + JSON inspection panel, wire `respond`/country change, launch
   with `share=True`.

The notebook is generated with `python scripts/make_notebook.py` (or
`python scripts/make_notebook.py notebooks/avero_spike.py notebooks/avero_spike.ipynb`).

## Drive folder layout and how to run

Expected Drive folder (`/content/drive/MyDrive/avero_spike/`):

- Code dirs copied into `/content/avero`: `core/`, `services/`, `evaluation/`,
  `scripts/`, `notebooks/`, `config/`, `intelligence/`.
- Code files: `main.py`, `requirements.txt`, `pytest.ini`.
- Database: `data/database/avero.db` (copied to `/content/avero/data/database/avero.db`).
- Optional: `evaluation/embedding_benchmark_results.json` (selects the embedding
  model/prefix/threshold; a safe default is used if missing).

Run: open `notebooks/avero_spike.ipynb` in Colab (GPU runtime), confirm `MODEL_ID`,
run cells in order. The Gradio cell launches a shared chat; the JSON panel shows
the last turn.

## Gradio behaviour and JSON panel

- The country dropdown defaults to `GB` and is labelled "Market (set by the shop
  in production)". Changing it resets the session for that market. (The market/
  currency is owned by the shop; the selector is a spike convenience.)
- The JSON panel shows the last turn: `route`, `intent`, `intent_status`,
  `filters`, `retrieved_products` (names), `ungrounded`, and `timings_ms`.

## Vague-query baseline (keyword, real DB)

Run on `data/database/avero.db` with keyword search, `k=10`
(`evaluation/baseline_vague.json`):

| Metric | Value |
|---|---:|
| Cases | 10 |
| `hit_at_k_rate` | 0.40 |
| Zero-result rate | 0.00 |
| Mean precision at k | 0.35 |
| Constraint violations | 0 |
| p95 latency | 450.9 ms |

Decision rule: embeddings (P4B) are justified when `hit_at_k_rate < 0.70` or the
zero-result rate is > 0.20. Keyword hit@10 was 0.40 (below 0.70) with zero-result
rate 0.00, so embeddings were justified (and implemented; see
`docs/execution_outcomes.md` for P4B results).

## M1 manual checklist

- [ ] Intent JSON valid for the sample/vague messages (query is product nouns,
      not a copied customer sentence; no prices/country invented by the model).
- [ ] Prices and links in replies match the database rows shown.
- [ ] Refinements keep the topic (`a cheaper one` / `only ones I can buy online`)
      without inventing a new query.
- [ ] `under`/`over`/currency wording is respected (no foreign-currency budget
      applied to the market; mismatch surfaced).
- [ ] `best rated` / `buy online` map to deterministic filters.
- [ ] No unsupported claims in reasons (no invented colours/materials/comparatives);
      unsuitable items are not forced.
- [ ] `thanks` / prompt-injection messages get the canned reply, not a product
      search.
- [ ] No duplicate product names in results.
- [ ] Latency acceptable after warm-up (re-measure; B0 warm-up added).