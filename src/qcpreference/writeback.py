"""确认回写闸门：代码层守门，绕过界面也拦得住；退回不删历史。"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Tuple

from . import audit, clauses, storage
from .errors import QCPError
from .models import DraftRecord
from .workflow import StateMachine, idempotency_key

BODY_FIELDS = (
    "finding_id", "dept_code", "defect_type", "draft_text", "cited_rule_code",
    "source_ref", "candidate_pick", "model_confidence_hint", "status",
)


def guard(record: DraftRecord, confirmed: bool) -> Tuple[bool, str]:
    if record.status != "awaiting_confirm":
        return False, f"状态 {record.status} 非待确认，禁止回写"
    if not confirmed:
        return False, "未逐条确认，出站写调用数必须为 0"
    if not record.draft_text.strip():
        return False, "正文为空，禁止回写"
    if any(flag in ("PHI_DETECTED",) for flag in record.flags):
        return False, "命中患者标识或安全拦截，禁止回写"
    if record.cited_rule_code:
        refs = clauses.refs_for(record.finding_id)
        if not any(str(r["code"]) == record.cited_rule_code for r in refs):
            return False, "引用条款与版本快照不一致，禁止回写"
    return True, ""


def build_body(record: DraftRecord, *, confirmed: bool = True) -> Dict[str, Any]:
    body = {
        "finding_id": record.finding_id,
        "dept_code": record.dept_code,
        "defect_type": record.defect_type,
        "draft_text": record.draft_text,
        "cited_rule_code": record.cited_rule_code,
        "source_ref": list(record.source_ref),
        "candidate_pick": record.candidate_pick,
        "model_confidence_hint": float(record.model_confidence_hint),
        "status": "confirmed" if confirmed else "draft",
        "iso_week": record.iso_week,
    }
    missing = [k for k in BODY_FIELDS if k not in body]
    if missing:
        raise QCPError("QC_SCHEMA_MISMATCH", "出站 body 缺字段：" + ",".join(missing))
    return body


def writeback_batch(records: Iterable[DraftRecord], confirmed_ids: Iterable[str],
                    qc_client: Any, *, states: StateMachine | None = None,
                    batch_id: str = "batch") -> Dict[str, Any]:
    states = states or StateMachine()
    confirmed = set(confirmed_ids)
    results = {"attempted": 0, "written": 0, "blocked": 0, "deduped": 0, "receipts": []}
    for record in records:
        ok, reason = guard(record, record.finding_id in confirmed)
        if not ok:
            results["blocked"] += 1
            continue
        key = idempotency_key(record.dept_code, record.finding_id, record.iso_week)
        existing = storage.row("SELECT * FROM idempotency_receipts WHERE key=?", (key,))
        if existing:
            results["deduped"] += 1
            results["receipts"].append({"key": key, "receipt_id": existing["response_summary"],
                                        "status": "deduped"})
            continue
        results["attempted"] += 1
        receipt = qc_client.write_rectification(build_body(record, confirmed=True))
        summary = qc_client.response_summary(receipt)
        storage.insert_many(
            "INSERT INTO idempotency_receipts(key,finding_id,dept_code,iso_week,response_summary) VALUES(?,?,?,?,?)",
            [(key, record.finding_id, record.dept_code, record.iso_week,
              __import__("json").dumps(summary, ensure_ascii=False, sort_keys=True))],
        )
        audit.record_writeback(finding_id=record.finding_id, idempotency_key=key,
                               status="confirmed", request_id=f"{batch_id}:{key[:12]}",
                               response_summary=summary)
        current = states.current_state(record.finding_id)
        if current == "pending_draft":
            states.transition(record.finding_id, "drafted", "writeback precondition")
            states.transition(record.finding_id, "awaiting_confirm", "writeback precondition")
        elif current == "drafted":
            states.transition(record.finding_id, "awaiting_confirm", "writeback precondition")
        states.transition(record.finding_id, "written_back", "confirmed manual writeback")
        results["written"] += 1
        results["receipts"].append({"key": key, "receipt_id": receipt["receipt_id"], "status": "written"})
    return results


def reject_record(finding_id: str, store: Any, reason: str, states: StateMachine | None = None) -> None:
    """主任退回：进 rejected 态 + 负样例入池；历史回写行保持不动。"""
    states = states or StateMachine()
    current = states.current_state(finding_id)
    if current in ("written_back", "awaiting_confirm", "drafted"):
        states.transition(finding_id, "rejected", reason)
    store.insert_binary("主任退回", reason, "undesirable", finding_id=finding_id,
                        label_source="批量回流")
