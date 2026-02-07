"""
Query logging and gap reporting.
Logs every query with inputs, results, and relaxations.
Reports frequently requested but missing specs.
"""

import json
import os
import time
from pathlib import Path
from collections import Counter
from typing import Optional

LOG_DIR = Path(__file__).parent / "logs"
QUERY_LOG_FILE = LOG_DIR / "queries.jsonl"
GAP_REPORT_FILE = LOG_DIR / "gap_report.json"


def _ensure_log_dir():
    LOG_DIR.mkdir(exist_ok=True)


def log_query(query: dict, result: dict, request_id: Optional[str] = None):
    """
    Append a query log entry (JSONL format).
    """
    _ensure_log_dir()
    entry = {
        "timestamp": time.time(),
        "request_id": request_id or f"q-{int(time.time()*1000)}",
        "query": {
            "categorical": query.get("categorical", {}),
            "numeric": query.get("numeric", {}),
            "tolerances": query.get("tolerances", {}),
            "hard": query.get("hard", {}),
            "prefer_cheapest": query.get("prefer_cheapest", False),
        },
        "result_summary": {
            "total_candidates": result.get("total_candidates", 0),
            "hard_filter_passed": result.get("hard_filter_passed", 0),
            "best_match_sku": (
                result["best_match"]["product"]["sku"]
                if result.get("best_match") else None
            ),
            "best_match_score": (
                result["best_match"]["score"]["total_score"]
                if result.get("best_match") else None
            ),
            "alternatives_count": len(result.get("alternatives", [])),
            "relaxations_applied": result.get("relaxations_applied", []),
        },
    }
    with open(QUERY_LOG_FILE, "a") as f:
        f.write(json.dumps(entry, default=str) + "\n")


def get_query_logs(limit: int = 100) -> list[dict]:
    """Read recent query logs."""
    _ensure_log_dir()
    if not QUERY_LOG_FILE.exists():
        return []
    entries = []
    with open(QUERY_LOG_FILE, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries[-limit:]


def generate_gap_report(logs: Optional[list[dict]] = None) -> dict:
    """
    Analyze query logs to find:
    - Frequently requested specs that have no matching SKU
    - Fields frequently missing in the catalog
    """
    if logs is None:
        logs = get_query_logs(limit=1000)

    no_match_queries = [
        log for log in logs
        if log.get("result_summary", {}).get("best_match_sku") is None
    ]

    relaxed_queries = [
        log for log in logs
        if log.get("result_summary", {}).get("relaxations_applied")
    ]

    # Count requested product types with no match
    no_match_product_types = Counter()
    no_match_specs = Counter()
    relaxation_frequency = Counter()

    for log in no_match_queries:
        cat = log.get("query", {}).get("categorical", {})
        num = log.get("query", {}).get("numeric", {})
        if cat.get("product_type"):
            no_match_product_types[cat["product_type"]] += 1
        # Track specific spec combos
        spec_parts = []
        for k, v in cat.items():
            if v is not None:
                spec_parts.append(f"{k}={v}")
        for k, v in num.items():
            if v is not None:
                spec_parts.append(f"{k}={v}")
        if spec_parts:
            no_match_specs[" | ".join(sorted(spec_parts))] += 1

    for log in relaxed_queries:
        for r in log.get("result_summary", {}).get("relaxations_applied", []):
            relaxation_frequency[r] += 1

    report = {
        "total_queries": len(logs),
        "no_match_count": len(no_match_queries),
        "relaxed_count": len(relaxed_queries),
        "no_match_rate": (
            round(len(no_match_queries) / len(logs) * 100, 1)
            if logs else 0
        ),
        "frequently_requested_no_match": dict(no_match_product_types.most_common(10)),
        "top_no_match_specs": dict(no_match_specs.most_common(10)),
        "frequent_relaxations": dict(relaxation_frequency.most_common(10)),
    }

    _ensure_log_dir()
    with open(GAP_REPORT_FILE, "w") as f:
        json.dump(report, f, indent=2, default=str)

    return report
