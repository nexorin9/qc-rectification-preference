import inspect
import threading

from qcpreference.preference.store import PreferenceStore


def test_two_tables_and_queries():
    store = PreferenceStore()
    store.insert_pair("p1", "采纳写法", "退回写法", finding_id="F1", defect_type="首程缺项", dept_code="D01")
    store.insert_binary("p1", "空话写法", "undesirable", finding_id="F1",
                        defect_type="首程缺项", dept_code="D01")
    assert store.counts()["pairs"] == 1 and store.counts()["binary"] == 1
    assert store.query_by_finding("F1")["pairs"][0]["chosen_text"] == "采纳写法"
    assert store.query_by_type_dept("首程缺项", "D01")["binary"][0]["label"] == "undesirable"
    assert len(store.query_by_range("2000-01-01", "2999-01-01")["pairs"]) == 1


def test_idempotent_and_thread_safe():
    store = PreferenceStore()
    first = store.insert_binary("p", "c", "desirable", finding_id="F2", content_hash="h1")
    second = store.insert_binary("p", "c", "desirable", finding_id="F2", content_hash="h1")
    assert first == second and store.counts()["binary"] == 1
    errors = []
    def worker(i):
        try:
            store.insert_pair(f"p{i}", f"c{i}", f"r{i}", finding_id=f"T{i}")
        except Exception as exc:
            errors.append(exc)
    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads: t.start()
    for t in threads: t.join()
    assert not errors and store.counts()["pairs"] == 8


def test_no_write_entrypoint():
    source = inspect.getsource(PreferenceStore).lower()
    assert "update " not in source and "delete " not in source
