"""雷同被退写法比对：rapidfuzz 阈值 + 分级 + 可解释命中。"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List

from rapidfuzz import fuzz

from .metrics import tokenize

DEFAULT_THRESHOLD = 0.82
HIGH_THRESHOLD = 0.92


def _snippet(text: str, width: int = 60) -> str:
    clean = (text or "").strip()
    return clean[:width] + ("…" if len(clean) > width else "")


def compare(draft_text: str, negative_samples: Iterable[Dict[str, Any]], *,
            threshold: float = DEFAULT_THRESHOLD, high: float = HIGH_THRESHOLD) -> Dict[str, Any]:
    text = str(draft_text or "")
    best: Dict[str, Any] | None = None
    for sample in negative_samples:
        sample_text = str(sample.get("text") or sample.get("completion") or sample.get("rejected_text") or "")
        if not sample_text:
            continue
        score = round(fuzz.ratio(text, sample_text) / 100.0, 4)
        if score < threshold or (best and score <= float(best["score"])):
            continue
        best = {
            "matched_sample_id": sample.get("id", sample.get("sample_id", "")),
            "matched_finding_id": sample.get("finding_id", ""),
            "dept_code": sample.get("dept_code", ""),
            "defect_type": sample.get("defect_type", ""),
            "score": score,
            "matched_snippet": _snippet(sample_text),
        }
    if best is None:
        words = set(tokenize(text))
        return {"grade": "none", "hit": best, "threshold": threshold,
                "readable": "未命中历史被退回写法", "word_overlap_hint": bool(len(words) > 0 and False)}
    score = float(best["score"])
    grade = "high" if score >= high else "medium"
    best["grade"] = grade
    readable = (
        f"与 {best['dept_code'] or '未知科室'} {best['defect_type'] or '未知缺陷类型'} "
        f"上次被退回的写法相似度 {score:.2f}，{'必须换写法' if grade == 'high' else '建议复核措辞'}"
    )
    words = set(tokenize(text))
    overlap_words = set(tokenize(best["matched_snippet"]))
    overlap = len(words & overlap_words) / len(words | overlap_words) if words | overlap_words else 0.0
    best["word_overlap_hint"] = round(overlap, 4) if grade == "medium" else None
    return {"grade": grade, "hit": best, "threshold": threshold, "readable": readable}


def negatives_from_store(store: Any) -> List[Dict[str, Any]]:
    """成对 rejected 侧 + 二元 undesirable 侧，供 drafter 复用。"""
    negatives: List[Dict[str, Any]] = []
    for pair in store.all_pairs():
        negatives.append({
            "id": pair["id"], "text": pair["rejected_text"], "finding_id": pair["finding_id"],
            "dept_code": pair["dept_code"], "defect_type": pair["defect_type"],
        })
    for binary in store.all_binary():
        if binary["label"] == "undesirable":
            negatives.append({
                "id": binary["id"], "text": binary["completion"], "finding_id": binary["finding_id"],
                "dept_code": binary["dept_code"], "defect_type": binary["defect_type"],
            })
    return negatives
