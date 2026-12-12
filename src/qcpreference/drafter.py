"""起草层：三段式骨架 → 两候选 → 独立打分择优 → 胜出方单流 → 后处理守门。"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import clauses as clause_store
from .errors import ErrorCode, QCPError
from .models import DraftRecord, Finding
from .preference import pairing, retrieval
from .preference.store import PreferenceStore
from .similarity import compare, negatives_from_store

PROMPT_VERSION = "three-part-v1"
SCORE_VERSION = "pairwise-score-v1"
BLOCK_PATTERNS = (
    re.compile(r"(建议|应|请)?(?:使用|给予|给予患者|采用).{0,12}(?:药物|治疗|手术|化疗|抗生素)"),
    re.compile(r"诊断(?:为|考虑|意见)[:：]"),
    re.compile(r"治疗方案[:：]"),
)


def postprocess(text: str) -> Tuple[bool, str]:
    hit = next((m.group(0) for p in BLOCK_PATTERNS for m in [p.search(text or "")] if m), "")
    return (not hit), hit


def template_baseline(finding: Finding) -> str:
    return (
        f"缺什么：{finding.defect_type}存在记录缺项（{finding.defect_desc[:80]}）。\n"
        f"怎么改：由责任科室补齐并复核该记录，质控科于下周例会前抽查。\n"
        "限期：本周内完成整改并反馈。"
    )


class Drafter:
    def __init__(self, gateway: Any, store: PreferenceStore, *,
                 similarity_threshold: float = 0.82,
                 progress_cb: Optional[Callable[[dict], None]] = None) -> None:
        self.gateway = gateway
        self.store = store
        self.similarity_threshold = similarity_threshold
        self.progress_cb = progress_cb

    def build_prompt(self, finding: Finding, matched: List[dict], recalled: Dict[str, Any]) -> str:
        """同一 finding_id 两次装配文本完全一致（顺序与字段固定）。"""
        clause_lines = []
        for clause in matched:
            if not clause.get("basis"):
                continue
            clause_lines.append(f"- {clause['code']} v{clause['version']}：{clause['text']}（依据：{clause['basis']}）")
        sample_lines = []
        for pair in recalled.get("pairs", []):
            sample_lines.append(f"- 采纳：{pair['chosen_text']}｜退回：{pair['rejected_text']}")
        for binary in recalled.get("binary", []):
            label = "认可" if binary["label"] == "desirable" else "退回"
            sample_lines.append(f"- {label}：{binary['completion']}")
        parts = [
            "请按三段式起草病历质控整改意见，只写文书层（缺什么/怎么改/限期）。",
            f"缺陷编号：{finding.finding_id}",
            f"科室：{finding.dept_code}；缺陷类型：{finding.defect_type}；规则码：{finding.rule_code}",
            f"缺陷描述：{finding.defect_desc}",
            f"复发次数：{finding.recurrence_count}；影响面：{finding.impact_level}",
            "命中条款：" + ("\n".join(clause_lines) if clause_lines else "无（不得引用任何条款号）"),
            "偏好样例：" + ("\n".join(sample_lines) if sample_lines else "无（冷启动，输出模板基线稿）"),
            "仅返回 JSON：{\"text\": \"三段式正文\"}。禁止诊断结论、治疗建议、签名、合格判定。",
        ]
        return "\n".join(parts)

    def build_score_prompt(self, finding: Finding, candidate_a: str, candidate_b: str) -> str:
        pairs = pairing.build_pairs(self.store, finding.finding_id, finding.defect_type, finding.dept_code)
        lines = [f"缺陷：{finding.defect_type}｜{finding.defect_desc}", f"A：{candidate_a}", f"B：{candidate_b}",
                 "主任偏好样例（采纳 / 退回）："]
        for pair in pairs["pairs"]:
            lines.append(f"- {pair['chosen_text']} / {pair['rejected_text']}")
        for group in pairs["pairs_with_extras"]:
            for extra in group["extra_negatives"]:
                lines.append(f"- 退回补充：{extra['completion']}")
        lines.append("仅返回 JSON：{\"winner_side\":\"a|b\",\"confidence_hint\":0-1,\"reason\":\"...\"}；不生成正文。")
        return "\n".join(lines)

    def generate_candidates(self, finding: Finding, prompt: str, *, cold_start: bool) -> List[str]:
        if cold_start:
            return [template_baseline(finding)]
        candidates: List[str] = []
        # 同一骨架、同一采样参数，仅提示次序不同（网关 temperature 固定为 0）。
        for order in ("A", "B"):
            result, _ = self.gateway.generate(prompt + f"\n候选次序标记：{order}", PROMPT_VERSION)
            candidates.append(result.text.strip())
        return candidates

    def draft_one(self, finding: Finding, batch_id: str = "") -> DraftRecord:
        matched, match_reason = clause_store.match(finding.defect_type, finding.rule_code)
        matched = [c for c in matched if c.get("basis")]
        recalled = retrieval.recall(self.store, finding.defect_type, finding.dept_code)
        cold_start = not recalled["pairs"] and not recalled["binary"]
        prompt = self.build_prompt(finding, matched, recalled)
        candidates = self.generate_candidates(finding, prompt, cold_start=cold_start)
        blocked = [(text, postprocess(text)[1]) for text in candidates if not postprocess(text)[0]]
        if blocked:
            raise QCPError(ErrorCode.MODEL_SCHEMA_INVALID,
                           "草稿命中诊断/治疗建议拦截：" + blocked[0][1][:40])

        cited = ""
        if matched:
            clause = matched[0]
            cited = str(clause["code"])
            clause_store.register_ref(finding.finding_id, clause)

        winner_text = candidates[0]
        loser_text = ""
        winner_side: Optional[str] = None
        confidence = 0.0
        if cold_start:
            winner_side = None
        else:
            a, b = candidates[0], candidates[1] if len(candidates) > 1 else candidates[0]
            score_prompt = self.build_score_prompt(finding, a, b)
            result, _ = self.gateway.score(score_prompt, SCORE_VERSION)
            winner_side = result.winner_side
            confidence = float(result.confidence_hint)
            winner_text = a if winner_side == "a" else b
            loser_text = b if winner_side == "a" else a

        negatives = negatives_from_store(self.store)
        negatives = [n for n in negatives if n.get("defect_type") in ("", finding.defect_type)]
        similarity = compare(winner_text, negatives, threshold=self.similarity_threshold)
        record = DraftRecord(
            finding_id=finding.finding_id, dept_code=finding.dept_code,
            defect_type=finding.defect_type, iso_week=finding.iso_week,
            draft_text=winner_text, cited_rule_code=cited,
            source_ref=[str(x) for x in recalled["matched_sample_ids"]],
            candidate_pick=winner_side, candidate_a=candidates[0],
            candidate_b=candidates[1] if len(candidates) > 1 else "",
            loser_text=loser_text, model_confidence_hint=confidence,
            status="drafted", similarity_grade=str(similarity["grade"]),
            similarity_detail=similarity,
            template_baseline=cold_start,
            baseline_reason="暂无该科室偏好样例" if cold_start else "",
            reference_text="",
            extra={"match_reason": match_reason, "batch_id": batch_id,
                   "score_prompt_version": SCORE_VERSION},
        )
        if self.progress_cb:
            self.progress_cb({"finding_id": finding.finding_id, "stage": "draft_done"})
        return record
