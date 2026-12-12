from types import SimpleNamespace

import pytest

from qcpreference import clauses
from qcpreference.drafter import Drafter, postprocess
from qcpreference.errors import QCPError, ErrorCode
from qcpreference.models import Finding
from qcpreference.preference.store import PreferenceStore


class Gateway:
    def __init__(self, *, blocked=False):
        self.calls = {"generate": 0, "score": 0}
        self.blocked = blocked

    def generate(self, prompt, version):
        self.calls["generate"] += 1
        text = "建议给予抗生素治疗" if self.blocked else "缺什么：记录缺项。怎么改：补齐并复核。限期：本周内。"
        return SimpleNamespace(text=text, finish_reason="stop"), "req"

    def score(self, prompt, version):
        self.calls["score"] += 1
        return SimpleNamespace(winner_side="a", confidence_hint=0.8, reason="更具体"), "req"


def finding():
    return Finding(finding_id="F1", dept_code="D01", defect_type="首程缺项",
                   defect_desc="首次病程记录缺诊疗计划", rule_code="", recurrence_count=2,
                   impact_level="high", iso_week="2026W45")


def test_cold_start_single_baseline():
    store = PreferenceStore()
    draft = Drafter(Gateway(), store).draft_one(finding())
    assert draft.template_baseline is True
    assert draft.baseline_reason == "暂无该科室偏好样例"
    assert draft.candidate_pick is None and draft.candidate_b == ""


def test_two_candidates_with_samples_and_deterministic_prompt():
    store = PreferenceStore()
    store.insert_pair("p", "采纳写法", "退回写法", finding_id="P1", defect_type="首程缺项", dept_code="D01")
    gateway = Gateway()
    drafter = Drafter(gateway, store)
    recalled = {"pairs": [], "binary": []}
    p1 = drafter.build_prompt(finding(), [], recalled)
    p2 = drafter.build_prompt(finding(), [], recalled)
    assert p1 == p2
    matched, reason = clauses.match("首程缺项", "")
    assert reason == "no_clause_matched"
    record = drafter.draft_one(finding())
    assert gateway.calls["generate"] == 2 and gateway.calls["score"] == 1
    assert record.candidate_a and record.candidate_b and record.candidate_pick == "a"
    assert record.cited_rule_code == ""


def test_postprocess_blocks_treatment_advice():
    ok, hit = postprocess("建议给予抗生素治疗")
    assert not ok and "抗生素" in hit
    store = PreferenceStore()
    store.insert_pair("p", "采纳写法", "退回写法", finding_id="P1", defect_type="首程缺项", dept_code="D01")
    with pytest.raises(QCPError) as exc:
        Drafter(Gateway(blocked=True), store).draft_one(finding())
    assert exc.value.code == ErrorCode.MODEL_SCHEMA_INVALID


def test_clause_only_with_basis(tmp_path):
    import json
    seeds = [{"code": "CL-B", "text": "按细则补齐", "version": "1", "source": "院内",
              "applies_to": "首程缺项", "basis": "院内评分细则"}]
    clauses.import_seeds(seeds)
    store = PreferenceStore()
    rec = Drafter(Gateway(), store).draft_one(finding())
    assert rec.cited_rule_code == "CL-B"
    assert clauses.refs_for("F1")[0]["version"] == 1
