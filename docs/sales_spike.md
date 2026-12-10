# Sales spike (S0-S3, D3, N1)

A deliberately small, dependency-free spike that proves the sales loop end to
end: extract intent, search the real catalogue, and compose a grounded answer.
It deliberately excludes promotions, admin actions, reviews, embeddings and
FastAPI.

## Layout

| Path | Purpose |
|---|---|
| `core/model.py` | `ChatModel` protocol, `OllamaModel`, `StubModel`, `ModelError`. |
| `services/intent.py` | `SalesIntent`, `extract_intent`, `intent_to_filters`. |
| `services/sales_answer.py` | Grounded answer composition and hallucinated-name checks. |
| `services/sales_spike.py` | `SalesSession` / `SalesReply`: the stateful sales turn. |
| `evaluation/vague_cases.jsonl` | Ten vague customer queries for retrieval evaluation. |
| `evaluation/baseline_vague.json` | Keyword-search baseline on the real database. |
| `notebooks/avero_spike.py` | Colab py:percent script, the source of truth. |
| `notebooks/avero_spike.ipynb` | Generated notebook (`scripts/make_notebook.py`). |

The Ollama client follows the current `POST /api/chat` contract documented at
<https://github.com/ollama/ollama/blob/main/docs/api.md#generate-a-chat-completion>
(also served at <https://docs.ollama.com/api>).

## Vague-query baseline

Run on the real `data/database/avero.db` with `keyword_search_fn`, `k=10`:

| Metric | Value |
|---|---:|
| Cases | 10 |
| `hit_at_k_rate` | 0.40 |
| Zero-result rate | 0.00 |
| Mean precision at k | 0.35 |
| Constraint violations | 0 |
| p95 latency | 450.9 ms |

Per case:

| Case | Hits | Hit@k | Precision@k |
|---|---:|---|---:|
| v01 | 10 | yes | 1.00 |
| v02 | 1 | no | 0.00 |
| v03 | 10 | yes | 0.90 |
| v04 | 4 | no | 0.00 |
| v05 | 10 | yes | 0.60 |
| v06 | 10 | no | 0.00 |
| v07 | 10 | yes | 1.00 |
| v08 | 10 | no | 0.00 |
| v09 | 10 | no | 0.00 |
| v10 | 10 | no | 0.00 |

## Decision rule

Embeddings (P4B) are justified when either:

- `hit_at_k_rate` is below **0.70**, or
- the zero-result rate is above **0.20**.

Otherwise embeddings are deferred.

**Decision:** embeddings are justified. The keyword baseline reaches only
**0.40** hit@k on vague queries (threshold 0.70), even though it never returns
zero results (0.00, below the 0.20 threshold). Keyword search finds products,
but often not the ones a vague customer description implies.

## Scope guardrails

No promotions, admin actions, reviews, embeddings or FastAPI were added. Repo
code uses only the standard library plus existing Pydantic/pandas
dependencies. Tests use `StubModel` and never require Ollama or the network.
