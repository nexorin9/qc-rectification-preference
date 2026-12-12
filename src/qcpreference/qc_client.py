"""质控系统接入层：入站读 / 出站写 / 幂等键 / 错误分类 / 退避重试。"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Dict, List, Optional

import httpx

from .config import Config
from .errors import ErrorCode, QCPError, classify_connection, classify_http
from .models import Finding


def idempotency_key(dept_code: str, finding_id: str, iso_week: str) -> str:
    """sha256(dept_code|finding_id|iso_week)，与 workflow 口径一致。"""
    raw = f"{dept_code or ''}|{finding_id or ''}|{iso_week or ''}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


WRITEBODY_FIELDS = (
    "finding_id", "dept_code", "defect_type", "draft_text", "cited_rule_code",
    "source_ref", "candidate_pick", "model_confidence_hint", "status",
)


class QCClient:
    def __init__(self, config: Config, *, transport: Optional[httpx.BaseTransport] = None,
                 request_id_prefix: str = "qc") -> None:
        self.config = config
        self.transport = transport
        self.request_id_prefix = request_id_prefix
        self.retry_counts: list[int] = []
        self.post_count = 0
        self._client = httpx.Client(
            base_url=config.qc_base_url or None, transport=transport, timeout=httpx.Timeout(10.0, connect=5.0),
            headers={"Authorization": f"Bearer {config.qc_api_token}"} if config.qc_api_token else {},
        )

    def _require_qc(self) -> None:
        if not self.config.qc_base_url:
            raise QCPError(ErrorCode.QC_SERVICE_UNAVAILABLE,
                           "质控系统：未连接（QC_BASE_URL 未配置）；请设置院内地址后重试")
        if not self.config.qc_api_token:
            raise QCPError(ErrorCode.QC_AUTH_FAILED,
                           "质控系统令牌未配置（QC_API_TOKEN）；请从院内统一配置下发")

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        self._require_qc()
        retries = 0
        while True:
            try:
                response = self._client.request(method, path, **kwargs)
            except (httpx.TimeoutException, httpx.TransportError, httpx.NetworkError) as exc:
                error = classify_connection(exc)
                if error.code == ErrorCode.MODEL_TIMEOUT:
                    error = QCPError(ErrorCode.QC_SERVICE_UNAVAILABLE, error.message, retryable=True)
                if not error.retryable or retries >= 2:
                    self.retry_counts.append(retries)
                    raise error from exc
                retries += 1
                time.sleep(0.01 * (2 ** (retries - 1)))
                continue
            if response.status_code >= 400:
                error = classify_http(response.status_code, response.text[:200])
                if error.retryable and retries < 2:
                    retries += 1
                    time.sleep(0.01 * (2 ** (retries - 1)))
                    continue
                self.retry_counts.append(retries)
                raise error
            self.retry_counts.append(retries)
            return response

    @staticmethod
    def _items(body: Any) -> List[dict]:
        if isinstance(body, list):
            return [x for x in body if isinstance(x, dict)]
        if isinstance(body, dict):
            for key in ("items", "findings", "data"):
                if isinstance(body.get(key), list):
                    return [x for x in body[key] if isinstance(x, dict)]
        raise QCPError(ErrorCode.QC_SCHEMA_MISMATCH, "质控系统响应缺少 items/findings/data 列表",
                       detail={"received_keys": sorted(body.keys()) if isinstance(body, dict) else []})

    def fetch_findings(self, dept_code: str, iso_week: str) -> List[Finding]:
        response = self._request("GET", "/api/v1/findings",
                                 params={"dept_code": dept_code, "iso_week": iso_week})
        try:
            body = response.json()
        except ValueError as exc:
            raise QCPError(ErrorCode.QC_SCHEMA_MISMATCH, "质控系统返回非 JSON") from exc
        return [Finding.from_dict(x) for x in self._items(body)]

    def fetch_rejected_findings(self, dept_code: str, since: str) -> List[dict]:
        response = self._request("GET", "/api/v1/findings",
                                 params={"dept_code": dept_code, "verdict": "rejected", "since": since})
        try:
            body = response.json()
        except ValueError as exc:
            raise QCPError(ErrorCode.QC_SCHEMA_MISMATCH, "质控系统返回非 JSON") from exc
        return self._items(body)

    def write_rectification(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.post_count += 1
        missing = [k for k in WRITEBODY_FIELDS if k not in payload]
        if missing:
            raise QCPError(ErrorCode.QC_SCHEMA_MISMATCH, "出站 body 缺字段：" + ",".join(missing))
        if payload.get("status") not in ("draft", "confirmed"):
            raise QCPError(ErrorCode.QC_SCHEMA_MISMATCH, "status 仅允许 draft / confirmed")
        key = idempotency_key(str(payload.get("dept_code", "")), str(payload.get("finding_id", "")),
                              str(payload.get("iso_week", "")))
        response = self._request("POST", "/api/v1/rectification-drafts", json=payload,
                                 headers={"Idempotency-Key": key})
        try:
            body = response.json()
        except ValueError as exc:
            raise QCPError(ErrorCode.QC_SCHEMA_MISMATCH, "回写回执非 JSON") from exc
        if not isinstance(body, dict):
            raise QCPError(ErrorCode.QC_SCHEMA_MISMATCH, "回写回执结构不符")
        return {"key": key, "receipt_id": str(body.get("id") or body.get("receipt_id") or key[:12]),
                "status": str(body.get("status") or payload["status"]), "raw": body}

    def response_summary(self, receipt: Dict[str, Any]) -> Dict[str, Any]:
        """只留必要字段，不落完整响应体。"""
        return {"key": receipt.get("key"), "receipt_id": receipt.get("receipt_id"),
                "status": receipt.get("status")}
