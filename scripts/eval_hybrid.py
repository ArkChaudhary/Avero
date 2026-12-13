"""Evaluate hybrid retrieval on the real database and save baseline JSON files.

By default the embedding model, prefixes and ``min_similarity`` come from the
E2 benchmark output (``evaluation/embedding_benchmark_results.json``). The
vector index is loaded from ``data/embeddings/<model-slug>/`` and built when it
is missing or does not match the configured model/template.

Example (after running the E2 Colab notebook):

    python scripts/eval_hybrid.py

    python scripts/eval_hybrid.py --model BAAI/bge-small-en-v1.5 \
        --query-prefix "Represent this sentence for searching relevant passages: " \
        --min-similarity 0.42
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.database import connect, init_db, resolve_db_path  # noqa: E402
from evaluation.retrieval_eval import make_hybrid_search_fn, run_eval  # noqa: E402
from intelligence.embeddings import (  # noqa: E402
    TEXT_TEMPLATE_VERSION,
    EmbeddingIndex,
    SentenceTransformerEmbedder,
    build_index,
)
from services.search_index import rebuild_search_index  # noqa: E402

DEFAULT_RESULTS = PROJECT_ROOT / "evaluation" / "embedding_benchmark_results.json"
DEFAULT_CASE_FILES = (
    PROJECT_ROOT / "evaluation" / "retrieval_cases.jsonl",
    PROJECT_ROOT / "evaluation" / "vague_cases.jsonl",
)


def model_slug(model_name: str) -> str:
    """Match the cache directory naming used by the E2 notebook."""
    return "".join(
        character if character.isalnum() or character in ("-", "_", ".") else "_"
        for character in model_name
    )


def load_recommendation(path: Path) -> dict[str, Any]:
    """Return the recommended model entry and threshold from E2 results."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    model_name = payload.get("recommended_model")
    models = payload.get("models") or []
    entry = next(
        (model for model in models if model.get("model_name") == model_name), None
    )
    if entry is None:
        raise ValueError(
            f"{path} does not contain the recommended model {model_name!r}"
        )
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


def output_path_for(case_file: Path, out_dir: Path) -> Path:
    """Return the baseline filename matching the case file."""
    if "vague" in case_file.stem:
        return out_dir / "baseline_hybrid_vague.json"
    if "retrieval" in case_file.stem:
        return out_dir / "baseline_hybrid_retrieval.json"
    return out_dir / f"baseline_hybrid_{case_file.stem}.json"


KEYWORD_BASELINES = {
    "retrieval_cases": PROJECT_ROOT / "evaluation" / "baseline_retrieval.json",
    "vague_cases": PROJECT_ROOT / "evaluation" / "baseline_vague.json",
}


def keyword_baseline_for(case_file: Path) -> Path | None:
    """Return the keyword baseline file paired with a case file, if known."""
    return KEYWORD_BASELINES.get(case_file.stem)


def compare_to_baseline(
    result: dict[str, Any], baseline: dict[str, Any]
) -> dict[str, Any]:
    """Compare a hybrid run against the keyword baseline for the same cases."""
    baseline_cases = {case["id"]: case for case in baseline.get("per_case", [])}
    regressions: list[str] = []
    gains: list[str] = []
    for case in result.get("per_case", []):
        previous = baseline_cases.get(case["id"])
        if previous is None:
            continue
        was_hit = bool(previous.get("hit_at_k"))
        is_hit = bool(case.get("hit_at_k"))
        if was_hit and not is_hit:
            regressions.append(case["id"])
        elif is_hit and not was_hit:
            gains.append(case["id"])

    aggregate = result.get("aggregate", {})
    previous_aggregate = baseline.get("aggregate", {})
    return {
        "baseline_hit_at_k": previous_aggregate.get("hit_at_k_rate"),
        "hit_at_k_delta": aggregate.get("hit_at_k_rate", 0.0)
        - previous_aggregate.get("hit_at_k_rate", 0.0),
        "precision_delta": aggregate.get("mean_precision_at_k", 0.0)
        - previous_aggregate.get("mean_precision_at_k", 0.0),
        "regressions": regressions,
        "gains": gains,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=None, help="SQLite path or URL.")
    parser.add_argument(
        "--results",
        type=Path,
        default=DEFAULT_RESULTS,
        help="E2 benchmark results JSON used for model/threshold defaults.",
    )
    parser.add_argument("--model", default=None, help="Override embedding model.")
    parser.add_argument("--query-prefix", default=None)
    parser.add_argument("--document-prefix", default=None)
    parser.add_argument("--min-similarity", type=float, default=None)
    parser.add_argument("--index-dir", type=Path, default=None)
    parser.add_argument(
        "--case-file",
        type=Path,
        action="append",
        default=None,
        help="Evaluation case JSONL (repeatable). Defaults to retrieval + vague.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=PROJECT_ROOT / "evaluation",
        help="Directory for the baseline JSON files.",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Rebuild the vector index even if a compatible one exists.",
    )
    args = parser.parse_args(argv)

    recommendation: dict[str, Any]
    if args.model is not None:
        recommendation = {
            "model": args.model,
            "query_prefix": args.query_prefix or "",
            "document_prefix": args.document_prefix or "",
            "min_similarity": args.min_similarity
            if args.min_similarity is not None
            else 0.0,
        }
    else:
        if not args.results.is_file():
            parser.error(
                f"missing {args.results}; run the E2 notebook first or pass --model"
            )
        recommendation = load_recommendation(args.results)
        if args.query_prefix is not None:
            recommendation["query_prefix"] = args.query_prefix
        if args.document_prefix is not None:
            recommendation["document_prefix"] = args.document_prefix
        if args.min_similarity is not None:
            recommendation["min_similarity"] = args.min_similarity

    model_name = str(recommendation["model"])
    index_dir = args.index_dir or (
        PROJECT_ROOT / "data" / "embeddings" / model_slug(model_name)
    )
    case_files = tuple(args.case_file or DEFAULT_CASE_FILES)
    conn = connect(resolve_db_path(args.db))
    try:
        init_db(conn)
        if conn.execute("SELECT COUNT(*) FROM product_canonical_listing").fetchone()[0] == 0:
            print("Rebuilding canonical listings and FTS index first...")
            rebuild_search_index(conn)

        embedder = SentenceTransformerEmbedder(
            model_name,
            query_prefix=str(recommendation["query_prefix"]),
            document_prefix=str(recommendation["document_prefix"]),
        )

        index: EmbeddingIndex | None = None
        if not args.rebuild and index_dir.is_dir():
            try:
                candidate = EmbeddingIndex.load(index_dir)
            except ValueError as exc:
                print(f"Index at {index_dir} is unusable ({exc}); rebuilding")
            else:
                expected = conn.execute(
                    "SELECT COUNT(*) FROM product_canonical_listing"
                ).fetchone()[0]
                if (
                    candidate.meta.get("model") == model_name
                    and candidate.meta.get("template_version") == TEXT_TEMPLATE_VERSION
                    and candidate.meta.get("dim") == embedder.dim
                    and len(candidate.ids) == expected
                ):
                    index = candidate
                else:
                    print(
                        "Index metadata does not match the configured model/dim/"
                        "template/count; rebuilding"
                    )

        if index is None:
            print(f"Building embedding index at {index_dir} with {model_name}...")
            index = build_index(conn, embedder, index_dir)
        print(
            f"Hybrid config: model={model_name!r} dim={index.vectors.shape[1]} "
            f"count={len(index.ids)} min_similarity="
            f"{recommendation['min_similarity']:.4f}"
        )

        search_fn = make_hybrid_search_fn(
            embedder, index, min_similarity=float(recommendation["min_similarity"])
        )
        args.out_dir.mkdir(parents=True, exist_ok=True)
        failed = False
        for case_file in case_files:
            result = run_eval(conn, search_fn, case_file, k=10)
            aggregate = result["aggregate"]
            print(
                f"{case_file.name}: hit@10={aggregate['hit_at_k_rate']:.3f} "
                f"p@10={aggregate['mean_precision_at_k']:.3f} "
                f"zero={aggregate['zero_result_rate']:.3f} "
                f"violations={aggregate['total_constraint_violations']} "
                f"p95={aggregate['p95_latency_ms']:.1f}ms"
            )
            out_path = output_path_for(case_file, args.out_dir)
            out_path.write_text(
                json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(f"  wrote {out_path}")
            if aggregate["total_constraint_violations"]:
                failed = True

            baseline_path = keyword_baseline_for(case_file)
            if baseline_path is not None and baseline_path.is_file():
                baseline = json.loads(
                    baseline_path.read_text(encoding="utf-8-sig")
                )
                comparison = compare_to_baseline(result, baseline)
                baseline_hit = float(comparison["baseline_hit_at_k"] or 0.0)
                print(
                    f"  vs keyword: hit@10 "
                    f"{baseline_hit:.3f} -> "
                    f"{aggregate['hit_at_k_rate']:.3f} "
                    f"(delta {comparison['hit_at_k_delta']:+.3f}), "
                    f"p@10 delta {comparison['precision_delta']:+.3f}"
                )
                print(
                    f"  case regressions: {comparison['regressions'] or 'none'}; "
                    f"gains: {comparison['gains'] or 'none'}"
                )
                if "vague" in case_file.stem:
                    if comparison["hit_at_k_delta"] <= 0:
                        print(
                            "  WARNING: vague hit@10 is not above the keyword "
                            "baseline"
                        )
                        failed = True
                elif comparison["hit_at_k_delta"] < -0.03:
                    print(
                        "  WARNING: retrieval hit@10 is more than 0.03 below "
                        "the keyword baseline"
                    )
                    failed = True
            else:
                print(f"  keyword baseline not found: {baseline_path}")
        return 1 if failed else 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
