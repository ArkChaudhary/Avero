from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.eval_hybrid import (
    compare_to_baseline,
    keyword_baseline_for,
    load_recommendation,
    model_slug,
    output_path_for,
    select_best_sweep_config,
)


def test_model_slug_matches_cache_layout() -> None:
    assert model_slug("BAAI/bge-small-en-v1.5") == "BAAI_bge-small-en-v1.5"
    assert model_slug("sentence-transformers/all-MiniLM-L6-v2") == (
        "sentence-transformers_all-MiniLM-L6-v2"
    )


def test_load_recommendation_reads_model_prefixes_and_threshold(
    tmp_path: Path,
) -> None:
    results = tmp_path / "results.json"
    results.write_text(
        json.dumps(
            {
                "recommended_model": "model-b",
                "models": [
                    {
                        "model_name": "model-a",
                        "query_prefix": "a: ",
                        "document_prefix": "",
                        "threshold_recommendation": {
                            "recommended_min_similarity": 0.1
                        },
                    },
                    {
                        "model_name": "model-b",
                        "query_prefix": "query: ",
                        "document_prefix": "passage: ",
                        "threshold_recommendation": {
                            "recommended_min_similarity": 0.42
                        },
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    recommendation = load_recommendation(results)

    assert recommendation == {
        "model": "model-b",
        "query_prefix": "query: ",
        "document_prefix": "passage: ",
        "min_similarity": 0.42,
    }


def test_load_recommendation_defaults_missing_threshold(tmp_path: Path) -> None:
    results = tmp_path / "results.json"
    results.write_text(
        json.dumps(
            {
                "recommended_model": "model",
                "models": [{"model_name": "model"}],
            }
        ),
        encoding="utf-8",
    )

    recommendation = load_recommendation(results)

    assert recommendation["min_similarity"] == 0.0
    assert recommendation["query_prefix"] == ""


def test_output_path_for_known_case_files(tmp_path: Path) -> None:
    assert output_path_for(Path("retrieval_cases.jsonl"), tmp_path).name == (
        "baseline_hybrid_retrieval.json"
    )
    assert output_path_for(Path("vague_cases.jsonl"), tmp_path).name == (
        "baseline_hybrid_vague.json"
    )
    assert output_path_for(Path("name_cases.jsonl"), tmp_path).name == (
        "baseline_hybrid_name_cases.json"
    )


def test_keyword_baseline_for_known_case_files() -> None:
    assert keyword_baseline_for(Path("retrieval_cases.jsonl")) is not None
    assert keyword_baseline_for(Path("retrieval_cases.jsonl")).name == (
        "baseline_retrieval.json"
    )
    assert keyword_baseline_for(Path("vague_cases.jsonl")).name == (
        "baseline_vague.json"
    )
    assert keyword_baseline_for(Path("other_cases.jsonl")) is None


def test_compare_to_baseline_reports_case_regressions_and_gains() -> None:
    baseline = {
        "aggregate": {"hit_at_k_rate": 0.8, "mean_precision_at_k": 0.5},
        "per_case": [
            {"id": "a", "hit_at_k": True},
            {"id": "b", "hit_at_k": True},
            {"id": "c", "hit_at_k": False},
        ],
    }
    result = {
        "aggregate": {"hit_at_k_rate": 0.7, "mean_precision_at_k": 0.6},
        "per_case": [
            {"id": "a", "hit_at_k": True},
            {"id": "b", "hit_at_k": False},
            {"id": "c", "hit_at_k": True},
        ],
    }

    comparison = compare_to_baseline(result, baseline)

    assert comparison["regressions"] == ["b"]
    assert comparison["gains"] == ["c"]
    assert comparison["baseline_hit_at_k"] == 0.8
    assert comparison["hit_at_k_delta"] == pytest.approx(-0.1)
    assert comparison["precision_delta"] == pytest.approx(0.1)



def test_select_best_sweep_config_applies_constraints_and_prefers_vague() -> None:
    results = [
        {
            "config": {"min_similarity": 0.0, "vector_margin": None, "keyword_weight": 1.0, "pin_exact_name": False},
            "retrieval": {"hit_at_k_rate": 0.95, "total_constraint_violations": 0},
            "vague": {"hit_at_k_rate": 0.6, "total_constraint_violations": 0},
            "ood": {"vector_hit_queries": 1},
            "all_name_cases_hit_top3": True,
        },
        {
            # Higher vague but fails retrieval guardrail.
            "config": {"min_similarity": 0.0, "vector_margin": 0.05, "keyword_weight": 1.0, "pin_exact_name": False},
            "retrieval": {"hit_at_k_rate": 0.90, "total_constraint_violations": 0},
            "vague": {"hit_at_k_rate": 0.9, "total_constraint_violations": 0},
            "ood": {"vector_hit_queries": 0},
            "all_name_cases_hit_top3": True,
        },
        {
            # Eligible and best vague among eligible.
            "config": {"min_similarity": 0.55, "vector_margin": 0.08, "keyword_weight": 1.0, "pin_exact_name": False},
            "retrieval": {"hit_at_k_rate": 0.97, "total_constraint_violations": 0},
            "vague": {"hit_at_k_rate": 0.8, "total_constraint_violations": 0},
            "ood": {"vector_hit_queries": 2},
            "all_name_cases_hit_top3": True,
        },
        {
            # Fails OOD guardrail.
            "config": {"min_similarity": 0.0, "vector_margin": None, "keyword_weight": 2.0, "pin_exact_name": True},
            "retrieval": {"hit_at_k_rate": 0.98, "total_constraint_violations": 0},
            "vague": {"hit_at_k_rate": 0.85, "total_constraint_violations": 0},
            "ood": {"vector_hit_queries": 3},
            "all_name_cases_hit_top3": True,
        },
        {
            # Fails name-case guardrail.
            "config": {"min_similarity": 0.6, "vector_margin": None, "keyword_weight": 1.0, "pin_exact_name": False},
            "retrieval": {"hit_at_k_rate": 0.99, "total_constraint_violations": 0},
            "vague": {"hit_at_k_rate": 0.84, "total_constraint_violations": 0},
            "ood": {"vector_hit_queries": 0},
            "all_name_cases_hit_top3": False,
        },
    ]

    selected = select_best_sweep_config(results, keyword_retrieval_hit_at_10=0.97)

    assert selected is not None
    assert selected["config"]["min_similarity"] == 0.55
    assert selected["config"]["vector_margin"] == 0.08
    assert selected["vague"]["hit_at_k_rate"] == 0.8


def test_select_best_sweep_config_returns_none_when_no_eligible() -> None:
    results = [
        {
            "config": {"min_similarity": 0.0, "vector_margin": None, "keyword_weight": 1.0, "pin_exact_name": False},
            "retrieval": {"hit_at_k_rate": 0.90, "total_constraint_violations": 0},
            "vague": {"hit_at_k_rate": 0.9, "total_constraint_violations": 0},
            "ood": {"vector_hit_queries": 0},
            "all_name_cases_hit_top3": True,
        }
    ]
    assert select_best_sweep_config(results, keyword_retrieval_hit_at_10=0.97) is None
