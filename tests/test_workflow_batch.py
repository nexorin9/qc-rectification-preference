from qcpreference.artifacts import drafts_path, load_drafts
from qcpreference.errors import QCPError, ErrorCode
from qcpreference.models import DraftRecord, Finding
from qcpreference.workflow import BatchRunner, StateMachine


def make_findings(n):
    return [Finding(finding_id=f"F{i}", dept_code="D01", defect_type="首程缺项",
                    defect_desc=f"第{i}条", iso_week="2026W45") for i in range(n)]


def test_300_items_resume_and_isolation(tmp_path):
    path = drafts_path(tmp_path)
    state = {"called": 0}

    def process(finding, key):
        state["called"] += 1
        if finding.finding_id == "F7":
            raise QCPError(ErrorCode.MODEL_TIMEOUT, "模拟超时")
        return DraftRecord(finding_id=finding.finding_id, dept_code="D01", defect_type="首程缺项",
                           draft_text="正文", status="drafted", iso_week="2026W45")

    runner = BatchRunner(process, drafts_path=path, iso_week="2026W45", should_stop=lambda: state["called"] >= 10)
    first = runner.run(make_findings(300))
    assert len(first) == 10
    before = len(load_drafts(path))
    runner2 = BatchRunner(process, drafts_path=path, iso_week="2026W45")
    records = runner2.run(make_findings(300))
    assert len(records) == 300 == len(load_drafts(path))
    assert before == 10
    assert [r.finding_id for r in records] == [f"F{i}" for i in range(300)]
    failed = [r for r in records if r.status == "failed"]
    assert len(failed) == 1 and failed[0].failure_stage == "draft"
    assert StateMachine().current_state("F0") == "awaiting_confirm"
