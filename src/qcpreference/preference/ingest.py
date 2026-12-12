"""判定回流：采纳 / 退回当场变成下一批样例；粘注兜底走同一入口。"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Tuple

from ..models import content_key
from ..phi import phi_hint
from .store import PreferenceStore


def from_qc_records(store: PreferenceStore, records: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    positives: Dict[str, List[Dict[str, Any]]] = {}
    negatives: Dict[str, List[Dict[str, Any]]] = {}
    stats = {"accepted": 0, "rejected": 0, "paired": 0, "skipped_phi": 0}
    for record in records:
        text = str(record.get("draft_text") or record.get("comment") or "")
        if phi_hint(text):
            stats["skipped_phi"] += 1
            continue
        finding_id = str(record.get("finding_id") or "")
        if not finding_id:
            stats["skipped_phi"] += 1
            continue
        verdict = str(record.get("verdict") or "")
        bucket = positives if verdict == "accepted" else negatives if verdict == "rejected" else None
        if bucket is None:
            continue
        entry = {
            "finding_id": finding_id,
            "prompt": str(record.get("defect_desc") or record.get("prompt") or ""),
            "text": text,
            "defect_type": str(record.get("defect_type") or ""),
            "dept_code": str(record.get("dept_code") or ""),
            "label_source": str(record.get("label_source") or "批量回流"),
        }
        bucket.setdefault(finding_id, []).append(entry)
        stats["accepted" if bucket is positives else "rejected"] += 1
    for finding_id, pos in positives.items():
        neg = negatives.get(finding_id) or [b for b in store.query_by_finding(finding_id)["binary"]
                                            if b["label"] == "undesirable"]
        if pos and neg:
            rejected_text = neg[0].get("completion") if isinstance(neg[0], dict) else neg[0]["text"]
            store.insert_pair(pos[0]["prompt"], pos[0]["text"], rejected_text,
                              finding_id=finding_id, defect_type=pos[0]["defect_type"],
                              dept_code=pos[0]["dept_code"], label_source=pos[0]["label_source"])
            stats["paired"] += 1
        else:
            for item in pos:
                store.insert_binary(item["prompt"], item["text"], "desirable",
                                    finding_id=finding_id, defect_type=item["defect_type"],
                                    dept_code=item["dept_code"], label_source=item["label_source"])
    for finding_id, neg in negatives.items():
        if finding_id in positives:
            continue
        existing_pos = [b for b in store.query_by_finding(finding_id)["binary"]
                        if b["label"] == "desirable"]
        if existing_pos and neg:
            store.insert_pair(existing_pos[0]["prompt"], existing_pos[0]["completion"], neg[0]["text"],
                              finding_id=finding_id, defect_type=neg[0]["defect_type"],
                              dept_code=neg[0]["dept_code"], label_source=neg[0]["label_source"])
            stats["paired"] += 1
            continue
        for item in neg:
            store.insert_binary(item["prompt"], item["text"], "undesirable",
                                finding_id=finding_id, defect_type=item["defect_type"],
                                dept_code=item["dept_code"], label_source=item["label_source"])
    return stats


def add_sticky_note(store: PreferenceStore, comment: str, verdict: str, *,
                    finding_id: str = "NOTE", dept_code: str = "", defect_type: str = "",
                    label_source: str = "托盘粘注") -> Tuple[bool, str, str]:
    hint = phi_hint(comment)
    if hint:
        return False, hint, ""
    if verdict not in ("accepted", "rejected"):
        return False, "判定仅允许 accepted / rejected", ""
    label = "desirable" if verdict == "accepted" else "undesirable"
    digest = content_key(comment + "|" + label)
    sample_id = store.insert_binary("主任批注", comment.strip(), label,
                                    finding_id=finding_id or "NOTE", dept_code=dept_code,
                                    defect_type=defect_type, label_source=label_source,
                                    content_hash=digest)
    return True, "已入池", str(sample_id)
