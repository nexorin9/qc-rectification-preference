import pytest

from qcpreference import artifacts
from qcpreference.errors import ErrorCode, QCPError
from qcpreference.models import DraftRecord


def test_export_rejects_phi_and_keeps_column_order(tmp_path):
    clean = DraftRecord(finding_id="F1", dept_code="D01", defect_type="首程缺项",
                        draft_text="缺什么：缺项。怎么改：补齐。限期：本周。", status="drafted")
    path = artifacts.export_xlsx([clean], tmp_path / "clean.xlsx")
    values = artifacts.read_xlsx(path)
    assert tuple(values[0]) == artifacts.EXPORT_HEADERS
    assert len(values[1:]) == 1
    dirty = DraftRecord(finding_id="F2", dept_code="D01", defect_type="首程缺项",
                        draft_text="患者姓名：张三，请补齐", status="drafted")
    with pytest.raises(QCPError) as exc:
        artifacts.export_xlsx([clean, dirty], tmp_path / "dirty.xlsx")
    assert exc.value.code == ErrorCode.PHI_DETECTED
    assert not (tmp_path / "dirty.xlsx").exists()


def test_export_rows_match_drafts(tmp_path):
    rows = [DraftRecord(finding_id=f"F{i}", dept_code="D01", defect_type="首程缺项",
                        draft_text="正文", status="drafted") for i in range(3)]
    draft_path = artifacts.drafts_path(tmp_path)
    artifacts.write_drafts(rows, draft_path)
    export = artifacts.export_xlsx(artifacts.load_drafts(draft_path), tmp_path / "x.xlsx",
                                   {f"F{i}": i for i in range(3)})
    values = artifacts.read_xlsx(export)
    assert len(values) - 1 == len(artifacts.load_drafts(draft_path))
    ids = [r[0] for r in values[1:]]
    assert len(ids) == len(set(ids))
    assert [r[5] for r in values[1:]] == [0, 1, 2]
