"""业务数据形态：缺陷条目与逐条草稿记录。

所有字段名词与 spec.md「最小数据格式与字段要求」逐字对齐；标识字段不做模糊归并。
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Finding:
    finding_id: str = ""
    dept_code: str = ""
    defect_type: str = ""
    defect_desc: str = ""
    rule_code: str = ""
    recurrence_count: int = 0
    impact_level: str = "low"
    verdict: str = ""
    iso_week: str = ""
    flags: List[str] = field(default_factory=list)
    source: str = ""

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "Finding":
        data = dict(raw or {})
        flags = list(data.get("flags") or [])
        required = ("finding_id", "dept_code", "defect_type", "defect_desc")
        missing = [k for k in required if not str(data.get(k) or "").strip()]
        if missing:
            flags.append("incomplete:" + ",".join(missing))
        try:
            recurrence = int(data.get("recurrence_count") or 0)
        except (TypeError, ValueError):
            recurrence = 0
            flags.append("invalid:recurrence_count")
        return cls(
            finding_id=str(data.get("finding_id") or "").strip(),
            dept_code=str(data.get("dept_code") or "").strip(),
            defect_type=str(data.get("defect_type") or "").strip(),
            defect_desc=str(data.get("defect_desc") or "").strip(),
            rule_code=str(data.get("rule_code") or "").strip(),
            recurrence_count=recurrence,
            impact_level=str(data.get("impact_level") or "low").strip() or "low",
            verdict=str(data.get("verdict") or "").strip(),
            iso_week=str(data.get("iso_week") or "").strip(),
            flags=flags,
            source=str(data.get("source") or "").strip(),
        )

    @property
    def is_complete(self) -> bool:
        return not any(f.startswith("incomplete:") for f in self.flags)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DraftRecord:
    finding_id: str
    dept_code: str = ""
    defect_type: str = ""
    draft_text: str = ""
    cited_rule_code: str = ""
    source_ref: List[str] = field(default_factory=list)
    candidate_pick: Optional[str] = None
    candidate_a: str = ""
    candidate_b: str = ""
    loser_text: str = ""
    model_confidence_hint: float = 0.0
    status: str = "pending_draft"
    priority_score: int = 0
    priority_rank: int = 0
    similarity_grade: str = "none"
    similarity_detail: Dict[str, Any] = field(default_factory=dict)
    template_baseline: bool = False
    baseline_reason: str = ""
    failure_stage: str = ""
    failure_reason: str = ""
    flags: List[str] = field(default_factory=list)
    iso_week: str = ""
    reference_text: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "DraftRecord":
        data = dict(raw or {})
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in allowed})


def content_key(text: str) -> str:
    """判定内容的稳定摘要，用于偏好入池幂等。"""
    return hashlib.sha256((text or "").strip().encode("utf-8")).hexdigest()
