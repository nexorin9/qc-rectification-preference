from types import SimpleNamespace

import pytest

from qcpreference.drafter import Drafter
from qcpreference.errors import QCPError
from qcpreference.models import Finding
from qcpreference.preference.store import PreferenceStore
from qcpreference.workflow import BatchRunner
from qcpreference.artifacts import drafts_path, write_drafts, load_drafts


class Gateway:
    def __init__(self, fail_score=False):
        self.calls = {"generate": 0, "score": 0}
        self.fail_score = fail_score

    def generate(self, prompt, version):
        self.calls["generate"] += 1
        return SimpleNamespace(text="缺什么：缺项。怎么改：补齐。限期：本周。", finish_reason="stop"), "g"

    def score(self, prompt, version):
        self.calls["score"] += 1
        if self.fail_score:
            raise QCPError("MODEL_PARSE_FAILED", "打分返回非 JSON")
        return SimpleNamespace(winner_side="b", confidence_hint=0.9, reason="更贴合主任口径"), "s"


def seeded_store():
    store = PreferenceStore()
    store.insert_pair("p", "采纳写法", "退回写法", finding_id="P1", defect_type="首程缺项", dept_code="D01")
    store.insert_binary("p", "空话写法", "undesirable", finding_id="P1", defect_type="首程缺项", dept_code="D01")
    return store


def f(i):
    return Finding(finding_id=f"F{i}", dept_code="D01", defect_type="首程缺项",
                   defect_desc="缺诊疗计划", rule_code="", iso_week="2026W45")


def test_winner_single_flow_and_separate_requests(tmp_path):
    gateway = Gateway()
    store = seeded_store()
    record = Drafter(gateway, store).draft_one(f(1))
    assert gateway.calls == {"generate": 2, "score": 1}
    assert record.candidate_pick == "b"
    assert record.loser_text == record.candidate_a
    assert record.draft_text == record.candidate_b
    path = drafts_path(tmp_path)
    write_drafts([record], path)
    assert len(load_drafts(path)) == 1
    assert sum(1 for r in load_drafts(path) if r.candidate_pick) == 1


def test_score_failure_is_isolated(tmp_path):
    path = drafts_path(tmp_path)
    runner = BatchRunner(lambda finding, key: Drafter(Gateway(fail_score=True), seeded_store()).draft_one(finding),
                         drafts_path=path, iso_week="2026W45")
    records = runner.run([f(1), f(2)])
    assert len(records) == 2
    assert all(r.status == "failed" and r.failure_stage == "pick" for r in records)
    assert all(r.candidate_pick is None for r in records)
