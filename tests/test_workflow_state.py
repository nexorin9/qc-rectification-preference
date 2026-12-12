import pytest

from qcpreference.errors import QCPError
from qcpreference.models import Finding
from qcpreference.workflow import ALLOWED, STATES, StateMachine, idempotency_key


def test_six_states_and_illegal_transitions():
    sm = StateMachine()
    sequence = ("drafted", "awaiting_confirm", "written_back", "rejected", "rewritten", "awaiting_confirm")
    for state in sequence:
        assert sm.transition("F1", state) == state
    assert sm.current_state("F1") == "awaiting_confirm"
    assert len(sm.history("F1")) >= 6
    assert STATES == ("pending_draft", "drafted", "awaiting_confirm", "written_back", "rejected", "rewritten")
    for target in ("written_back", "rewritten", "awaiting_confirm"):
        with pytest.raises(QCPError):
            StateMachine().transition("F2", target)
    assert "ILLEGAL:written_back" in [h["to_state"] for h in StateMachine().history("F2")]


def test_entity_binding_and_idempotency():
    incomplete = Finding.from_dict({"dept_code": "D01", "defect_type": "首程缺项", "defect_desc": "缺项"})
    assert not incomplete.is_complete and incomplete.flags[0].startswith("incomplete:")
    a = Finding.from_dict({"finding_id": "F1", "dept_code": "D01", "defect_type": "首程缺项", "defect_desc": "同描述"})
    b = Finding.from_dict({"finding_id": "F2", "dept_code": "D01", "defect_type": "首程缺项", "defect_desc": "同描述"})
    assert a.finding_id != b.finding_id
    assert idempotency_key("D01", "F1", "2026W45") == idempotency_key("D01", "F1", "2026W45")
    assert len(set(ALLOWED)) == 6
