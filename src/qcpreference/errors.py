"""错误码表与失败路径矩阵。

降级铁律：任何降级路径都不得推进业务状态、不得触发出站写。
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional


class ErrorCode(str, Enum):
    MODEL_UNREACHABLE = "MODEL_UNREACHABLE"
    MODEL_TIMEOUT = "MODEL_TIMEOUT"
    MODEL_PARSE_FAILED = "MODEL_PARSE_FAILED"
    MODEL_SCHEMA_INVALID = "MODEL_SCHEMA_INVALID"
    QC_AUTH_FAILED = "QC_AUTH_FAILED"
    QC_SCHEMA_MISMATCH = "QC_SCHEMA_MISMATCH"
    QC_SERVICE_UNAVAILABLE = "QC_SERVICE_UNAVAILABLE"
    FINDING_INCOMPLETE = "FINDING_INCOMPLETE"
    CLAUSE_MISSING = "CLAUSE_MISSING"
    PHI_DETECTED = "PHI_DETECTED"
    UNKNOWN = "UNKNOWN"


ERROR_MATRIX: Dict[str, Dict[str, Any]] = {
    ErrorCode.MODEL_UNREACHABLE.value: {
        "description": "模型端点不可达或未配置凭据",
        "action": "整批降级为缺项清单 + 待人工起草；核对 QC_LLM_* 配置",
        "retry": False,
        "state_impact": "不推进状态、不写回、失败条不计入已起草数",
    },
    ErrorCode.MODEL_TIMEOUT.value: {
        "description": "模型请求超时",
        "action": "退避重试 ≤2 次；仍失败则单条标红，其余照常",
        "retry": True,
        "state_impact": "不推进状态、不写回",
    },
    ErrorCode.MODEL_PARSE_FAILED.value: {
        "description": "模型返回非 JSON，无法解析",
        "action": "按不可解析处理，保留两候选交人工二选一",
        "retry": False,
        "state_impact": "不计为已择优、不写回",
    },
    ErrorCode.MODEL_SCHEMA_INVALID.value: {
        "description": "模型响应结构不符",
        "action": "标红并保留原始响应摘要，不把解析失败当空串",
        "retry": False,
        "state_impact": "不计为已择优、不写回",
    },
    ErrorCode.QC_AUTH_FAILED.value: {
        "description": "质控系统 401/403",
        "action": "不重试；核对 QC_API_TOKEN 下发",
        "retry": False,
        "state_impact": "不写回",
    },
    ErrorCode.QC_SCHEMA_MISMATCH.value: {
        "description": "质控系统 2xx 但字段不符或 4xx 参数错",
        "action": "不重试；保留字段差异供排查",
        "retry": False,
        "state_impact": "不写回",
    },
    ErrorCode.QC_SERVICE_UNAVAILABLE.value: {
        "description": "质控系统 5xx 或连接失败",
        "action": "指数退避重试 ≤2 次后置可重试态",
        "retry": True,
        "state_impact": "不写回、保留请求上下文",
    },
    ErrorCode.FINDING_INCOMPLETE.value: {
        "description": "缺陷条目缺关键标识",
        "action": "标 incomplete 并隔离出批处理，不猜补、不模糊归并",
        "retry": False,
        "state_impact": "不进入起草队列",
    },
    ErrorCode.CLAUSE_MISSING.value: {
        "description": "未命中带依据的条款",
        "action": "草稿不出现条款号，cited_rule_code 留空",
        "retry": False,
        "state_impact": "不影响起草，但禁止引用",
    },
    ErrorCode.PHI_DETECTED.value: {
        "description": "检测到患者可识别明细",
        "action": "拒绝入池/导出并给出命中位置，不落本地库",
        "retry": False,
        "state_impact": "不写回、不导出",
    },
    ErrorCode.UNKNOWN.value: {
        "description": "未归类错误",
        "action": "保留原始摘要并标红，交人工排查",
        "retry": False,
        "state_impact": "不推进状态",
    },
}


class QCPError(Exception):
    def __init__(
        self,
        code: ErrorCode | str,
        message: str,
        *,
        status: Optional[int] = None,
        retryable: Optional[bool] = None,
        detail: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.code = ErrorCode(code)
        self.message = message
        self.status = status
        self.retryable = retryable if retryable is not None else bool(ERROR_MATRIX[self.code.value]["retry"])
        self.detail = detail or {}
        super().__init__(f"[{self.code.value}] {message}")

    def as_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code.value,
            "message": self.message,
            "status": self.status,
            "retryable": self.retryable,
            "detail": self.detail,
        }


def classify_http(status: int, body: Any = None) -> QCPError:
    """HTTP 状态 → 错误码（e2e 口径护栏锁定的映射）。"""
    if status in (401, 403):
        return QCPError(ErrorCode.QC_AUTH_FAILED, f"认证失败（HTTP {status}）", status=status)
    if status in (400, 404, 409, 422):
        return QCPError(ErrorCode.QC_SCHEMA_MISMATCH, f"请求或字段不符（HTTP {status}）", status=status)
    if 500 <= status <= 599:
        return QCPError(ErrorCode.QC_SERVICE_UNAVAILABLE, f"服务不可用（HTTP {status}）", status=status)
    return QCPError(ErrorCode.UNKNOWN, f"未归类 HTTP 状态 {status}", status=status)


def classify_connection(exc: Exception) -> QCPError:
    name = type(exc).__name__
    if "Timeout" in name:
        return QCPError(ErrorCode.MODEL_TIMEOUT, f"请求超时：{name}")
    return QCPError(ErrorCode.QC_SERVICE_UNAVAILABLE, f"连接失败：{name}")


def matrix_rows() -> list[list[str]]:
    return [[code, v["description"], v["action"], v["state_impact"]] for code, v in ERROR_MATRIX.items()]
