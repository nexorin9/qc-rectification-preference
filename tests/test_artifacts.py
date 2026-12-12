import json

from qcpreference.artifacts import (EXPORT_HEADERS, append_draft, batch_score_path,
                                    drafts_path, export_xlsx, load_drafts, read_xlsx,
                                    write_batch_score, write_drafts, xlsx_path)
from qcpreference.models import DraftRecord


def record(i):
    return DraftRecord(finding_id=f"F{i}", dept_code="D01", defect_type="首程缺项",
                       draft_text="缺什么：缺项。怎么改：补齐。限期：本周。",
                       cited_rule_code="", status="drafted", priority_rank=i)


def test_three_artifacts(tmp_path):
    path = drafts_path(tmp_path, "D01", "2026W45")
    write_drafts([record(1)], path)
    append_draft(record(2), path)
    rows = load_drafts(path)
    assert [r.finding_id for r in rows] == ["F1", "F2"]
    assert all(json.loads(line)["status"] == "drafted" for line in path.read_text(encoding="utf-8").splitlines())
    score_path = batch_score_path(tmp_path)
    write_batch_score({"items": [r.to_dict() for r in rows], "groups": {}}, score_path)
    assert json.loads(score_path.read_text(encoding="utf-8"))["items"]
    xlsx = export_xlsx(rows, xlsx_path(tmp_path), {"F1": 1, "F2": 2})
    values = read_xlsx(xlsx)
    assert tuple(values[0]) == EXPORT_HEADERS
    assert len(values) == 3
