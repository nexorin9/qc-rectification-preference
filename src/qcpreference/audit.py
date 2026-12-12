"""审计层：模型调用与出站写只增留痕，可按 request_id / 批次反查。"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from . import storage


def record_model_call(
    *,
    request_id: str,
    endpoint: str,
    model: str,
    prompt_template_version: str,
    latency_ms: int = 0,
    retry_count: int = 0,
    finish_reason: str = "",
    schema_ok: bool = False,
) -> str:
    storage.insert_many(
        "INSERT INTO model_calls(request_id, endpoint, model, prompt_template_version, "
        "latency_ms, retry_count, finish_reason, schema_ok) VALUES(?,?,?,?,?,?,?,?)",
        [(request_id, endpoint, model, prompt_template_version, int(latency_ms),
          int(retry_count), finish_reason or "", 1 if schema_ok else 0)],
    )
    return request_id


def by_request_id(request_id: str) -> Optional[dict]:
    return storage.row("SELECT * FROM model_calls WHERE request_id=?", (request_id,))


def by_batch(batch_id: str, limit: int = 1000) -> List[dict]:
    """批次的 request_id 统一以 batch_id: 前缀生成。"""
    return storage.rows(
        "SELECT * FROM model_calls WHERE request_id LIKE ? ORDER BY id LIMIT ?",
        (batch_id + ":%", int(limit)),
    )


def record_writeback(
    *,
    finding_id: str,
    idempotency_key: str,
    status: str,
    request_id: str,
    response_summary: Dict[str, Any],
) -> int:
    summary = json.dumps(response_summary or {}, ensure_ascii=False, sort_keys=True)
    with storage.transaction() as conn:
        cur = conn.execute(
            "INSERT INTO writeback_audit(finding_id, idempotency_key, status, request_id, response_summary) "
            "VALUES(?,?,?,?,?)",
            (finding_id, idempotency_key, status, request_id, summary),
        )
        return int(cur.lastrowid)


def writeback_rows() -> List[dict]:
    return storage.rows("SELECT * FROM writeback_audit ORDER BY id")


def totals() -> Dict[str, int]:
    return {
        "model_calls": storage.count("model_calls"),
        "writebacks": storage.count("writeback_audit"),
    }
