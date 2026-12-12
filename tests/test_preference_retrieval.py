from qcpreference.preference import retrieval
from qcpreference.preference.store import PreferenceStore


def test_recall_exact_relaxed_budget_and_reason():
    store = PreferenceStore()
    for i in range(4):
        store.insert_pair(f"p{i}", f"采纳{i}", f"退回{i}", finding_id=f"F{i}",
                          defect_type="首程缺项", dept_code="D01")
        store.insert_binary(f"p{i}", f"空话{i}", "undesirable", finding_id=f"F{i}",
                            defect_type="首程缺项", dept_code="D01")
    result = retrieval.recall(store, "首程缺项", "D01")
    assert result["recall_reason"] == "exact_dept_type"
    assert len(result["pairs"]) == 2 and len(result["binary"]) == 3
    assert result["matched_sample_ids"]
    relaxed = retrieval.recall(store, "首程缺项", "D99")
    assert relaxed["relaxed_scope"] is True and relaxed["recall_reason"] == "type_only"
    empty = retrieval.recall(store, "未知", "D99")
    assert empty["recall_reason"] == "none" and empty["pairs"] == [] and empty["binary"] == []
