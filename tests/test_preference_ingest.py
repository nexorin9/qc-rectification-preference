from qcpreference.preference import ingest
from qcpreference.preference.store import PreferenceStore


def test_rejected_into_binary_and_pairing():
    store = PreferenceStore()
    stats = ingest.from_qc_records(store, [
        {"finding_id": "F1", "draft_text": "空话写法", "verdict": "rejected",
         "defect_type": "首程缺项", "dept_code": "D01"},
    ])
    assert stats["rejected"] == 1 and store.counts()["binary"] == 1
    assert store.all_binary()[0]["label"] == "undesirable"
    ingest.from_qc_records(store, [
        {"finding_id": "F1", "draft_text": "具体写法", "verdict": "accepted",
         "defect_type": "首程缺项", "dept_code": "D01"},
    ])
    assert store.counts()["pairs"] == 1


def test_idempotent_sticky_note_and_phi_reject():
    store = PreferenceStore()
    ok1, _, sid1 = ingest.add_sticky_note(store, "太软，没写期限", "rejected", finding_id="F2")
    ok2, _, sid2 = ingest.add_sticky_note(store, "太软，没写期限", "rejected", finding_id="F2")
    assert ok1 and ok2 and sid1 == sid2 and store.counts()["binary"] == 1
    ok, hint, _ = ingest.add_sticky_note(store, "患者姓名：张三 太软", "rejected")
    assert not ok and "患者" in hint
    assert store.counts()["binary"] == 1
    assert store.evolution()


def test_no_write_entrypoint():
    source = open(ingest.__file__, encoding="utf-8").read()
    assert "delete" not in source.lower() and "update" not in source.lower()
