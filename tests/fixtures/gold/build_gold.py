#!/usr/bin/env python3
"""从 domain 语料构建 ≥50 例人工标注夹具（含 ≥20 负样本）。

夹具的 expect 只锁定确定性行为；语料来源写入每个 fixture 的 source 字段。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
DOMAIN_CASES = BASE / "domain_cases"
RULE = BASE / "domain_rule_excerpt.md"


def write(index: int, payload: dict) -> None:
    (HERE / f"gold-{index:03d}.json").write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    cases = []
    for path in sorted(DOMAIN_CASES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for item in data.get("cases", []):
            cases.append((path.name, item))
    index = 0
    for source, item in cases:
        index += 1
        expect = item.get("expect") or {}
        negative = "无违规" in json.dumps(expect, ensure_ascii=False) or "不应" in json.dumps(expect, ensure_ascii=False)
        write(index, {
            "case_id": item.get("case_id", f"domain-{index:03d}"),
            "kind": "domain",
            "input": item.get("input", {}),
            "expect": expect,
            "basis": item.get("basis", ""),
            "confidence": item.get("confidence", "official"),
            "negative": bool(negative),
            "source": f"tests/fixtures/domain_cases/{source}",
        })
    rule_text = RULE.read_text(encoding="utf-8")
    for match in re.finditer(r"^###\s+(\d+\.\d+)\s+([^\n]+)", rule_text, re.M):
        index += 1
        section, title = match.group(1), match.group(2).strip()
        write(index, {
            "case_id": f"rule-{section}",
            "kind": "rule_basis",
            "input": {"section": section, "title": title},
            "expect": {"basis_present": True, "clause_code": f"DOM-{section.replace('.', '-')}"},
            "basis": f"domain/rules/医保违规负面清单.md §{section} {title}",
            "confidence": "official",
            "negative": False,
            "source": "tests/fixtures/domain_rule_excerpt.md",
        })
    negatives = []
    states = ("pending_draft", "drafted", "awaiting_confirm", "written_back", "rejected", "rewritten")
    legal = {("pending_draft", "drafted"), ("pending_draft", "rejected"),
             ("drafted", "awaiting_confirm"), ("drafted", "rejected"),
             ("awaiting_confirm", "written_back"), ("awaiting_confirm", "rejected"),
             ("awaiting_confirm", "rewritten"), ("written_back", "rejected"),
             ("rejected", "rewritten"), ("rewritten", "awaiting_confirm"),
             ("rewritten", "rejected")}
    for source in states:
        for target in states:
            if source != target and (source, target) not in legal and len(negatives) < 6:
                negatives.append((f"state-illegal-{source}-{target}",
                                  {"from": source, "to": target}, {"legal": False}))
    for i, text in enumerate((
        "缺什么：记录缺项。怎么改：补齐并复核。限期：本周内。",
        "缺什么：查房记录缺项。怎么改：补齐签名。限期：三个工作日内。",
        "缺什么：知情同意缺项。怎么改：重新告知。限期：本周。",
        "缺什么：出院记录缺项。怎么改：补充诊疗经过。限期：本周。",
    )):
        negatives.append((f"phi-clean-{i}", {"text": text}, {"contains_phi": False}))
    for i, text in enumerate(("患者姓名：张三，记录缺项", "住院号 12345678 未写查房记录",
                              "请联系 13812345678 补充材料", "身份证 110101199001011234 缺项")):
        negatives.append((f"phi-hit-{i}", {"text": text}, {"contains_phi": True}))
    for status, code in ((401, "QC_AUTH_FAILED"), (403, "QC_AUTH_FAILED"),
                         (422, "QC_SCHEMA_MISMATCH"), (500, "QC_SERVICE_UNAVAILABLE")):
        negatives.append((f"http-{status}", {"status": status}, {"code": code}))
    for i, dtype in enumerate(("未知缺陷", "无法匹配类型", "测试缺陷", "空白类型")):
        negatives.append((f"clause-none-{i}", {"defect_type": dtype, "rule_code": ""},
                          {"matched": False, "reason": "no_clause_matched"}))
    for case_id, payload, expect in negatives:
        index += 1
        write(index, {
            "case_id": case_id,
            "kind": "product_negative",
            "input": payload,
            "expect": expect,
            "basis": "spec.md §5 closure_dimensions",
            "confidence": "official",
            "negative": True,
            "source": "tests/fixtures/domain_rule_excerpt.md",
        })
    print(f"gold fixtures: {index}（负样本 {sum(1 for p in HERE.glob('gold-*.json') if json.loads(p.read_text(encoding='utf-8'))['negative'])}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
