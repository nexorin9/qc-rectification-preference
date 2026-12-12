"""OpenAI-compatible 协议替身（httpx.MockTransport），仅测试层。"""
from __future__ import annotations

import json
from typing import Any, Dict

import httpx


def make_openai_transport(counters: Dict[str, int], *, fail_score: bool = False,
                          bad_json: bool = False, status: int | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        system = payload["messages"][0]["content"]
        if status:
            return httpx.Response(status, json={"error": "stub"}, headers={"x-request-id": "stub-error"})
        if "偏好打分器" in system:
            counters["score"] = counters.get("score", 0) + 1
            if fail_score:
                return httpx.Response(200, json={"choices": [{"message": {
                    "content": json.dumps({"winner_side": "c"})}}]})
            content = json.dumps({"winner_side": "a", "confidence_hint": 0.82, "reason": "更具体"})
        else:
            counters["generate"] = counters.get("generate", 0) + 1
            if bad_json:
                content = "not-json"
            else:
                user = str(payload.get("messages", [{}])[-1].get("content", ""))
                marker = "B" if "候选次序标记：B" in user else "A"
                content = json.dumps({"text": f"缺什么：记录缺项（候选{marker}）。怎么改：责任科室补齐并复核。限期：本周内完成。"})
        body = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                "usage": {"total_tokens": 12}}
        return httpx.Response(200, json=body, headers={"x-request-id": f"stub-{sum(counters.values())}"})
    return httpx.MockTransport(handler)
