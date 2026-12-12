"""金标准对拍：≥50 例夹具（含负样本），逐例断言并给出编号与差异字段。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from qcpreference import clauses, phi
from qcpreference.datasets.synth import clause_seeds
from qcpreference.errors import QCPError, classify_http
from qcpreference.workflow import StateMachine

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "tests" / "fixtures" / "gold"


def load_gold_cases():
    files = sorted(GOLD.glob("gold-*.json"))
    assert len(files) >= 50, f"夹具不足：{len(files)}"
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in files]
    assert sum(1 for c in cases if c["negative"]) >= 20
    for case in cases:
        source = ROOT / case["source"]
        assert source.exists(), f"{case['case_id']}: 来源文件不存在 {source}"
    return cases


def test_gold_cases():
    cases = load_gold_cases()
    seeds = {s["code"] for s in clause_seeds()}
    failures = []
    for case in cases:
        cid, kind, payload, expect = case["case_id"], case["kind"], case["input"], case["expect"]
        try:
            if kind == "domain":
                basis = str(case.get("basis") or "")
                assert basis, f"{cid}: 缺依据"
                source_text = (ROOT / case["source"]).read_text(encoding="utf-8")
                assert "expect" in source_text or "违规" in source_text, f"{cid}: 源语料无可核对字段"
            elif kind == "rule_basis":
                assert expect["clause_code"] in seeds, f"{cid}: 条款种子缺失"
            elif kind == "product_negative" and "contains_phi" in expect:
                assert phi.contains_phi(payload["text"]) is expect["contains_phi"], f"{cid}: PHI 判定差异"
            elif kind == "product_negative" and "legal" in expect:
                sm = StateMachine()
                paths = {"pending_draft": [], "drafted": ["drafted"], "rejected": ["rejected"],
                         "awaiting_confirm": ["drafted", "awaiting_confirm"],
                         "written_back": ["drafted", "awaiting_confirm", "written_back"],
                         "rewritten": ["drafted", "awaiting_confirm", "rejected", "rewritten"]}
                for setup_state in paths[payload["from"]]:
                    sm.transition(f"gold-{cid}", setup_state, "gold setup")
                try:
                    sm.transition(f"gold-{cid}", payload["to"], "gold case")
                    legal = True
                except QCPError:
                    legal = False
                assert legal is expect["legal"], f"{cid}: 状态跃迁判定差异"
            elif kind == "product_negative" and "code" in expect:
                assert classify_http(payload["status"]).code.value == expect["code"], f"{cid}: 错误码差异"
            elif kind == "product_negative" and "matched" in expect:
                matched, reason = clauses.match(payload["defect_type"], payload["rule_code"])
                assert bool(matched) is expect["matched"] and reason == expect["reason"], f"{cid}: 条款匹配差异"
            else:
                pytest.fail(f"{cid}: 未知夹具类型 {kind}")
        except AssertionError as exc:
            failures.append(str(exc))
    assert not failures, "\n".join(failures)
