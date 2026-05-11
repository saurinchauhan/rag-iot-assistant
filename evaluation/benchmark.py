"""Async benchmark runner. Usage: python -m evaluation.benchmark [--k N] [--no-llm] [--dataset PATH]"""

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path

from evaluation.metrics import (
    groundedness,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
)

_DATASETS_DIR = Path(__file__).parent / "datasets"
_REPORTS_DIR = Path(__file__).parent / "reports"

THRESHOLDS = {
    "mean_recall_at_k": 0.70,
    "mean_mrr": 0.60,
    "mean_groundedness": 0.40,
}


async def run_benchmark(
    dataset_path: Path | None = None,
    k: int = 5,
    run_llm: bool = True,
) -> dict:
    from backend.app.logging import configure_logging
    from backend.retrieval.query_service import QueryService
    from backend.services.llm_provider import OpenAILLMProvider

    configure_logging("WARNING")

    if dataset_path is None:
        dataset_path = _DATASETS_DIR / "iot_benchmark.jsonl"

    questions = []
    with open(dataset_path) as f:
        for line in f:
            line = line.strip()
            if line:
                questions.append(json.loads(line))

    query_svc = QueryService()
    llm = OpenAILLMProvider() if run_llm else None

    results = []
    for q in questions:
        filter_dict = {"source": q["source_filter"]} if q.get("source_filter") else None

        retrieve_result = await query_svc.retrieve(q["question"], k=k, filter=filter_dict)
        chunks = retrieve_result["chunks"]
        contents = [c.content for c in chunks]

        rec = recall_at_k(contents, q["expected_keywords"], k)
        prec = precision_at_k(contents, q["expected_keywords"], k)
        mrr = mean_reciprocal_rank(contents, q["expected_keywords"])

        result: dict = {
            "id": q["id"],
            "question": q["question"],
            "chunks_retrieved": len(chunks),
            "recall_at_k": round(rec, 4),
            "precision_at_k": round(prec, 4),
            "mrr": round(mrr, 4),
        }

        if run_llm and llm:
            answer = await llm.complete(retrieve_result["messages"])
            gnd = groundedness(answer, contents)
            result["answer"] = answer
            result["groundedness"] = round(gnd, 4)

        results.append(result)
        gnd_str = f" groundedness={result.get('groundedness', 'n/a')}" if run_llm else ""
        print(f"  [{q['id']}] recall={rec:.2f} mrr={mrr:.2f}{gnd_str}")

    n = len(results)
    aggregate: dict = {
        "mean_recall_at_k": round(sum(r["recall_at_k"] for r in results) / n, 4),
        "mean_precision_at_k": round(sum(r["precision_at_k"] for r in results) / n, 4),
        "mean_mrr": round(sum(r["mrr"] for r in results) / n, 4),
    }
    if run_llm:
        aggregate["mean_groundedness"] = round(
            sum(r.get("groundedness", 0.0) for r in results) / n, 4
        )

    report = {
        "timestamp": datetime.utcnow().isoformat(),
        "k": k,
        "run_llm": run_llm,
        "questions": n,
        "aggregate": aggregate,
        "results": results,
    }

    _REPORTS_DIR.mkdir(exist_ok=True)
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    report_path = _REPORTS_DIR / f"benchmark_{ts}.json"
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\n  Report saved: {report_path}")

    return report


def check_thresholds(report: dict) -> bool:
    agg = report["aggregate"]
    passed = True
    for metric, threshold in THRESHOLDS.items():
        if metric not in agg:
            continue
        value = agg[metric]
        status = "PASS" if value >= threshold else "FAIL"
        if value < threshold:
            passed = False
        print(f"  {status}  {metric}: {value:.3f}  (threshold >= {threshold})")
    return passed


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run RAG evaluation benchmark")
    parser.add_argument("--k", type=int, default=5, help="Chunks to retrieve per question")
    parser.add_argument("--no-llm", action="store_true", help="Retrieval-only (skip LLM calls)")
    parser.add_argument("--dataset", type=str, default=None, help="Path to JSONL dataset file")
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    dataset_path = Path(args.dataset) if args.dataset else None

    print(f"\nBenchmark  k={args.k}  llm={'off' if args.no_llm else 'on'}")
    print("-" * 50)

    report = asyncio.run(run_benchmark(dataset_path, k=args.k, run_llm=not args.no_llm))

    print("\nAggregate metrics:")
    for key, value in report["aggregate"].items():
        print(f"  {key}: {value:.3f}")

    print("\nThreshold check:")
    passed = check_thresholds(report)

    if not passed:
        print("\nSome thresholds not met — tune chunk_size, min_score, or RRF constant before Phase 6.")
        raise SystemExit(1)
    else:
        print("\nAll thresholds met — ready for Phase 6.")
