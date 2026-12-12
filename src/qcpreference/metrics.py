"""指标层：jieba 分词 → 自实现 ROUGE-L（LCS → F1）→ 逐条与分组汇总。"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, Iterable, List

import jieba

jieba.setLogLevel(60)


def tokenize(text: str) -> list[str]:
    return [t for t in jieba.lcut(str(text or "")) if t.strip()]


def lcs_length(a: List[str], b: List[str]) -> int:
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    for token in a:
        current = [0]
        for j, other in enumerate(b, start=1):
            current.append(prev[j - 1] + 1 if token == other else max(prev[j], current[j - 1]))
        prev = current
    return prev[-1]


def rouge_l(reference: str, candidate: str) -> Dict[str, float]:
    ref, cand = tokenize(reference), tokenize(candidate)
    lcs = lcs_length(ref, cand)
    precision = lcs / len(cand) if cand else 0.0
    recall = lcs / len(ref) if ref else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"lcs": float(lcs), "precision": round(precision, 6),
            "recall": round(recall, 6), "f1": round(f1, 6)}


def per_item(record: Dict[str, Any], reference: str = "") -> Dict[str, Any]:
    text = str(record.get("draft_text") or "")
    ref = reference or str(record.get("reference_text") or "")
    score = rouge_l(ref, text) if ref else {"lcs": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0}
    extra = record.get("extra") or {}
    director = str(extra.get("director_verdict") or "")
    expected_side = str(extra.get("expected_side") or "")
    picked = str(record.get("candidate_pick") or "")
    hit = bool(director == "accepted" and (not expected_side or picked == expected_side))
    return {
        "finding_id": record.get("finding_id", ""),
        "dept_code": record.get("dept_code", ""),
        "defect_type": record.get("defect_type", ""),
        "rouge_l": score,
        "director_verdict": director,
        "candidate_pick": picked,
        "pick_hit": hit,
        "empty_talk_repeated": bool(extra.get("empty_talk") and record.get("similarity_grade") == "high"),
        "status": record.get("status", ""),
    }


def group_summary(items: List[Dict[str, Any]]) -> Dict[str, List[dict]]:
    grouped: Dict[str, Dict[str, List[dict]]] = {"defect_type": defaultdict(list), "dept_code": defaultdict(list)}
    for item in items:
        grouped["defect_type"][str(item["defect_type"])].append(item)
        grouped["dept_code"][str(item["dept_code"])].append(item)
    result: Dict[str, List[dict]] = {}
    for dimension, buckets in grouped.items():
        output = []
        for key, rows in buckets.items():
            values = [float(r["rouge_l"]["f1"]) for r in rows]
            output.append({
                "key": key,
                "count": len(rows),
                "mean_rouge_l_f1": round(sum(values) / len(values), 6) if values else 0.0,
                "pick_hits": sum(1 for r in rows if r["pick_hit"]),
                "similarity_high": sum(1 for r in rows if str(r.get("similarity_grade")) == "high"),
            })
        result[dimension] = sorted(output, key=lambda x: (-x["count"], x["key"]))
    return result


def build_batch_score(records: Iterable[Dict[str, Any]], references: Dict[str, str] | None = None) -> Dict[str, Any]:
    references = references or {}
    items = [per_item(r, references.get(str(r.get("finding_id")), "")) for r in records]
    evaluated = [i for i in items if i["director_verdict"]]
    hit_rate = (sum(1 for i in evaluated if i["pick_hit"]) / len(evaluated)) if evaluated else 0.0
    repetition = (sum(1 for i in items if i["empty_talk_repeated"]) / len(items)) if items else 0.0
    return {
        "items": items,
        "groups": group_summary(items),
        "metrics": {
            "pick_hit_rate": round(hit_rate, 6),
            "pick_hit_numerator": sum(1 for i in evaluated if i["pick_hit"]),
            "pick_hit_denominator": len(evaluated),
            "empty_talk_repetition_rate": round(repetition, 6),
            "empty_talk_numerator": sum(1 for i in items if i["empty_talk_repeated"]),
            "empty_talk_denominator": len(items),
        },
    }
