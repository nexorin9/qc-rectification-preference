"""配对构造：finding_id 优先 → defect_type + dept_code 退化；不近似凑对。"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List

from .store import PreferenceStore


def build_pairs(store: PreferenceStore, finding_id: str, defect_type: str,
                dept_code: str) -> Dict[str, Any]:
    scoped = store.query_by_finding(finding_id)
    pairs = list(scoped["pairs"])
    reason = "finding_id_exact" if pairs else "no_pair_found"
    relaxed = False
    if not pairs:
        pairs = list(store.query_by_type_dept(defect_type, dept_code)["pairs"])
        if pairs:
            reason = "type_dept_relaxed"
            relaxed = True

    # 同一 finding_id 下多条时按 created_at 取最近一条为当前口径，其余留作演化历史。
    current: List[dict] = []
    history: List[dict] = []
    by_finding: Dict[str, List[dict]] = {}
    for pair in pairs:
        by_finding.setdefault(str(pair["finding_id"]), []).append(pair)
    for fid, group in by_finding.items():
        ordered = sorted(group, key=lambda p: (str(p["created_at"]), int(p["id"])), reverse=True)
        current.append(ordered[0])
        history.extend(ordered[1:])

    extras: List[dict] = []
    for pair in current:
        binary = store.query_by_finding(str(pair["finding_id"]))["binary"] if relaxed else scoped["binary"]
        extras.extend([b for b in binary if b.get("label") == "undesirable"])
    enriched = []
    for pair in current:
        item = dict(pair)
        item["label_source"] = pair.get("label_source", "批量回流")
        enriched.append({
            "prompt": item["prompt"],
            "chosen_text": item["chosen_text"],
            "rejected_text": item["rejected_text"],
            "finding_id": item["finding_id"],
            "label": item["label"],
            "label_source": item["label_source"],
            "created_at": item["created_at"],
            "sample_id": item["id"],
        })
    return {
        "pairs": enriched,
        "pairs_with_extras": [{"pair": p, "extra_negatives": extras} for p in enriched],
        "history": history,
        "reason": reason,
        "relaxed_scope": relaxed,
    }
