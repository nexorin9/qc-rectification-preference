"""质控系统读/写协议替身（httpx.MockTransport），仅测试层。"""
from __future__ import annotations

import json
from typing import Any, Dict, List

import httpx


def make_qc_transport(findings: List[Dict[str, Any]], counters: Dict[str, int], *,
                      status: int | None = None, missing_field: bool = False) -> httpx.MockTransport:
    receipts: Dict[str, dict] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if status:
            return httpx.Response(status, json={"error": "stub"})
        assert request.headers.get("Authorization", "").startswith("Bearer ")
        if request.url.path == "/api/v1/findings":
            counters["get"] = counters.get("get", 0) + 1
            rows = [dict(x) for x in findings]
            if missing_field and rows:
                rows[0].pop("finding_id", None)
            return httpx.Response(200, json={"items": rows})
        if request.url.path == "/api/v1/rectification-drafts":
            counters["post"] = counters.get("post", 0) + 1
            key = request.headers.get("Idempotency-Key", "")
            body = json.loads(request.content)
            if key in receipts:
                return httpx.Response(200, json=receipts[key])
            receipt = {"id": f"R-{len(receipts)+1:03d}", "status": body.get("status", "draft")}
            receipts[key] = receipt
            return httpx.Response(200, json=receipt)
        return httpx.Response(404, json={"error": "not found"})
    return httpx.MockTransport(handler)
