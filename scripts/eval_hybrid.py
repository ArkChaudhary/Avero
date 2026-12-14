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

DEFAULT_OOD_CASES = PROJECT_ROOT / "evaluation" / "ood_cases.jsonl"
DEFAULT_SWEEP_OUT = PROJECT_ROOT / "evaluation" / "threshold_sweep.json"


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


def _load_cases(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8-sig").strip().splitlines()
        if line.strip()
    ]


def _name_case_ids(cases: list[dict[str, Any]]) -> list[str]:
    return [case["id"] for case in cases if "expected_source_product_ids" in case]


def _count_ood_vector_hits(result: dict[str, Any]) -> int:
    """Count OOD queries that returned any hit.

    OOD cases are off-topic/gibberish/injection queries where keyword search
    should return nothing; any returned hit is treated as a vector hit for the
    sweep guardrail.
    """
    return sum(1 for case in result.get("per_case", []) if case.get("hits_returned", 0) > 0)


def _sweep_config_label(config: dict[str, Any]) -> str:
    parts = []
    for key in ("min_similarity", "vector_margin", "keyword_weight", "pin_exact_name"):
        value = config.get(key)
        if value is None:
            parts.append(f"{key}=none")
        elif isinstance(value, bool):
            parts.append(f"{key}={'on' if value else 'off'}")
        else:
            parts.append(f"{key}={value}")
    return ", ".join(parts)


def evaluate_sweep_config(
    conn: Any,
    *,
    embedder: Any,
    index: Any,
    min_similarity: float = 0.0,
    vector_margin: float | None = None,
    keyword_weight: float = 1.0,
    pin_exact_name: bool = False,
    retrieval_cases: Path,
    vague_cases: Path,
    ood_cases: Path,
    keyword_retrieval_baseline: dict[str, Any],
    k: int = 10,
) -> dict[str, Any]:
    """Evaluate one hybrid config against retrieval, vague and OOD cases."""
    search_fn = make_hybrid_search_fn(
        embedder,
        index,
        min_similarity=min_similarity,
        vector_margin=vector_margin,
        keyword_weight=keyword_weight,
        pin_exact_name=pin_exact_name,
    )
    retrieval = run_eval(conn, search_fn, retrieval_cases, k=k)
    vague = run_eval(conn, search_fn, vague_cases, k=k)
    ood = run_eval(conn, search_fn, ood_cases, k=k)

    retrieval_cases_data = _load_cases(retrieval_cases)
    name_ids = set(_name_case_ids(retrieval_cases_data))
    name_hits = {
        case["id"]: bool(case.get("hit_at_k"))
        for case in retrieval.get("per_case", [])
        if case["id"] in name_ids
    }
    all_name_hit_top3 = len(name_ids) == 5 and all(name_hits.get(case_id, False) for case_id in name_ids)

    baseline_hit = float(keyword_retrieval_baseline.get("aggregate", {}).get("hit_at_k_rate", 0.0))
    retrieval_hit = float(retrieval["aggregate"].get("hit_at_k_rate", 0.0))
    ood_vector_hits = _count_ood_vector_hits(ood)
    total_constraint_violations = int(retrieval["aggregate"].get("total_constraint_violations", 0)) + int(
        vague["aggregate"].get("total_constraint_violations", 0)
    )

    passes_constraints = (
        retrieval_hit >= baseline_hit - 0.03
        and all_name_hit_top3
        and total_constraint_violations == 0
        and ood_vector_hits <= 2
    )

    return {
        "config": {
            "min_similarity": min_similarity,
            "vector_margin": vector_margin,
            "keyword_weight": keyword_weight,
            "pin_exact_name": pin_exact_name,
        },
        "retrieval": retrieval["aggregate"],
        "vague": vague["aggregate"],
        "ood": {
            **ood["aggregate"],
            "vector_hit_queries": ood_vector_hits,
        },
        "name_case_hits_top3": name_hits,
        "all_name_cases_hit_top3": all_name_hit_top3,
        "passes_constraints": passes_constraints,
    }


def select_best_sweep_config(
    results: list[dict[str, Any]],
    *,
    keyword_retrieval_hit_at_10: float,
) -> dict[str, Any] | None:
    """Select best config by highest vague hit@10 under the sweep constraints."""
    eligible: list[dict[str, Any]] = []
    for result in results:
        retrieval_hit = float(result.get("retrieval", {}).get("hit_at_k_rate", 0.0))
        total_constraint_violations = int(
            result.get("retrieval", {}).get("total_constraint_violations", 0)
        ) + int(result.get("vague", {}).get("total_constraint_violations", 0))
        ood_vector_hits = int(result.get("ood", {}).get("vector_hit_queries", 0))
        all_name_hit = bool(result.get("all_name_cases_hit_top3", False))
        if (
            retrieval_hit >= keyword_retrieval_hit_at_10 - 0.03
            and all_name_hit
            and total_constraint_violations == 0
            and ood_vector_hits <= 2
        ):
            eligible.append(result)

    if not eligible:
        return None

    def sort_key(result: dict[str, Any]) -> tuple[float, float, float, str]:
        vague_hit = float(result.get("vague", {}).get("hit_at_k_rate", 0.0))
        retrieval_hit = float(result.get("retrieval", {}).get("hit_at_k_rate", 0.0))
        # Prefer fewer OOD vector hits on tie, then deterministic config label.
        ood_hits = -float(result.get("ood", {}).get("vector_hit_queries", 0))
        label = _sweep_config_label(result.get("config", {}))
        return (vague_hit, retrieval_hit, ood_hits, label)

    # Highest vague hit@10, then retrieval hit@10, then fewer OOD hits.
    # Label is used only as a deterministic final tiebreaker (ascending) so we
    # negate by picking min after reversing numeric priorities via key.
    return sorted(
        eligible,
        key=lambda r: (
            -float(r.get("vague", {}).get("hit_at_k_rate", 0.0)),
            -float(r.get("retrieval", {}).get("hit_at_k_rate", 0.0)),
            int(r.get("ood", {}).get("vector_hit_queries", 0)),
            _sweep_config_label(r.get("config", {})),
        ),
    )[0]


def _normalize_none(value: float | None) -> float | None:
    return None if value is None else float(value)


def run_sweep(
    conn: Any,
    *,
    embedder: Any,
    index: Any,
    retrieval_cases: Path,
    vague_cases: Path,
    ood_cases: Path,
    keyword_retrieval_baseline: dict[str, Any],
) -> dict[str, Any]:
    """Run the two-stage threshold sweep and return full report."""
    stage1_specs: list[dict[str, Any]] = []
    for min_similarity in (None, 0.55, 0.60):
        for vector_margin in (None, 0.05, 0.08, 0.12):
            stage1_specs.append(
                {
                    "min_similarity": 0.0 if min_similarity is None else min_similarity,
                    "vector_margin": vector_margin,
                    "keyword_weight": 1.0,
                    "pin_exact_name": False,
                }
            )

    stage1_results: list[dict[str, Any]] = []
    for spec in stage1_specs:
        stage1_results.append(
            evaluate_sweep_config(
                conn,
                embedder=embedder,
                index=index,
                retrieval_cases=retrieval_cases,
                vague_cases=vague_cases,
                ood_cases=ood_cases,
                keyword_retrieval_baseline=keyword_retrieval_baseline,
                **spec,
            )
        )

    keyword_hit = float(
        keyword_retrieval_baseline.get("aggregate", {}).get("hit_at_k_rate", 0.0)
    )
    stage1_best = select_best_sweep_config(
        stage1_results, keyword_retrieval_hit_at_10=keyword_hit
    )
    # If nothing passes constraints, fall back to best vague hit@10 overall so
    # stage 2 still has a deterministic base to explore.
    if stage1_best is None:
        stage1_best = sorted(
            stage1_results,
            key=lambda r: (
                -float(r.get("vague", {}).get("hit_at_k_rate", 0.0)),
                -float(r.get("retrieval", {}).get("hit_at_k_rate", 0.0)),
                int(r.get("ood", {}).get("vector_hit_queries", 0)),
                _sweep_config_label(r.get("config", {})),
            ),
        )[0]

    base = stage1_best["config"]
    stage2_specs: list[dict[str, Any]] = []
    for keyword_weight in (1.0, 1.5, 2.0):
        for pin_exact_name in (False, True):
            stage2_specs.append(
                {
                    "min_similarity": float(base.get("min_similarity", 0.0)),
                    "vector_margin": _normalize_none(base.get("vector_margin")),
                    "keyword_weight": keyword_weight,
                    "pin_exact_name": pin_exact_name,
                }
            )

    stage2_results: list[dict[str, Any]] = []
    for spec in stage2_specs:
        stage2_results.append(
            evaluate_sweep_config(
                conn,
                embedder=embedder,
                index=index,
                retrieval_cases=retrieval_cases,
                vague_cases=vague_cases,
                ood_cases=ood_cases,
                keyword_retrieval_baseline=keyword_retrieval_baseline,
                **spec,
            )
        )

    selected = select_best_sweep_config(
        stage1_results + stage2_results, keyword_retrieval_hit_at_10=keyword_hit
    )
    return {
        "selection_rule": {
            "primary": "highest vague hit@10",
            "constraints": [
                "retrieval hit@10 >= keyword baseline hit@10 - 0.03",
                "all 5 name cases hit in top 3",
                "0 constraint violations",
                "at most 2 of 20 OOD queries return any vector hit",
            ],
        },
        "keyword_retrieval_baseline_hit_at_10": keyword_hit,
        "stage1": {
            "grid": {
                "min_similarity": ["none", 0.55, 0.60],
                "vector_margin": ["none", 0.05, 0.08, 0.12],
                "keyword_weight": 1.0,
                "pin_exact_name": False,
            },
            "results": stage1_results,
            "selected": stage1_best,
        },
        "stage2": {
            "grid": {
                "keyword_weight": [1.0, 1.5, 2.0],
                "pin_exact_name": ["off", "on"],
            },
            "base_config": base,
            "results": stage2_results,
        },
        "selected": selected,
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
    parser.add_argument(
        "--sweep",
        action="store_true",
        help="Run the two-stage threshold sweep and write threshold_sweep.json.",
    )
    parser.add_argument(
        "--ood-cases",
        type=Path,
        default=DEFAULT_OOD_CASES,
        help="OOD case JSONL used by --sweep.",
    )
    parser.add_argument(
        "--sweep-out",
        type=Path,
        default=DEFAULT_SWEEP_OUT,
        help="Output JSON path for --sweep.",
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

        if args.sweep:
            retrieval_cases = PROJECT_ROOT / "evaluation" / "retrieval_cases.jsonl"
            vague_cases = PROJECT_ROOT / "evaluation" / "vague_cases.jsonl"
            keyword_baseline_path = keyword_baseline_for(retrieval_cases)
            if keyword_baseline_path is None or not keyword_baseline_path.is_file():
                parser.error(
                    f"missing keyword retrieval baseline: {keyword_baseline_path}"
                )
            if not args.ood_cases.is_file():
                parser.error(f"missing OOD cases file: {args.ood_cases}")
            keyword_retrieval_baseline = json.loads(
                keyword_baseline_path.read_text(encoding="utf-8-sig")
            )
            report = run_sweep(
                conn,
                embedder=embedder,
                index=index,
                retrieval_cases=retrieval_cases,
                vague_cases=vague_cases,
                ood_cases=args.ood_cases,
                keyword_retrieval_baseline=keyword_retrieval_baseline,
            )
            args.sweep_out.parent.mkdir(parents=True, exist_ok=True)
            args.sweep_out.write_text(
                json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            selected = report.get("selected")
            print(f"Sweep complete. wrote {args.sweep_out}")
            if selected is None:
                print("No config satisfied all sweep constraints.")
                return 1
            print(f"Selected config: {_sweep_config_label(selected['config'])}")
            print(
                "  retrieval hit@10="
                f"{selected['retrieval']['hit_at_k_rate']:.3f} "
                f"vague hit@10={selected['vague']['hit_at_k_rate']:.3f} "
                f"ood vector-hit queries={selected['ood']['vector_hit_queries']}"
            )
            return 0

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
