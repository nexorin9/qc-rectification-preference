"""脱敏基准集合成器：300 条缺陷 + 80 成对 + 40 二元 + 12 条款种子。

数据来自规则文件的结构化抽取 + 参数化模板；固定 seed 两次运行字节一致。
零网络调用；合成集属测试数据层，不是最终对接面。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List

DEFECT_TYPES = ("首程缺项", "查房记录缺项", "病程记录缺项", "知情同意缺项",
                "医嘱核对缺项", "出院记录缺项", "会诊记录缺项", "质控签名缺项")
DEPTS = ("D01", "D02", "D03", "D04", "D05", "D06")
DESC_TEMPLATES = (
    "{dept} 患者本次住院的{defect}记录未写明必要要点，需按评分细则补齐。",
    "{dept} 抽查发现{defect}缺少上级医师复核痕迹，责任科室需补记并签名。",
    "{dept} 本周期质控发现{defect}描述与医嘱不一致，需重新核对文书内容。",
    "{dept} 归档前检查发现{defect}未按时限完成，需说明原因并限期整改。",
)
ACCEPTED = (
    "缺什么：{defect}记录未写明必要要点。怎么改：由责任医师按评分细则补齐并经上级医师复核。限期：本周内完成。",
    "缺什么：{defect}缺少复核痕迹。怎么改：责任科室补记复核意见并签名，质控科下周抽查。限期：3 个工作日内。",
)
REJECTED = (
    "建议加强管理，后续注意避免类似问题，力争持续提升文书质量。",
    "请相关科室引起重视，尽快完善，具体时间由科室自行掌握。",
)


def _rule_source() -> Path:
    here = Path(__file__).resolve()
    candidate = here.parents[4] / "domain" / "rules" / "医保违规负面清单.md"
    if candidate.exists():
        return candidate
    return here.parents[3] / "tests" / "fixtures" / "domain_rule_excerpt.md"


def clause_seeds() -> List[Dict[str, str]]:
    """从官方规则文件按小节标题抽取依据，不在产品代码里内置条款号。"""
    source = _rule_source()
    text = source.read_text(encoding="utf-8", errors="replace")
    basis_path = "domain/rules/医保违规负面清单.md"
    seeds: List[Dict[str, str]] = []
    for match in re.finditer(r"^###\s+(\d+\.\d+)\s+([^\n]+)", text, re.M):
        section, title = match.group(1), match.group(2).strip()
        seeds.append({
            "code": f"DOM-{section.replace('.', '-')}",
            "text": f"{title}：按官方口径核对记录完整性与文书依据。",
            "version": "1",
            "source": "院内导入（公开依据）",
            "applies_to": title,
            "basis": f"{basis_path} §{section} {title}",
        })
    for match in re.finditer(r"^(\d+)\.\s+\*\*([^*]+)\*\*", text, re.M):
        index, title = match.group(1), match.group(2).strip()
        seeds.append({
            "code": f"DOM-4-{index}",
            "text": f"{title}：按官方审核口径补齐可核对记录。",
            "version": "1",
            "source": "院内导入（公开依据）",
            "applies_to": title,
            "basis": f"{basis_path} §4 第{index}项 {title}",
        })
    return seeds[:12]


def generate_findings(count: int, seed: int) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    clauses = clause_seeds() or [{"code": "DOM-SEED"}]
    rows: List[Dict[str, Any]] = []
    for i in range(count):
        dtype = DEFECT_TYPES[i % len(DEFECT_TYPES)]
        dept = DEPTS[(i // len(DEFECT_TYPES)) % len(DEPTS)]
        template = DESC_TEMPLATES[i % len(DESC_TEMPLATES)]
        rows.append({
            "finding_id": f"F-{seed}-{i:04d}",
            "dept_code": dept,
            "defect_type": dtype,
            "defect_desc": template.format(dept=dept, defect=dtype),
            "rule_code": clauses[i % len(clauses)]["code"],
            "recurrence_count": rng.randint(1, 6),
            "impact_level": ("high", "medium", "low")[rng.randint(0, 2)],
            "verdict": "pending",
            "iso_week": "2026W45",
        })
    return rows


def generate_preferences(seed: int, pairs: int = 80, binary: int = 40) -> Dict[str, List[Dict[str, Any]]]:
    rng = random.Random(seed + 7)
    pair_rows: List[Dict[str, Any]] = []
    for i in range(pairs):
        dtype = DEFECT_TYPES[i % len(DEFECT_TYPES)]
        dept = DEPTS[i % len(DEPTS)]
        pair_rows.append({
            "finding_id": f"P-{seed}-{i:04d}",
            "prompt": f"{dept} {dtype} 整改意见写法",
            "chosen_text": ACCEPTED[i % len(ACCEPTED)].format(defect=dtype),
            "rejected_text": REJECTED[i % len(REJECTED)],
            "defect_type": dtype,
            "dept_code": dept,
            "label": "chosen|rejected",
            "label_source": "批量回流" if i % 4 else "托盘粘注",
            "director_verdict": "accepted",
            "expected_side": ("a", "b")[i % 2],
        })
    binary_rows: List[Dict[str, Any]] = []
    for i in range(binary):
        undesirable = i % 2 == 0
        dtype = DEFECT_TYPES[i % len(DEFECT_TYPES)]
        binary_rows.append({
            "finding_id": f"B-{seed}-{i:04d}",
            "prompt": f"{dtype} 批注",
            "completion": REJECTED[i % len(REJECTED)] if undesirable else ACCEPTED[i % len(ACCEPTED)].format(defect=dtype),
            "label": "undesirable" if undesirable else "desirable",
            "defect_type": dtype,
            "dept_code": DEPTS[i % len(DEPTS)],
            "label_source": "托盘粘注" if i % 3 else "批量回流",
        })
    return {"pairs": pair_rows, "binary": binary_rows}


def variant_files(base: Dict[str, Any], out: Path, seed: int) -> List[str]:
    """分支变体：冷启动 / 模型不可达 / 缺键 / GBK 混编 / 全半角 / 空值 / 超长 / 非法跃迁。"""
    variants = out / "variants"
    variants.mkdir(parents=True, exist_ok=True)
    findings = base["findings"]
    written: List[str] = []

    def dump(name: str, payload: Any, encoding: str = "utf-8") -> None:
        path = variants / name
        path.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2),
                        encoding=encoding, newline="\n")
        written.append(str(path.relative_to(out)))

    dump("cold_start.json", {"pairs": [], "binary": [], "reason": "暂无该科室偏好样例"})
    dump("model_unreachable.json", {"error_code": "MODEL_UNREACHABLE", "state_impact": "不推进状态"})
    at = lambda i: findings[i % len(findings)]
    missing = dict(at(0)); missing["finding_id"] = ""
    dump("missing_finding_id.json", [missing] + [at(1)])
    fullwidth = dict(at(1)); fullwidth["defect_desc"] = "２０２６ 年　首程记录缺项　需补齐"
    dump("fullwidth.json", [fullwidth])
    null_row = dict(at(2)); null_row["defect_type"] = ""
    dump("null_values.json", [null_row])
    long_row = dict(at(3)); long_row["defect_desc"] = "质控描述" * 600
    dump("long_field.json", [long_row])
    dump("illegal_transition.json", {"from": "pending_draft", "to": "written_back", "expected": "rejected"})
    gbk_path = variants / "mixed_encoding.csv"
    header = "finding_id,dept_code,defect_type,defect_desc\n"
    first = at(0)
    row = f"{first['finding_id']},{first['dept_code']},{first['defect_type']},中文描述测试\n"
    gbk_path.write_bytes((header + row).encode("gbk"))
    written.append("variants/mixed_encoding.csv")
    return written


def synthesize(out: str | Path, seed: int, count: int) -> Dict[str, Any]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    findings = generate_findings(count, seed)
    prefs = generate_preferences(seed)
    clauses = clause_seeds()
    atomic = lambda name, payload: (out / name).write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    atomic("findings.json", findings)
    (out / "findings.jsonl").write_text(
        "".join(json.dumps(f, ensure_ascii=False, sort_keys=True) + "\n" for f in findings),
        encoding="utf-8", newline="\n",
    )
    atomic("preferences.json", prefs)
    atomic("clauses.json", clauses)
    variants = variant_files({"findings": findings}, out, seed)
    stats = {
        "findings": len(findings),
        "defect_types": len({f["defect_type"] for f in findings}),
        "depts": len({f["dept_code"] for f in findings}),
        "pairs": len(prefs["pairs"]),
        "binary": len(prefs["binary"]),
        "clauses": len(clauses),
        "files": ["findings.json", "preferences.json", "clauses.json"] + variants,
    }
    atomic("stats.json", stats)
    return stats


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="合成脱敏质控基准集（零网络、固定 seed）")
    parser.add_argument("--out", default="data/synth")
    parser.add_argument("--seed", type=int, default=20260101)
    parser.add_argument("--count", type=int, default=300)
    args = parser.parse_args(argv)
    stats = synthesize(args.out, args.seed, args.count)
    print(f"缺陷条目 {stats['findings']} / 缺陷类型 {stats['defect_types']} / 科室 {stats['depts']} / "
          f"成对样例 {stats['pairs']} / 二元样例 {stats['binary']} / 条款种子 {stats['clauses']}")
    print("产物目录：" + str(Path(args.out).resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
