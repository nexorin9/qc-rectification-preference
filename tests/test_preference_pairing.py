import inspect

from qcpreference.preference import pairing
from qcpreference.preference.store import PreferenceStore


def test_pairing_priority_relaxation_and_history():
    store = PreferenceStore()
    store.insert_pair("p1", "采纳A", "退回A", finding_id="F1", defect_type="首程缺项", dept_code="D01")
    store.insert_binary("p1", "补充退回", "undesirable", finding_id="F1",
                        defect_type="首程缺项", dept_code="D01")
    result = pairing.build_pairs(store, "F1", "首程缺项", "D01")
    assert result["reason"] == "finding_id_exact"
    assert result["pairs"][0]["chosen_text"] == "采纳A"
    assert result["pairs_with_extras"][0]["extra_negatives"][0]["completion"] == "补充退回"
    empty = pairing.build_pairs(store, "NOPE", "未知", "D99")
    assert empty["pairs"] == [] and empty["reason"] == "no_pair_found"
    store.insert_pair("p2", "采纳B", "退回B", finding_id="F2", defect_type="查房记录缺项", dept_code="D02")
    relaxed = pairing.build_pairs(store, "NOPE", "查房记录缺项", "D02")
    assert relaxed["reason"] == "type_dept_relaxed" and relaxed["relaxed_scope"]


def test_pairing_read_only():
    assert "insert" not in inspect.getsource(pairing).lower()
