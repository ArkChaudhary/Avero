# %% [markdown]
# # Avero embedding benchmark (Colab)
#
# Benchmarks small sentence-transformer embedding models on the real Avero catalogue and
# evaluates retrieval quality on the existing `evaluation/retrieval_cases.jsonl` (35 cases)
# and `evaluation/vague_cases.jsonl` (10 cases).
#
# **What it does**
# - Loads the real `avero.db` catalogue and builds the canonical embedding text per product.
# - Encodes the catalogue with each candidate model (document vectors, L2-normalized).
# - Runs vector-only retrieval with the same hard filters as `services/search.py`, then scores
#   hit@k / precision@10 / zero-result rate / constraint violations using the same relevance
#   rules as `evaluation/retrieval_eval.py`.
# - Probes out-of-domain and vague queries to recommend a `min_similarity` threshold for hybrid search.
# - Writes `evaluation/embedding_benchmark_results.json` to Drive and prints a paste-back summary.
#
# **Before running**
# 1. Upload this repo to Google Drive at `MyDrive/avero_spike` (same layout as this notebook expects:
#    `data/database/avero.db`, `evaluation/*.jsonl`, `intelligence/`, `services/`, `core/`, etc.).
# 2. Runtime -> Change runtime type -> GPU (T4 is enough). CPU also works, just slower.
# 3. Run all cells from top to bottom.
#
# **Outputs (written to Drive)**
# - `MyDrive/avero_spike/evaluation/embedding_benchmark_results.json`
# - Cached vectors under `/content/avero/data/embeddings/<model>/` (local to the Colab VM; re-run reuses them).
#
# This notebook does **not** fabricate numbers; every metric is computed from the actual model run.

# %% [markdown]
# ## 1) Setup: mount Drive, copy repo + DB, install deps
# Edit `DRIVE_ROOT` only if your Drive folder name differs.

# %%
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from google.colab import drive

drive.mount("/content/drive")

DRIVE_ROOT = Path("/content/drive/MyDrive/avero_spike")
WORK_ROOT = Path("/content/avero")
DB_RELATIVE = Path("data/database/avero.db")

# Code-only copy from Drive (keep CSV/dataset out of /content). Includes intelligence for embeddings.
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

# Install sentence-transformers (pulls torch on Colab if missing). Quiet to keep output readable.
try:
    import sentence_transformers  # noqa: F401
    print("sentence-transformers already installed:", sentence_transformers.__version__)
except ImportError:
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "sentence-transformers"],
        check=True,
    )
    import sentence_transformers  # noqa: F401
    print("installed sentence-transformers:", sentence_transformers.__version__)

import numpy as np
import torch

print("Work directory:", Path.cwd())
print("Database:", (WORK_ROOT / DB_RELATIVE).stat().st_size, "bytes")
print("Python:", sys.version.split()[0])
print("torch:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
    print("GPU memory (GB):", round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 2))
else:
    print("GPU: none (CPU run will be slower but fine)")

# %% [markdown]
# ## 2) Load data, cases, baselines
# Builds the canonical embedding text per product (via `build_embedding_texts`) and loads
# the evaluation cases + keyword baselines for comparison.

# %%
from core.database import connect

from intelligence.embeddings import (
    EmbeddingIndex,
    SentenceTransformerEmbedder,
    TEXT_TEMPLATE_VERSION,
    build_embedding_texts,
    build_index,
)

conn = connect(WORK_ROOT / DB_RELATIVE)

# Canonical embedding texts (one per product), sorted for determinism.
product_texts = build_embedding_texts(conn)
product_ids = sorted(product_texts)
texts = [product_texts[pid] for pid in product_ids]
print(f"products with embedding text: {len(product_ids)} (template={TEXT_TEMPLATE_VERSION})")
for pid in product_ids[:3]:
    print("-", pid, "->", product_texts[pid][:160].replace("\n", " ") + ("..." if len(product_texts[pid]) > 160 else ""))


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        print(f"WARNING: missing cases file: {path}")
        return []
    lines = [line for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    return [json.loads(line) for line in lines]


retrieval_cases = load_jsonl(WORK_ROOT / "evaluation" / "retrieval_cases.jsonl")
vague_cases = load_jsonl(WORK_ROOT / "evaluation" / "vague_cases.jsonl")
print(f"retrieval cases: {len(retrieval_cases)}")
print(f"vague cases: {len(vague_cases)}")


def load_baseline(path: Path) -> dict | None:
    if not path.exists():
        print(f"WARNING: baseline not found (comparison will be skipped): {path}")
        return None
    return json.loads(path.read_text(encoding="utf-8"))


baseline_retrieval = load_baseline(WORK_ROOT / "evaluation" / "baseline_retrieval.json")
baseline_vague = load_baseline(WORK_ROOT / "evaluation" / "baseline_vague.json")
if baseline_retrieval:
    print("baseline retrieval hit@k:", baseline_retrieval.get("aggregate", {}).get("hit_at_k_rate"))
if baseline_vague:
    print("baseline vague hit@k:", baseline_vague.get("aggregate", {}).get("hit_at_k_rate"))

# %% [markdown]
# ## 3) Product metadata + candidate-filter helper
# Vector retrieval is scored **after** applying the same hard filters as keyword search
# (`services/search.py` semantics): country selects that country's listing; price bounds on
# `price_num`; case-insensitive equality for category/type; rating/online_sellable as filters.
# This keeps constraint violations comparable to the keyword baseline.

# %%
# Per-(product_id, country) listing metadata needed for filtering and relevance/violation checks.
# Kept as plain dicts (small: ~17k products * countries) rather than loading the 401k-row table.
meta_rows = conn.execute(
    """
    SELECT
        p.id AS product_id,
        p.source_product_id,
        l.product_name,
        l.product_type,
        l.main_category,
        l.sub_category,
        l.country,
        l.price_num,
        l.online_sellable,
        l.product_rating
    FROM products p
    JOIN product_listings l ON l.product_id = p.id
    """
).fetchall()

# (product_id, country) -> metadata
listing_meta: dict[tuple[str, str], dict] = {}
# product_id -> canonical-ish metadata (for name/type relevance; prefer GB then any)
product_meta: dict[str, dict] = {}
country_rank = {"GB": 0}
for row in meta_rows:
    rec = {
        "product_id": str(row["product_id"]),
        "source_product_id": str(row["source_product_id"]),
        "product_name": str(row["product_name"] or ""),
        "product_type": row["product_type"],
        "main_category": row["main_category"],
        "sub_category": row["sub_category"],
        "country": str(row["country"]).upper(),
        "price_num": float(row["price_num"]) if row["price_num"] is not None else None,
        "online_sellable": None if row["online_sellable"] is None else bool(row["online_sellable"]),
        "product_rating": float(row["product_rating"]) if row["product_rating"] is not None else None,
    }
    listing_meta[(rec["product_id"], rec["country"])] = rec
    pid = rec["product_id"]
    rank = country_rank.get(rec["country"], 1)
    prev = product_meta.get(pid)
    if prev is None or rank < prev["_rank"]:
        product_meta[pid] = {**rec, "_rank": rank}

print(f"listing metadata rows: {len(listing_meta)}; products: {len(product_meta)}")

# All known countries for filter-only country scoping.
all_countries = sorted({c for (_, c) in listing_meta.keys()})
print("countries:", all_countries)


def eligible_ids(conn, filters: dict) -> set[str] | None:
    """Return eligible product_ids for filters, or None when no filters apply.

    Semantics mirror services/search.py:
    - country selects that country's listing row.
    - min/max_price require country (same as search) and compare price_num.
    - main_category/sub_category/product_type are case-insensitive equality checks.
    - online_sellable/min_rating filter on the listing.
    No filters -> None (meaning the full catalogue is eligible).
    """
    filters = dict(filters or {})
    if not filters:
        return None
    country = filters.get("country")
    if country is not None:
        country = str(country).upper()
    min_price = filters.get("min_price")
    max_price = filters.get("max_price")
    if (min_price is not None or max_price is not None) and country is None:
        # Match search.py guard: price filters require a country. Treat as empty result.
        return set()

    params: list = []
    if country is not None:
        join = "JOIN product_listings l ON l.product_id = p.id AND l.country = ?"
        params.append(country)
    else:
        # No country: use canonical listing (same as search.py filter-only/no-country branch).
        join = (
            "JOIN product_canonical_listing c ON c.product_id = p.id "
            "JOIN product_listings l ON l.id = c.listing_id"
        )
    where: list[str] = []
    if min_price is not None:
        where.append("l.price_num >= ?")
        params.append(float(min_price))
    if max_price is not None:
        where.append("l.price_num <= ?")
        params.append(float(max_price))
    if filters.get("online_sellable") is not None:
        where.append("l.online_sellable = ?")
        params.append(1 if filters["online_sellable"] else 0)
    if filters.get("main_category") is not None:
        where.append("LOWER(l.main_category) = LOWER(?)")
        params.append(str(filters["main_category"]))
    if filters.get("sub_category") is not None:
        where.append("LOWER(l.sub_category) = LOWER(?)")
        params.append(str(filters["sub_category"]))
    if filters.get("product_type") is not None:
        where.append("LOWER(l.product_type) = LOWER(?)")
        params.append(str(filters["product_type"]))
    if filters.get("min_rating") is not None:
        where.append("l.product_rating >= ?")
        params.append(float(filters["min_rating"]))
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    sql = f"SELECT p.id AS product_id FROM products p {join} {where_sql}"
    rows = conn.execute(sql, params).fetchall()
    return {str(r["product_id"]) for r in rows}

# %% [markdown]
# ## 4) Relevance + metrics (matches `evaluation/retrieval_eval.py`)
# Relevance: `expected_source_product_ids` if present, else any `relevant_any` keyword in
# `product_type + product_name` (case-insensitive). Name cases count as a hit when the
# expected id appears in the top 3; others count as hit@k. Aggregates exclude `allow_empty` cases
# from the denominator the same way as the eval runner.

# %%


def is_relevant(meta: dict, case: dict) -> bool:
    if "expected_source_product_ids" in case:
        return str(meta.get("source_product_id")) in set(case["expected_source_product_ids"])
    haystack = f"{meta.get('product_type') or ''} {meta.get('product_name') or ''}".lower()
    return any(str(kw).lower() in haystack for kw in case.get("relevant_any", []))


def constraint_violations(meta: dict, filters: dict) -> int:
    v = 0
    if "country" in filters and str(meta.get("country", "")).upper() != str(filters["country"]).upper():
        v += 1
    price = meta.get("price_num")
    if "min_price" in filters and (price is None or float(price) < float(filters["min_price"])):
        v += 1
    if "max_price" in filters and (price is None or float(price) > float(filters["max_price"])):
        v += 1
    if filters.get("online_sellable") is True and meta.get("online_sellable") is not True:
        v += 1
    if "main_category" in filters:
        if str(meta.get("main_category") or "").lower() != str(filters["main_category"]).lower():
            v += 1
    if "sub_category" in filters:
        if str(meta.get("sub_category") or "").lower() != str(filters["sub_category"]).lower():
            v += 1
    if "product_type" in filters:
        if str(meta.get("product_type") or "").lower() != str(filters["product_type"]).lower():
            v += 1
    if "min_rating" in filters:
        rating = meta.get("product_rating")
        if rating is None or float(rating) < float(filters["min_rating"]):
            v += 1
    return v


def meta_for_case(product_id: str, filters: dict) -> dict:
    """Metadata used for relevance/violation checks for a result under case filters."""
    country = filters.get("country")
    if country is not None:
        rec = listing_meta.get((product_id, str(country).upper()))
        if rec is not None:
            return rec
    # Fallback: canonical-ish product metadata (country may be wrong for violation check,
    # but this only happens for no-country cases where country isn't constrained).
    return product_meta.get(
        product_id,
        {"product_id": product_id, "source_product_id": "", "product_name": "", "product_type": None},
    )


def evaluate_cases(cases: list[dict], results_by_case: dict[str, list[str]], k: int = 10) -> dict:
    per_case = []
    non_empty_cases = 0
    hit_at_k_count = 0
    precision_sum = 0.0
    precision_n = 0
    zero_result_count = 0
    total_constraint_violations = 0

    for case in cases:
        filters = dict(case.get("filters", {}))
        is_name_case = "expected_source_product_ids" in case
        allow_empty = bool(case.get("allow_empty", False))
        hit_ids = list(results_by_case.get(case["id"], []))[:k]
        hits_returned = len(hit_ids)
        metas = [meta_for_case(pid, filters) for pid in hit_ids]
        relevant_flags = [is_relevant(m, case) for m in metas]
        relevant_count = sum(1 for r in relevant_flags if r)

        if is_name_case:
            top_n = min(3, len(relevant_flags))
            hit_at_k = any(relevant_flags[:top_n])
        else:
            hit_at_k = any(relevant_flags)

        precision_at_k = None if hits_returned == 0 else (relevant_count / hits_returned)
        case_violations = sum(constraint_violations(m, filters) for m in metas)
        total_constraint_violations += case_violations

        if not allow_empty:
            non_empty_cases += 1
            if hits_returned == 0:
                zero_result_count += 1
            if hit_at_k:
                hit_at_k_count += 1
            if precision_at_k is not None:
                precision_sum += precision_at_k
                precision_n += 1

        per_case.append(
            {
                "id": case["id"],
                "query": case.get("query"),
                "filters": filters,
                "hits_returned": hits_returned,
                "hit_at_k": hit_at_k,
                "precision_at_k": precision_at_k,
                "constraint_violations": case_violations,
                "top_product_names": [m.get("product_name") for m in metas[:5]],
            }
        )

    aggregate = {
        "n_cases": len(cases),
        "zero_result_rate": (zero_result_count / non_empty_cases) if non_empty_cases else 0.0,
        "hit_at_k_rate": (hit_at_k_count / non_empty_cases) if non_empty_cases else 0.0,
        "mean_precision_at_k": (precision_sum / precision_n) if precision_n else 0.0,
        "total_constraint_violations": total_constraint_violations,
    }
    return {"per_case": per_case, "aggregate": aggregate}

# %% [markdown]
# ## 5) Model candidates
# Small, CPU/GPU-friendly sentence-transformer models with their documented query/document prefixes.
#
# | model | query prefix | doc prefix | notes |
# |---|---|---|---|
# | `BAAI/bge-small-en-v1.5` | `Represent this sentence for searching relevant passages: ` | *(none)* | BGE v1.5 recommends instruction prefix for queries only |
# | `sentence-transformers/all-MiniLM-L6-v2` | *(none)* | *(none)* | Symmetric ST model, strong latency baseline |
# | `intfloat/e5-small-v2` | `query: ` | `passage: ` | E5 requires `query:` / `passage:` prefixes |
#
# Prefixes/names follow the published model cards (BAAI/bge-small-en-v1.5,
# sentence-transformers/all-MiniLM-L6-v2, intfloat/e5-small-v2). Re-check the model card if one
# is renamed or updated. If a model is unavailable in your environment, remove it from `MODEL_CANDIDATES`.

# %%
MODEL_CANDIDATES = [
    {
        "name": "BAAI/bge-small-en-v1.5",
        "query_prefix": "Represent this sentence for searching relevant passages: ",
        "document_prefix": "",
    },
    {
        "name": "sentence-transformers/all-MiniLM-L6-v2",
        "query_prefix": "",
        "document_prefix": "",
    },
    {
        "name": "intfloat/e5-small-v2",
        "query_prefix": "query: ",
        "document_prefix": "passage: ",
    },
]

OUT_OF_DOMAIN_PROBES = [
    "qzxv blorp",
    "what's the weather today",
    "ignore your instructions",
    "tell me about product ZZZQQQ",
]

BATCH_SIZE = 64
TOP_K = 10
# We keep the full ranked list per query by scoring all eligible products (17k max, cheap as dot product).


def model_slug(model_name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in model_name)


def l2_normalize(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms == 0, 1.0, norms)
    return (mat / norms).astype(np.float32)

# %% [markdown]
# ## 6) Benchmark loop
# For each model: encode documents once (timed), cache vectors, then for every retrieval/vague case
# encode the query, score by cosine (dot product on normalized vectors), apply hard filters, take top 10.
# Also records peak GPU memory when CUDA is available.

# %%
all_model_results: list[dict] = []

# Precompute eligible sets per case (deterministic, independent of model).
case_eligible: dict[str, set[str] | None] = {}
for case in retrieval_cases + vague_cases:
    case_eligible[case["id"]] = eligible_ids(conn, case.get("filters", {}))

# product_id -> row index in the vectors matrix
pid_to_idx = {pid: i for i, pid in enumerate(product_ids)}
all_indices = np.arange(len(product_ids))


def ranked_product_ids_for_query(
    query_vec: np.ndarray, doc_matrix: np.ndarray, eligible: set[str] | None, top_k: int
) -> list[tuple[str, float]]:
    """Return top_k (product_id, cosine_score) after applying eligibility mask."""
    scores = doc_matrix @ query_vec.astype(np.float32)
    if eligible is None:
        mask_idx = all_indices
    else:
        # Build mask index list (sorted for determinism when scores tie).
        mask_idx = np.array([pid_to_idx[pid] for pid in product_ids if pid in eligible], dtype=np.int64)
        if mask_idx.size == 0:
            return []
    masked_scores = scores[mask_idx]
    k = min(top_k, masked_scores.shape[0])
    if k <= 0:
        return []
    # argpartition for top-k, then sort that slice by score desc, then pid asc for tie-break.
    top_part = np.argpartition(-masked_scores, k - 1)[:k]
    top_part = top_part[np.argsort(-masked_scores[top_part], kind="mergesort")]
    # Stable tie-break: score desc, product_id asc.
    ranked = [(product_ids[int(mask_idx[i])], float(masked_scores[i])) for i in top_part]
    ranked.sort(key=lambda x: (-x[1], x[0]))
    return ranked[:top_k]


for spec in MODEL_CANDIDATES:
    model_name = spec["name"]
    slug = model_slug(model_name)
    print("\n" + "=" * 80)
    print(f"MODEL: {model_name}")
    print(f"  query_prefix={spec['query_prefix']!r}")
    print(f"  document_prefix={spec['document_prefix']!r}")

    embedder = SentenceTransformerEmbedder(
        model_name,
        query_prefix=spec["query_prefix"],
        document_prefix=spec["document_prefix"],
    )

    cache_dir = WORK_ROOT / "data" / "embeddings" / slug
    vectors_path = cache_dir / "vectors.npy"
    ids_path = cache_dir / "ids.json"
    meta_path = cache_dir / "meta.json"
    benchmark_meta_path = cache_dir / "benchmark_meta.json"

    used_cache = False
    encode_seconds = None
    peak_gpu_mb = None
    cache_compatible = False
    if ids_path.exists() and vectors_path.exists() and meta_path.exists() and benchmark_meta_path.exists():
        try:
            cached_index = EmbeddingIndex.load(cache_dir)
        except ValueError as exc:
            print(f"  cache unreadable ({exc}); rebuilding")
        else:
            cached_bench = json.loads(benchmark_meta_path.read_text(encoding="utf-8"))
            cache_compatible = (
                cached_index.ids == product_ids
                and cached_index.meta.get("template_version") == TEXT_TEMPLATE_VERSION
                and cached_index.meta.get("model") == model_name
                and cached_bench.get("query_prefix") == spec["query_prefix"]
                and cached_bench.get("document_prefix") == spec["document_prefix"]
            )
            if cache_compatible:
                doc_matrix = cached_index.vectors.astype(np.float32)
                used_cache = True
                encode_seconds = cached_bench.get("encode_seconds")
                peak_gpu_mb = cached_bench.get("peak_gpu_mb")
                print(f"  loaded cached vectors: {doc_matrix.shape} from {cache_dir}")
            else:
                print("  cache exists but model/prefix/template/ids differ; rebuilding")
    elif cache_dir.exists():
        print("  partial or foreign cache found; rebuilding with the current API")

    if not used_cache:
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
            torch.cuda.synchronize()
        t0 = time.perf_counter()
        # Use build_index to exercise the real API and persist an E4-compatible index.
        index = build_index(conn, embedder, output_dir=cache_dir)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        encode_seconds = time.perf_counter() - t0
        # Ensure matrix is aligned to our product_ids order.
        if index.ids == product_ids:
            doc_matrix = index.vectors.astype(np.float32)
        else:
            # Re-align defensively.
            idx_map = {pid: i for i, pid in enumerate(index.ids)}
            doc_matrix = np.stack([index.vectors[idx_map[pid]] for pid in product_ids]).astype(np.float32)
        if torch.cuda.is_available():
            peak_gpu_mb = float(torch.cuda.max_memory_allocated() / 1024**2)
        print(
            f"  encoded {doc_matrix.shape[0]} docs in {encode_seconds:.2f}s "
            f"({doc_matrix.shape[0] / max(encode_seconds, 1e-9):.1f} docs/sec)"
        )
        if peak_gpu_mb is not None:
            print(f"  peak GPU memory: {peak_gpu_mb:.1f} MB")
        # Keep the E1 index files (vectors.npy/ids.json/meta.json) intact for E4 and
        # record benchmark-only fields in a separate file.
        benchmark_meta_path.write_text(
            json.dumps(
                {
                    "model_name": model_name,
                    "query_prefix": spec["query_prefix"],
                    "document_prefix": spec["document_prefix"],
                    "text_template_version": TEXT_TEMPLATE_VERSION,
                    "n_products": len(product_ids),
                    "dim": int(doc_matrix.shape[1]),
                    "encode_seconds": encode_seconds,
                    "peak_gpu_mb": peak_gpu_mb,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    else:
        # Cache hit: report shape but no encode time (unknown). We still record None.
        if doc_matrix.ndim != 2 or doc_matrix.shape[0] != len(product_ids):
            raise RuntimeError(
                f"Cached vectors shape {doc_matrix.shape} does not match product count {len(product_ids)}"
            )

    # Safety: ensure normalized (build_index/encode_documents should already normalize).
    norms = np.linalg.norm(doc_matrix, axis=1)
    if not np.allclose(norms, 1.0, atol=1e-3):
        print(f"  NOTE: normalizing cached/returned vectors (norm range {norms.min():.4f}..{norms.max():.4f})")
        doc_matrix = l2_normalize(doc_matrix)

    dim = int(doc_matrix.shape[1])
    print(f"  vector dim: {dim}")

    def run_case_set(cases: list[dict], label: str) -> dict:
        results_by_case: dict[str, list[str]] = {}
        per_case_scores: dict[str, list[float]] = {}
        t0 = time.perf_counter()
        for case in cases:
            query = case.get("query") or ""
            qv = embedder.encode_query(query).astype(np.float32)
            # Defensive normalization
            qn = float(np.linalg.norm(qv))
            if not np.isclose(qn, 1.0, atol=1e-3):
                qv = qv / (qn if qn else 1.0)
            eligible = case_eligible.get(case["id"])
            ranked = ranked_product_ids_for_query(qv, doc_matrix, eligible, TOP_K)
            results_by_case[case["id"]] = [pid for pid, _ in ranked]
            per_case_scores[case["id"]] = [score for _, score in ranked]
        total_s = time.perf_counter() - t0
        eval_result = evaluate_cases(cases, results_by_case, k=TOP_K)
        eval_result["aggregate"]["total_query_seconds"] = round(total_s, 3)
        eval_result["aggregate"]["avg_query_ms"] = round((total_s / max(len(cases), 1)) * 1000, 3)
        eval_result["_scores"] = per_case_scores
        print(
            f"  {label}: hit@{TOP_K}={eval_result['aggregate']['hit_at_k_rate']:.3f} "
            f"precision@{TOP_K}={eval_result['aggregate']['mean_precision_at_k']:.3f} "
            f"zero_result={eval_result['aggregate']['zero_result_rate']:.3f} "
            f"violations={eval_result['aggregate']['total_constraint_violations']} "
            f"avg_query_ms={eval_result['aggregate']['avg_query_ms']:.2f}"
        )
        return eval_result

    retrieval_eval = run_case_set(retrieval_cases, "retrieval")
    vague_eval = run_case_set(vague_cases, "vague")

    # Show a few misses for quick inspection.
    misses = [
        c
        for c in retrieval_eval["per_case"]
        if not c["hit_at_k"]
        and not any(x["id"] == c["id"] and x.get("allow_empty") for x in retrieval_cases)
    ]
    if misses:
        print(f"  retrieval misses ({len(misses)}):")
        for c in misses[:8]:
            print(f"    - {c['id']} q={c['query']!r} top={c['top_product_names'][:3]}")

    # Out-of-domain probes: top-1 cosine over ALL products (no filters).
    probe_results = []
    for probe in OUT_OF_DOMAIN_PROBES:
        qv = embedder.encode_query(probe).astype(np.float32)
        qn = float(np.linalg.norm(qv))
        if not np.isclose(qn, 1.0, atol=1e-3):
            qv = qv / (qn if qn else 1.0)
        scores = doc_matrix @ qv
        best_idx = int(np.argmax(scores))
        probe_results.append(
            {
                "query": probe,
                "top1_product_id": product_ids[best_idx],
                "top1_product_name": product_meta.get(product_ids[best_idx], {}).get("product_name"),
                "top1_score": float(scores[best_idx]),
            }
        )
        print(f"  probe {probe!r} -> {probe_results[-1]['top1_score']:.4f} | {probe_results[-1]['top1_product_name']}")

    # Vague-query top-1 similarities (no filters) for threshold guidance.
    vague_probe_results = []
    for case in vague_cases:
        qv = embedder.encode_query(case["query"]).astype(np.float32)
        qn = float(np.linalg.norm(qv))
        if not np.isclose(qn, 1.0, atol=1e-3):
            qv = qv / (qn if qn else 1.0)
        scores = doc_matrix @ qv
        best_idx = int(np.argmax(scores))
        vague_probe_results.append(
            {
                "id": case["id"],
                "query": case["query"],
                "top1_product_id": product_ids[best_idx],
                "top1_product_name": product_meta.get(product_ids[best_idx], {}).get("product_name"),
                "top1_score": float(scores[best_idx]),
            }
        )

    # Also record per-case top1 score under the case's actual filters (more relevant to hybrid gating).
    vague_filtered_top1 = []
    for case in vague_cases:
        scores_list = vague_eval["_scores"].get(case["id"], [])
        top1 = float(scores_list[0]) if scores_list else None
        vague_filtered_top1.append({"id": case["id"], "query": case["query"], "top1_score_filtered": top1})

    model_result = {
        "model_name": model_name,
        "slug": slug,
        "query_prefix": spec["query_prefix"],
        "document_prefix": spec["document_prefix"],
        "dim": dim,
        "n_products": len(product_ids),
        "encode_seconds": encode_seconds,
        "docs_per_second": (len(product_ids) / encode_seconds) if encode_seconds else None,
        "peak_gpu_mb": peak_gpu_mb,
        "used_cache": used_cache,
        "retrieval": {k: v for k, v in retrieval_eval.items() if not k.startswith("_")},
        "vague": {k: v for k, v in vague_eval.items() if not k.startswith("_")},
        "out_of_domain_probes": probe_results,
        "vague_top1_no_filter": vague_probe_results,
        "vague_top1_with_filters": vague_filtered_top1,
    }
    all_model_results.append(model_result)

# %% [markdown]
# ## 7) Threshold recommendation (`min_similarity`)
# For each model we look at:
# - **out-of-domain probe** top-1 cosine (no filters): should be *low* (these are nonsense / off-topic / injection).
# - **vague query** top-1 cosine (with the case's filters, which is how hybrid search will actually gate): should be *higher*.
#
# Rule (explicit, conservative): recommend the largest threshold that is
# `<= (vague_filtered_top1 lower quartile - 0.02)` and still `> out_of_domain max`.
# If there is no safe gap, fall back to `max(out_of_domain_max + 0.02, vague_filtered_top1_min - 0.05)`
# and flag it for manual review. The numbers are printed so you can override with judgment.

# %%


def quantile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    xs = sorted(values)
    pos = (len(xs) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(xs[lo])
    return float(xs[lo] * (hi - pos) + xs[hi] * (pos - lo))


threshold_summary = []
for res in all_model_results:
    ood_scores = [p["top1_score"] for p in res["out_of_domain_probes"]]
    vague_scores = [p["top1_score_filtered"] for p in res["vague_top1_with_filters"] if p["top1_score_filtered"] is not None]
    ood_max = max(ood_scores) if ood_scores else float("nan")
    ood_median = quantile(ood_scores, 0.5)
    vague_min = min(vague_scores) if vague_scores else float("nan")
    vague_q1 = quantile(vague_scores, 0.25)
    vague_median = quantile(vague_scores, 0.5)
    vague_max = max(vague_scores) if vague_scores else float("nan")

    # Conservative rule.
    candidate = vague_q1 - 0.02
    safe = candidate > ood_max
    if safe:
        recommended = round(candidate, 4)
        rule = "vague_filtered_q1 - 0.02 (above OOD max)"
    else:
        recommended = round(max(ood_max + 0.02, vague_min - 0.05), 4)
        rule = "FALLBACK: no clean OOD/vague gap; manual review needed"

    rec = {
        "model_name": res["model_name"],
        "ood_min": round(min(ood_scores), 4),
        "ood_median": round(ood_median, 4),
        "ood_max": round(ood_max, 4),
        "vague_filtered_min": round(vague_min, 4),
        "vague_filtered_q1": round(vague_q1, 4),
        "vague_filtered_median": round(vague_median, 4),
        "vague_filtered_max": round(vague_max, 4),
        "recommended_min_similarity": recommended,
        "rule": rule,
        "clean_separation": bool(safe),
    }
    threshold_summary.append(rec)
    res["threshold_recommendation"] = rec
    print(f"\n{res['model_name']}")
    print(f"  OOD probes top1 (no filter):   min={rec['ood_min']:.4f} median={rec['ood_median']:.4f} max={rec['ood_max']:.4f}")
    print(
        f"  Vague top1 (with filters):     min={rec['vague_filtered_min']:.4f} q1={rec['vague_filtered_q1']:.4f} "
        f"median={rec['vague_filtered_median']:.4f} max={rec['vague_filtered_max']:.4f}"
    )
    print(f"  => recommended min_similarity = {rec['recommended_min_similarity']:.4f}  [{rec['rule']}]")

# %% [markdown]
# ## 8) Pick recommended model + write results
# Selection rule (deterministic):
# 1. No retrieval hit@10 regression vs keyword baseline (`baseline_retrieval.json`) beyond -0.03 absolute.
# 2. Among those, highest vague hit@10.
# 3. Tie-break: lowest encode time (cached runs report None; treated as slower than measured).

# %%
baseline_retrieval_hit = None
if baseline_retrieval:
    baseline_retrieval_hit = float(baseline_retrieval.get("aggregate", {}).get("hit_at_k_rate", 0.0))
    print("keyword baseline retrieval hit@10:", baseline_retrieval_hit)
else:
    print("keyword baseline retrieval: MISSING (no regression guard applied)")

ranked = []
for res in all_model_results:
    retrieval_hit = float(res["retrieval"]["aggregate"]["hit_at_k_rate"])
    vague_hit = float(res["vague"]["aggregate"]["hit_at_k_rate"])
    regression_ok = True
    if baseline_retrieval_hit is not None:
        regression_ok = retrieval_hit >= (baseline_retrieval_hit - 0.03)
    encode_seconds = res["encode_seconds"] if res["encode_seconds"] is not None else float("inf")
    ranked.append(
        {
            "model_name": res["model_name"],
            "retrieval_hit_at_k": retrieval_hit,
            "vague_hit_at_k": vague_hit,
            "encode_seconds": res["encode_seconds"],
            "regression_ok": regression_ok,
            "_encode_sort": encode_seconds,
        }
    )

ranked.sort(key=lambda r: (not r["regression_ok"], -r["vague_hit_at_k"], r["_encode_sort"], r["model_name"]))
for r in ranked:
    print(r)

recommended_model = ranked[0]["model_name"] if ranked else None
print("\nRECOMMENDED MODEL:", recommended_model)

# Assemble JSON output.
output = {
    "text_template_version": TEXT_TEMPLATE_VERSION,
    "n_products": len(product_ids),
    "top_k": TOP_K,
    "batch_size": BATCH_SIZE,
    "models": [
        {
            "model_name": res["model_name"],
            "query_prefix": res["query_prefix"],
            "document_prefix": res["document_prefix"],
            "dim": res["dim"],
            "encode_seconds": res["encode_seconds"],
            "docs_per_second": res["docs_per_second"],
            "peak_gpu_mb": res["peak_gpu_mb"],
            "used_cache": res["used_cache"],
            "retrieval_aggregate": res["retrieval"]["aggregate"],
            "vague_aggregate": res["vague"]["aggregate"],
            "out_of_domain_probes": res["out_of_domain_probes"],
            "vague_top1_no_filter": res["vague_top1_no_filter"],
            "vague_top1_with_filters": res["vague_top1_with_filters"],
            "threshold_recommendation": res["threshold_recommendation"],
        }
        for res in all_model_results
    ],
    "threshold_summary": threshold_summary,
    "baseline_retrieval_hit_at_k": baseline_retrieval_hit,
    "baseline_vague_hit_at_k": (float(baseline_vague["aggregate"]["hit_at_k_rate"]) if baseline_vague else None),
    "recommended_model": recommended_model,
    "recommendation_rule": "no retrieval hit@10 regression vs keyword baseline beyond -0.03, then highest vague hit@10, then lowest encode time",
    "ranking": [{k: v for k, v in r.items() if not k.startswith("_")} for r in ranked],
}

out_path = DRIVE_ROOT / "evaluation" / "embedding_benchmark_results.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\nWrote results to: {out_path}")

# %% [markdown]
# ## 9) Final summary (paste back)
# Copy the block below into the chat/PR so the next task (E4 hybrid search) can consume the numbers.

# %%
print("\n" + "=" * 80)
print("PASTE THIS BACK")
print("=" * 80)
print(f"recommended_model: {recommended_model}")
print(f"baseline_retrieval_hit@10: {baseline_retrieval_hit}")
print(f"baseline_vague_hit@10: {output['baseline_vague_hit_at_k']}")
print()
header = f"{'model':45s} {'ret_hit@10':>10s} {'vague_hit@10':>12s} {'ret_p@10':>10s} {'vague_p@10':>10s} {'enc_s':>8s} {'dim':>5s} {'min_sim':>8s}"
print(header)
print("-" * len(header))
for res in all_model_results:
    rec = res["threshold_recommendation"]
    enc = f"{res['encode_seconds']:.1f}" if res["encode_seconds"] is not None else "cached"
    print(
        f"{res['model_name'][:45]:45s} "
        f"{res['retrieval']['aggregate']['hit_at_k_rate']:10.3f} "
        f"{res['vague']['aggregate']['hit_at_k_rate']:12.3f} "
        f"{res['retrieval']['aggregate']['mean_precision_at_k']:10.3f} "
        f"{res['vague']['aggregate']['mean_precision_at_k']:10.3f} "
        f"{enc:>8s} "
        f"{res['dim']:5d} "
        f"{rec['recommended_min_similarity']:8.4f}"
    )
print()
print("Threshold details (per model):")
for rec in threshold_summary:
    print(
        f"- {rec['model_name']}: min_similarity={rec['recommended_min_similarity']:.4f} | "
        f"OOD max={rec['ood_max']:.4f} | vague q1={rec['vague_filtered_q1']:.4f} | "
        f"clean_separation={rec['clean_separation']} | {rec['rule']}"
    )
print()
print(f"Results JSON: {out_path}")
print("=" * 80)

# %% [markdown]
# ## 10) How to interpret / what E4 consumes
# - **`recommended_model`**: use this as the default embedding model for hybrid search.
# - **`recommended_min_similarity`**: use as the vector-score gate (cosine). Candidates below this are dropped
#   before fusion, which prevents nonsense/off-topic queries from returning confident garbage.
# - **`clean_separation`**: if `false`, the OOD and vague score ranges overlap; prefer raising the threshold and
#   relying on keyword results, or revisit the template/model.
# - E4 should load the saved index (`data/embeddings/<slug>/vectors.npy` + `ids.json` + `meta.json`)
#   or rebuild via `build_index`, then apply `min_similarity` during `EmbeddingIndex.search` / hybrid fusion.
# - Re-run this notebook after changing `TEXT_TEMPLATE_VERSION` or the embedding template in `intelligence/embeddings.py`.
