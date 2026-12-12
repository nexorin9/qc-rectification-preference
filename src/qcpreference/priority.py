"""优先序与分布：同一份数据出逐条排序、分组分布与高发类型。"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, Iterable, List

IMPACT_WEIGHTS = {"high": 6, "medium": 3, "low": 1}


def impact_weight(level: str, weights: Dict[str, int] | None = None) -> int:
    table = weights or IMPACT_WEIGHTS
    return int(table.get(str(level).strip().lower(), table["low"]))


def score_of(finding: Any, weights: Dict[str, int] | None = None) -> int:
    recurrence = int(getattr(finding, "recurrence_count", 0) or 0)
    return recurrence * impact_weight(getattr(finding, "impact_level", "low"), weights)


def rank(findings: Iterable[Any], weights: Dict[str, int] | None = None) -> List[dict]:
    scored = []
    for index, finding in enumerate(findings):
        item = finding.to_dict() if hasattr(finding, "to_dict") else dict(finding)
        item["score"] = score_of(finding, weights)
        item["_input_index"] = index
        scored.append(item)
    scored.sort(key=lambda x: (-x["score"], x.get("defect_type", ""), x["_input_index"]))
    for position, item in enumerate(scored, start=1):
        item["priority_rank"] = position
    return scored


def distribution(rows: Iterable[Dict[str, Any]]) -> Dict[str, List[dict]]:
    grouped: Dict[str, Dict[str, List[Dict[str, Any]]]] = {
        "defect_type": defaultdict(list), "dept_code": defaultdict(list),
    }
    for row in rows:
        for dimension in grouped:
            grouped[dimension][str(row.get(dimension, ""))].append(row)
    result: Dict[str, List[dict]] = {}
    for dimension, buckets in grouped.items():
        entries = []
        for key, items in buckets.items():
            scores = sorted(int(x.get("score") or 0) for x in items)
            mid = len(scores) // 2
            median = scores[mid] if len(scores) % 2 else (scores[mid - 1] + scores[mid]) / 2
            entries.append({
                "key": key,
                "count": len(items),
                "priority_median": median,
                "similarity_high": sum(1 for x in items if x.get("similarity_grade") == "high"),
                "pick_success": sum(1 for x in items if x.get("candidate_pick")),
            })
        result[dimension] = sorted(entries, key=lambda x: (-x["count"], x["key"]))
    return result


def top_types(rows: Iterable[Dict[str, Any]], n: int = 5) -> List[dict]:
    buckets: Dict[str, Dict[str, int]] = defaultdict(lambda: {"count": 0, "recurrence": 0})
    for row in rows:
        key = str(row.get("defect_type", ""))
        buckets[key]["count"] += 1
        buckets[key]["recurrence"] += int(row.get("recurrence_count") or 0)
    entries = [{"defect_type": k, **v} for k, v in buckets.items()]
    return sorted(entries, key=lambda x: (-x["recurrence"], -x["count"], x["defect_type"]))[:n]
