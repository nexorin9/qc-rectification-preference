from qcpreference import clauses, writeback
from qcpreference.models import DraftRecord
from qcpreference.workflow import StateMachine

from tests.stubs.qc_stub import make_qc_transport
from qcpreference.config import Config
from qcpreference.qc_client import QCClient


def confirmed_record():
    return DraftRecord(finding_id="F1", dept_code="D01", defect_type="首程缺项",
                       draft_text="缺什么：缺项。怎么改：补齐。限期：本周。",
                       cited_rule_code="", candidate_pick="a", status="awaiting_confirm",
                       iso_week="2026W45")


def test_guard_blocks_unconfirmed_and_partial_fields():
    record = confirmed_record()
    assert writeback.guard(record, False)[0] is False
    assert writeback.guard(record, True)[0] is True
    record.status = "drafted"
    assert writeback.guard(record, True)[0] is False
    record.status = "awaiting_confirm"
    record.draft_text = ""
    assert writeback.guard(record, True)[0] is False


def test_writeback_body_idempotency_and_no_unconfirmed_post():
    counters = {}
    client = QCClient(Config(qc_base_url="http://qc.invalid", qc_api_token="t"),
                      transport=make_qc_transport([], counters))
    records = [confirmed_record()]
    result = writeback.writeback_batch(records, [], client)
    assert result["attempted"] == 0 and counters.get("post", 0) == 0
    result = writeback.writeback_batch(records, ["F1"], client)
    assert result["written"] == 1 and counters["post"] == 1
    body = writeback.build_body(records[0])
    assert body["status"] == "confirmed" and set(body) >= set(writeback.BODY_FIELDS)
    again = writeback.writeback_batch(records, ["F1"], client)
    assert again["deduped"] == 1 and again["attempted"] == 0
    assert StateMachine().current_state("F1") == "written_back"


def test_reject_keeps_history():
    from qcpreference.preference.store import PreferenceStore
    store = PreferenceStore()
    sm = StateMachine()
    sm.transition("F9", "drafted")
    writeback.reject_record("F9", store, "太软", sm)
    assert sm.current_state("F9") == "rejected"
    assert any(e["source_finding_id"] == "F9" for e in store.evolution())
