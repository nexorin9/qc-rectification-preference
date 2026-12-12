"""唯一模型出口：OpenAI-compatible 客户端，起草与打分是两次独立请求。"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

from .audit import record_model_call
from .config import Config
from .errors import ErrorCode, QCPError

DRAFT_SYSTEM = (
    "你是院内质控文书起草助手。只输出文书层整改意见（缺什么/怎么改/限期），"
    "禁止输出诊断结论、治疗建议、签名或合格判定。只输出 JSON。"
)
SCORE_SYSTEM = (
    "你是质控文书偏好打分器。只比较两条写法哪条更符合主任已有偏好，"
    "不生成新正文、不做诊断或合格判定。只输出 JSON。"
)


class DraftResponse(BaseModel):
    text: str = Field(min_length=1)
    finish_reason: str = "stop"


class ScoreResponse(BaseModel):
    winner_side: str
    confidence_hint: float = 0.5
    reason: str = ""

    def model_post_init(self, __context: Any) -> None:  # pydantic v2 hook
        if self.winner_side not in ("a", "b"):
            raise ValueError("winner_side 必须为 a 或 b")


class GenerationRequest(BaseModel):
    model: str
    messages: list[dict]
    temperature: float = 0
    response_format: dict = Field(default_factory=lambda: {"type": "json_object"})


class ProviderGateway:
    """业务层唯一允许调用的模型网关；缺 key 直接拒发。"""

    def __init__(self, config: Config, *, transport: Optional[httpx.BaseTransport] = None,
                 request_id_prefix: str = "model") -> None:
        self.config = config
        self.transport = transport
        self.request_id_prefix = request_id_prefix
        self.calls: list[dict] = []
        self._client = httpx.Client(
            transport=transport, timeout=config.llm_timeout,
            headers={"Authorization": f"Bearer {config.llm_api_key}"} if config.llm_api_key else {},
        )

    @property
    def endpoint(self) -> str:
        return self.config.llm_base_url.rstrip("/") + "/v1/chat/completions"

    def _post(self, payload: dict, template_version: str, action: str) -> tuple[dict, str, int, int]:
        if not self.config.llm_api_key:
            req_id = f"{self.request_id_prefix}:missing-key:{uuid.uuid4().hex[:8]}"
            record_model_call(request_id=req_id, endpoint=self.endpoint, model=self.config.llm_model,
                              prompt_template_version=template_version, schema_ok=False)
            raise QCPError(ErrorCode.MODEL_UNREACHABLE, "模型凭据未配置（QC_LLM_API_KEY），已拒发")
        if not self.config.llm_base_url or not self.config.llm_model:
            raise QCPError(ErrorCode.MODEL_UNREACHABLE, "模型端点或模型标识未配置，已拒发")

        started = time.monotonic()
        retries = 0
        last_error: Optional[QCPError] = None
        while retries <= max(0, min(self.config.llm_max_retries, 2)):
            request_id = f"{self.request_id_prefix}:{uuid.uuid4().hex[:12]}"
            try:
                response = self._client.post(self.endpoint, json=payload)
                if response.status_code >= 400:
                    if response.status_code >= 500:
                        last_error = QCPError(ErrorCode.MODEL_UNREACHABLE,
                                              f"模型服务返回 {response.status_code}", status=response.status_code,
                                              retryable=True)
                    else:
                        last_error = QCPError(ErrorCode.MODEL_SCHEMA_INVALID,
                                              f"模型请求被拒绝（HTTP {response.status_code}）",
                                              status=response.status_code, retryable=False)
                        break
                else:
                    req_id = response.headers.get("x-request-id") or request_id
                    body = response.json()  # 非 JSON → ValueError，走解析失败
                    content = body["choices"][0]["message"]["content"]
                    parsed = json.loads(content) if isinstance(content, str) else content
                    return parsed, req_id, retries, int(body.get("usage", {}).get("total_tokens", 0) or 0)
            except httpx.TimeoutException as exc:
                last_error = QCPError(ErrorCode.MODEL_TIMEOUT, f"模型调用超时：{type(exc).__name__}", retryable=True)
            except (httpx.TransportError, httpx.NetworkError) as exc:
                last_error = QCPError(ErrorCode.MODEL_UNREACHABLE, f"模型连接失败：{type(exc).__name__}", retryable=True)
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                last_error = QCPError(ErrorCode.MODEL_PARSE_FAILED, f"模型响应不可解析：{type(exc).__name__}")
                break
            if not last_error or not last_error.retryable:
                break
            retries += 1
            if retries <= self.config.llm_max_retries:
                time.sleep(0.01 * (2 ** (retries - 1)))

        latency = int((time.monotonic() - started) * 1000)
        record_model_call(request_id=request_id, endpoint=self.endpoint, model=self.config.llm_model,
                          prompt_template_version=template_version, latency_ms=latency,
                          retry_count=retries, finish_reason="error", schema_ok=False)
        raise last_error or QCPError(ErrorCode.MODEL_UNREACHABLE, "模型调用失败")

    def _chat(self, system: str, user: str, template_version: str, action: str) -> tuple[dict, str, int]:
        payload = GenerationRequest(
            model=self.config.llm_model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        ).model_dump()
        parsed, request_id, retries, _ = self._post(payload, template_version, action)
        self.calls.append({"action": action, "request_id": request_id, "template_version": template_version})
        return parsed, request_id, retries

    def generate(self, prompt: str, template_version: str = "three-part-v1") -> tuple[DraftResponse, str]:
        parsed, request_id, retries = self._chat(DRAFT_SYSTEM, prompt, template_version, "generate")
        try:
            result = DraftResponse.model_validate(parsed)
            schema_ok = True
            finish_reason = result.finish_reason
        except ValidationError as exc:
            record_model_call(request_id=request_id, endpoint=self.endpoint, model=self.config.llm_model,
                              prompt_template_version=template_version, retry_count=retries,
                              finish_reason="schema_invalid", schema_ok=False)
            raise QCPError(ErrorCode.MODEL_SCHEMA_INVALID, f"起草响应结构不符：{exc.errors()[0]['loc']}") from exc
        record_model_call(request_id=request_id, endpoint=self.endpoint, model=self.config.llm_model,
                          prompt_template_version=template_version, retry_count=retries,
                          finish_reason=finish_reason, schema_ok=True)
        return result, request_id

    def score(self, prompt: str, template_version: str = "pairwise-score-v1") -> tuple[ScoreResponse, str]:
        parsed, request_id, retries = self._chat(SCORE_SYSTEM, prompt, template_version, "score")
        try:
            result = ScoreResponse.model_validate(parsed)
            schema_ok = True
        except ValidationError as exc:
            record_model_call(request_id=request_id, endpoint=self.endpoint, model=self.config.llm_model,
                              prompt_template_version=template_version, retry_count=retries,
                              finish_reason="schema_invalid", schema_ok=False)
            raise QCPError(ErrorCode.MODEL_SCHEMA_INVALID, f"打分响应结构不符：{exc.errors()[0]['loc']}") from exc
        record_model_call(request_id=request_id, endpoint=self.endpoint, model=self.config.llm_model,
                          prompt_template_version=template_version, retry_count=retries,
                          finish_reason="stop", schema_ok=True)
        return result, request_id
