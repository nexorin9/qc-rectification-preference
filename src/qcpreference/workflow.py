"""流程层：六态状态机、三键实体绑定、批量幂等与断点续跑。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from . import storage
from .errors import ErrorCode, QCPError
from .models import DraftRecord, Finding

STATES = ("pending_draft", "drafted", "awaiting_confirm", "written_back", "rejected", "rewritten")
ALLOWED: Dict[str, tuple[str, ...]] = {
    "pending_draft": ("drafted", "rejected"),
    "drafted": ("awaiting_confirm", "rejected"),
    "awaiting_confirm": ("written_back", "rejected", "rewritten"),
    "written_back": ("rejected",),
    "rejected": ("rewritten",),
    "rewritten": ("awaiting_confirm", "rejected"),
}


def idempotency_key(dept_code: str, finding_id: str, iso_week: str) -> str:
    raw = f"{dept_code or ''}|{finding_id or ''}|{iso_week or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class StateMachine:
    def current_state(self, finding_id: str) -> str:
        row = storage.row(
            "SELECT to_state FROM workflow_states WHERE finding_id=? AND to_state NOT LIKE 'ILLEGAL:%' "
            "ORDER BY id DESC LIMIT 1", (finding_id,),
        )
        return str(row["to_state"]) if row else "pending_draft"

    def history(self, finding_id: str) -> List[dict]:
        return storage.rows("SELECT * FROM workflow_states WHERE finding_id=? ORDER BY id", (finding_id,))

    def transition(self, finding_id: str, to_state: str, reason: str = "") -> str:
        if to_state not in STATES:
            raise QCPError(ErrorCode.UNKNOWN, f"未知业务状态：{to_state}")
        from_state = self.current_state(finding_id)
        if from_state == to_state:
            return to_state
        if to_state not in ALLOWED[from_state]:
            detail = {"from": from_state, "to": to_state, "reason": reason}
            storage.insert_many(
                "INSERT INTO workflow_states(finding_id,from_state,to_state,reason) VALUES(?,?,?,?)",
                [(finding_id, from_state, "ILLEGAL:" + to_state, str(detail))],
            )
            raise QCPError(ErrorCode.UNKNOWN, f"非法状态跃迁 {from_state} → {to_state}", detail=detail)
        storage.insert_many(
            "INSERT INTO workflow_states(finding_id,from_state,to_state,reason) VALUES(?,?,?,?)",
            [(finding_id, from_state, to_state, reason)],
        )
        return to_state

    @staticmethod
    def _stage(error: QCPError) -> str:
        code = error.code.value
        if code.startswith("QC_"):
            return "writeback" if "AUTH" in code or "SERVICE" in code else "read"
        if code == "FINDING_INCOMPLETE":
            return "read"
        return "pick" if "SCORE" in code or "PARSE" in code else "draft"


def resume_keys(drafts_path: str | Path) -> set[str]:
    path = Path(drafts_path)
    if not path.exists():
        return set()
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("status") in ("drafted", "awaiting_confirm", "written_back"):
            keys.add(idempotency_key(row.get("dept_code", ""), row.get("finding_id", ""), row.get("iso_week", "")))
    return keys


class BatchRunner:
    """批跑：保序、单条失败隔离、断点续跑、逐条回调。"""

    def __init__(self, process_one: Callable[[Finding, str], DraftRecord], *,
                 drafts_path: str | Path, iso_week: str = "",
                 progress_cb: Optional[Callable[[dict], None]] = None,
                 state_machine: Optional[StateMachine] = None,
                 should_stop: Optional[Callable[[], bool]] = None) -> None:
        self.process_one = process_one
        self.drafts_path = Path(drafts_path)
        self.iso_week = iso_week
        self.progress_cb = progress_cb
        self.states = state_machine or StateMachine()
        self.should_stop = should_stop

    def run(self, findings: Iterable[Finding], *, resume: bool = True) -> List[DraftRecord]:
        from .artifacts import load_drafts, write_drafts

        done = resume_keys(self.drafts_path) if resume else set()
        output: List[DraftRecord] = load_drafts(self.drafts_path) if resume else []
        failures = 0
        drafted = 0
        for index, finding in enumerate(findings, start=1):
            key = idempotency_key(finding.dept_code, finding.finding_id, self.iso_week)
            if key in done:
                continue
            if self.should_stop and self.should_stop():
                break
            if not finding.is_complete:
                record = DraftRecord(
                    finding_id=finding.finding_id, dept_code=finding.dept_code,
                    defect_type=finding.defect_type, iso_week=self.iso_week,
                    status="failed", failure_stage="read",
                    failure_reason=";".join(finding.flags) or ErrorCode.FINDING_INCOMPLETE.value,
                    flags=["incomplete"],
                )
            else:
                try:
                    record = self.process_one(finding, key)
                    self.states.transition(finding.finding_id, "drafted", "batch drafted")
                    self.states.transition(finding.finding_id, "awaiting_confirm", "await manual confirm")
                    record.status = "awaiting_confirm"
                    drafted += 1
                except QCPError as exc:
                    record = DraftRecord(
                        finding_id=finding.finding_id, dept_code=finding.dept_code,
                        defect_type=finding.defect_type, iso_week=self.iso_week,
                        status="failed", failure_stage=self.states._stage(exc),
                        failure_reason=exc.message, flags=[exc.code.value],
                    )
                except Exception as exc:  # 单条失败隔离：其余照常
                    record = DraftRecord(
                        finding_id=finding.finding_id, dept_code=finding.dept_code,
                        defect_type=finding.defect_type, iso_week=self.iso_week,
                        status="failed", failure_stage="draft",
                        failure_reason=f"{type(exc).__name__}: {exc}", flags=["UNKNOWN"],
                    )
            if record.status == "failed":
                failures += 1
            existing_index = next((i for i, old in enumerate(output)
                                   if idempotency_key(old.dept_code, old.finding_id, old.iso_week) == key), None)
            if existing_index is None:
                output.append(record)
            else:
                output[existing_index] = record
            write_drafts(output, self.drafts_path)
            if self.progress_cb:
                self.progress_cb({"index": index, "finding_id": finding.finding_id,
                                  "drafted": drafted, "failed": failures, "status": record.status})
        return output
