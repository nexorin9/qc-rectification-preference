"""起草前混合召回：成对 + 二元并召，过滤、排序、预算截断，可解释。"""
from __future__ import annotations

from typing import Any, Dict, List

from .store import PreferenceStore


def recall(store: PreferenceStore, defect_type: str, dept_code: str,
           max_pairs: int = 2, max_binary: int = 3) -> Dict[str, Any]:
    direct = store.query_by_type_dept(defect_type, dept_code)
    pairs = list(direct["pairs"])
    binaries = list(direct["binary"])
    relaxed = False
    if not pairs and not binaries:
        pairs = [p for p in store.all_pairs() if p.get("defect_type") == defect_type]
        binaries = [b for b in store.all_binary() if b.get("defect_type") == defect_type]
        relaxed = bool(pairs or binaries)
    if not pairs and not binaries:
        relaxed = False

    def sort_key(item: dict):
        return (
            1 if item.get("dept_code") == dept_code else 0,
            1 if item.get("defect_type") == defect_type else 0,
            str(item.get("created_at") or ""),
            int(item.get("id") or 0),
        )

    pairs = sorted(pairs, key=sort_key, reverse=True)[:max_pairs]
    binaries = sorted(binaries, key=sort_key, reverse=True)[:max_binary]
    reason = "none"
    if pairs and binaries:
        reason = "type_only" if relaxed else "exact_dept_type"
    elif pairs or binaries:
        reason = "type_only" if relaxed else "exact_dept_type"
    matched = [int(x["id"]) for x in pairs] + [int(x["id"]) for x in binaries]
    return {
        "pairs": [{k: p.get(k, "") for k in ("id", "prompt", "chosen_text", "rejected_text",
                                             "finding_id", "label_source")} for p in pairs],
        "binary": [{k: b.get(k, "") for k in ("id", "prompt", "completion", "label",
                                              "finding_id", "label_source")} for b in binaries],
        "recall_reason": reason,
        "relaxed_scope": relaxed,
        "matched_sample_ids": matched,
        "budget": {"pairs": max_pairs, "binary": max_binary},
    }
