"""产物层：drafts.jsonl / batch_score.json / 整改意见清单 .xlsx，原子写入。"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .errors import ErrorCode, QCPError
from .models import DraftRecord
from .phi import find_phi

EXPORT_HEADERS = ("finding_id", "dept_code", "defect_type", "整改意见正文", "引用条款",
                  "优先序", "状态", "雷同级")


def drafts_path(out_dir: str | Path, dept_code: str = "ALL", iso_week: str = "ALL") -> Path:
    return Path(out_dir) / f"drafts_{dept_code}_{iso_week}.jsonl"


def batch_score_path(out_dir: str | Path, dept_code: str = "ALL", iso_week: str = "ALL") -> Path:
    return Path(out_dir) / f"batch_score_{dept_code}_{iso_week}.json"


def xlsx_path(out_dir: str | Path, dept_code: str = "ALL", iso_week: str = "ALL") -> Path:
    return Path(out_dir) / f"整改意见清单_{dept_code}_{iso_week}.xlsx"


def atomic_write_text(path: str | Path, content: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)
    return path


def load_drafts(path: str | Path) -> List[DraftRecord]:
    path = Path(path)
    if not path.exists():
        return []
    result: List[DraftRecord] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            result.append(DraftRecord.from_dict(json.loads(line)))
    return result


def write_drafts(records: Iterable[DraftRecord], path: str | Path) -> Path:
    content = "".join(json.dumps(r.to_dict(), ensure_ascii=False, sort_keys=True) + "\n" for r in records)
    return atomic_write_text(path, content)


def append_draft(record: DraftRecord, path: str | Path) -> Path:
    existing = load_drafts(path)
    existing.append(record)
    return write_drafts(existing, path)


def write_batch_score(score: Dict[str, Any], path: str | Path) -> Path:
    return atomic_write_text(path, json.dumps(score, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def _row_for(record: DraftRecord, ranks: Dict[str, int] | None = None) -> list[Any]:
    ranks = ranks or {}
    return [
        record.finding_id, record.dept_code, record.defect_type, record.draft_text,
        record.cited_rule_code, ranks.get(record.finding_id, record.priority_rank),
        record.status, record.similarity_grade,
    ]


def check_export(records: Iterable[DraftRecord]) -> None:
    """导出前脱敏闸门：命中患者标识即拒绝整批导出，不给半成品。"""
    for record in records:
        for field, value in record.to_dict().items():
            if isinstance(value, str):
                hits = find_phi(value)
                if hits:
                    raise QCPError(ErrorCode.PHI_DETECTED,
                                   f"导出被拒：{record.finding_id} 的 {field} 命中 "
                                   + "、".join(str(h["kind"]) for h in hits))
            elif isinstance(value, (list, dict)):
                hits = find_phi(json.dumps(value, ensure_ascii=False))
                if hits:
                    raise QCPError(ErrorCode.PHI_DETECTED,
                                   f"导出被拒：{record.finding_id} 的 {field} 命中患者标识")


def export_xlsx(records: Iterable[DraftRecord], path: str | Path,
                ranks: Dict[str, int] | None = None) -> Path:
    records = list(records)
    check_export(records)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "整改意见清单"
    ws.append(EXPORT_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="EAF0F6")
    for record in records:
        ws.append(_row_for(record, ranks))
    widths = (22, 12, 18, 72, 18, 10, 16, 12)
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws.freeze_panes = "A2"
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    os.close(fd)
    try:
        wb.save(temp_name)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)
    return path


def read_xlsx(path: str | Path) -> List[list[Any]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    values = [list(row) for row in ws.iter_rows(values_only=True)]
    wb.close()
    return values
