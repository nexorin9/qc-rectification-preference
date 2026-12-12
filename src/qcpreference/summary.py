"""运行摘要与结构化日志：界面页头与 CLI 输出共用同一口径。"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable


@dataclass
class RunSummary:
    total: int = 0
    drafted: int = 0
    picked: int = 0
    failed: int = 0
    failures: Dict[str, int] = field(default_factory=dict)
    pick_hit_rate: float = 0.0
    similarity_high: int = 0
    writebacks: int = 0
    model_calls: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    def text(self) -> str:
        return (
            f"总条数 {self.total} / 起草成功 {self.drafted} / 择优成功 {self.picked} / 失败 {self.failed} / "
            f"择优命中率 {self.pick_hit_rate:.1%} / 雷同命中 {self.similarity_high} / "
            f"出站写 {self.writebacks} / 模型调用 {self.model_calls}"
        )


def build_summary(records: Iterable[Dict[str, Any]], score: Dict[str, Any] | None = None,
                  audit_totals: Dict[str, int] | None = None, writebacks: int = 0) -> RunSummary:
    items = list(records)
    score = score or {}
    audit_totals = audit_totals or {}
    failures = Counter(str(r.get("failure_reason") or r.get("flags") or "UNKNOWN") for r in items
                       if r.get("status") == "failed")
    return RunSummary(
        total=len(items),
        drafted=sum(1 for r in items if r.get("status") in ("drafted", "awaiting_confirm", "written_back")),
        picked=sum(1 for r in items if r.get("candidate_pick")),
        failed=sum(1 for r in items if r.get("status") == "failed"),
        failures=dict(failures),
        pick_hit_rate=float(score.get("metrics", {}).get("pick_hit_rate", 0.0)),
        similarity_high=sum(1 for r in items if r.get("similarity_grade") == "high"),
        writebacks=int(writebacks),
        model_calls=int(audit_totals.get("model_calls", 0)),
    )


def log_event(event: str, finding_id: str = "", elapsed_ms: int = 0, result: str = "",
              *, level: str = "INFO") -> str:
    """结构化单行日志；不接收凭据与患者明细字段。"""
    payload = {"ts": datetime.now().isoformat(timespec="seconds"), "level": level,
               "event": event, "finding_id": finding_id, "elapsed_ms": elapsed_ms, "result": result}
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)
