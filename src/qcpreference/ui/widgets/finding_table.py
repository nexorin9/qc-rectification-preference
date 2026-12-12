"""缺陷清单表格：QTableView + QAbstractTableModel，过滤 / 排序 / 语义状态。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QHeaderView, QLabel, QTableView

from qcpreference.models import DraftRecord, Finding
from qcpreference.ui.theme import TOKENS, semantic_color

COLUMNS: tuple[str, ...] = (
    "finding_id",
    "dept_code",
    "defect_type",
    "defect_desc",
    "recurrence_count",
    "impact_level",
    "status",
    "priority_score",
)

HEADERS: Dict[str, str] = {
    "finding_id": "缺陷编号",
    "dept_code": "科室",
    "defect_type": "缺陷类型",
    "defect_desc": "缺陷描述",
    "recurrence_count": "复发次数",
    "impact_level": "影响面",
    "status": "状态",
    "priority_score": "优先序分",
}

COLUMN_WIDTHS: Dict[str, int] = {
    "finding_id": 132,
    "dept_code": 92,
    "defect_type": 116,
    "defect_desc": 300,
    "recurrence_count": 88,
    "impact_level": 88,
    "status": 96,
    "priority_score": 92,
}

STATUS_LABELS: Dict[str, str] = {
    "pending_draft": "待起草",
    "drafted": "已起草",
    "confirmed": "已确认",
    "rejected": "已打回",
    "skipped": "已跳过",
    "failed": "失败",
    "pending": "待确认",
    "pass": "通过",
    "fail": "不通过",
}

STATUS_SEMANTIC: Dict[str, str] = {
    "pending_draft": "status_pending",
    "pending": "status_pending",
    "drafted": "status_drafted",
    "confirmed": "status_confirmed",
    "pass": "status_confirmed",
    "rejected": "status_rejected",
    "failed": "status_failed",
    "fail": "status_failed",
    "skipped": "status_skipped",
    "draft": "status_drafted",
}

_EMPTY_TEXT = "本周该科室没有导入缺陷清单，先拖入质控系统导出的清单，或调整科室 / 类型筛选。"


def status_label(finding: Finding, draft: Optional[DraftRecord]) -> str:
    """状态列同时有文字与语义色，颜色不单独承载含义。"""
    key = (draft.status if draft is not None else "") or finding.verdict or "pending_draft"
    return STATUS_LABELS.get(key, key)


def status_color_name(finding: Finding, draft: Optional[DraftRecord]) -> str:
    key = (draft.status if draft is not None else "") or finding.verdict or "pending_draft"
    if draft is not None and draft.failure_stage:
        return "status_failed"
    return STATUS_SEMANTIC.get(key, "text_secondary")


class FindingTableModel(QAbstractTableModel):
    """缺陷数据源：保留原始顺序，按科室 / 类型过滤，按优先序排序。"""

    def __init__(self, findings: Optional[List[Finding]] = None, parent=None):
        super().__init__(parent)
        self._findings: List[Finding] = list(findings or [])
        self._drafts: Dict[str, DraftRecord] = {}
        self._dept_filter = ""
        self._type_filter = ""
        self._status_filter = ""
        self._sort_column: Optional[int] = None
        self._sort_descending = True
        self._visible: List[Finding] = []
        self._rebuild()

    # ------------------------------------------------------------------
    # 数据注入
    # ------------------------------------------------------------------
    def set_findings(self, findings: List[Finding]) -> None:
        self.beginResetModel()
        self._findings = list(findings or [])
        self._rebuild()
        self.endResetModel()

    def set_drafts(self, drafts: List[DraftRecord]) -> None:
        self.beginResetModel()
        self._drafts = {d.finding_id: d for d in (drafts or [])}
        self._rebuild()
        self.endResetModel()

    def set_filters(
        self,
        dept_code: str = "",
        defect_type: str = "",
        status: str = "",
    ) -> None:
        self.beginResetModel()
        self._dept_filter = (dept_code or "").strip()
        self._type_filter = (defect_type or "").strip()
        self._status_filter = (status or "").strip()
        self._rebuild()
        self.endResetModel()

    def sort_by_priority(self, descending: bool = True) -> None:
        self.sort(COLUMNS.index("priority_score"),
                  Qt.SortOrder.DescendingOrder if descending else Qt.SortOrder.AscendingOrder)

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        if column < 0 or column >= len(COLUMNS):
            return
        self.layoutAboutToBeChanged.emit()
        self._sort_column = column
        self._sort_descending = order == Qt.SortOrder.DescendingOrder
        self._rebuild()
        self.layoutChanged.emit()

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------
    @staticmethod
    def _contains(haystack: str, needle: str) -> bool:
        return not needle or needle.casefold() in (haystack or "").casefold()

    def _rebuild(self) -> None:
        rows = []
        for finding in self._findings:
            draft = self._drafts.get(finding.finding_id)
            if not self._contains(finding.dept_code, self._dept_filter):
                continue
            if not self._contains(finding.defect_type, self._type_filter):
                continue
            if self._status_filter:
                label = status_label(finding, draft)
                if not self._contains(label, self._status_filter) and not self._contains(
                    (draft.status if draft else finding.verdict), self._status_filter
                ):
                    continue
            rows.append(finding)
        if self._sort_column is not None:
            key_name = COLUMNS[self._sort_column]
            rows.sort(
                key=lambda f: self._sort_key(f, key_name),
                reverse=self._sort_descending,
            )
        self._visible = rows

    def _sort_key(self, finding: Finding, key_name: str) -> Any:
        draft = self._drafts.get(finding.finding_id)
        if key_name == "priority_score":
            return int(draft.priority_score) if draft else 0
        if key_name == "status":
            return status_label(finding, draft)
        value = getattr(finding, key_name, "")
        if isinstance(value, (int, float)):
            return value
        return str(value).casefold()

    def finding_at(self, row: int) -> Optional[Finding]:
        if 0 <= row < len(self._visible):
            return self._visible[row]
        return None

    def visible_findings(self) -> List[Finding]:
        return list(self._visible)

    # ------------------------------------------------------------------
    # QAbstractTableModel 接口
    # ------------------------------------------------------------------
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._visible)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(COLUMNS):
            return HEADERS[COLUMNS[section]]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        finding = self.finding_at(index.row())
        if finding is None:
            return None
        draft = self._drafts.get(finding.finding_id)
        key = COLUMNS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if key == "status":
                return status_label(finding, draft)
            if key == "priority_score":
                return str(int(draft.priority_score)) if draft else "—"
            return str(getattr(finding, key, ""))
        if role == Qt.ItemDataRole.ToolTipRole:
            if key == "defect_desc":
                return finding.defect_desc
            if key == "status" and draft is not None and draft.failure_reason:
                return draft.failure_reason
            return None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if key in ("recurrence_count", "priority_score"):
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.FontRole and key in ("recurrence_count", "priority_score"):
            family = TOKENS["light"]["font"]["family_mono"].split(",")[0].strip().strip('"')
            font = QFont(family)
            font.setPointSize(int(str(TOKENS["light"]["font"]["size_sm"]).replace("px", "")))
            return font
        if role == Qt.ItemDataRole.ForegroundRole:
            if key == "status":
                return QColor(semantic_color(status_color_name(finding, draft)))
            if draft is not None and draft.failure_stage:
                return QColor(semantic_color("status_failed"))
            return None
        return None


class FindingTableView(QTableView):
    """固定列宽的缺陷表；空态给出业务指引，选择变化携带 finding_id。"""

    selection_changed = Signal(str)

    def __init__(self, model: Optional[FindingTableModel] = None, parent=None):
        super().__init__(parent)
        self.setObjectName("findingTable")
        self.setModel(model or FindingTableModel(parent=self))
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setStretchLastSection(False)
        header.setHighlightSections(False)
        for column, key in enumerate(COLUMNS):
            self.setColumnWidth(column, COLUMN_WIDTHS[key])
        self.verticalHeader().setVisible(False)
        self._empty_label = QLabel(_EMPTY_TEXT, self.viewport())
        self._empty_label.setObjectName("emptyLabel")
        self._empty_label.setWordWrap(True)
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.hide()
        self.model().modelReset.connect(self._update_empty)
        self.selectionModel().currentRowChanged.connect(self._on_current_row_changed)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 事件命名
        super().resizeEvent(event)
        self._update_empty()

    def _update_empty(self) -> None:
        has_rows = self.model().rowCount() > 0
        self._empty_label.setVisible(not has_rows)
        if not has_rows:
            self._empty_label.setGeometry(self.viewport().rect())

    def _on_current_row_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        finding = self.model().finding_at(current.row()) if current.isValid() else None
        if finding is not None:
            self.selection_changed.emit(finding.finding_id)

    def current_finding(self) -> Optional[Finding]:
        return self.model().finding_at(self.currentIndex().row())

    def empty_text(self) -> str:
        return self._empty_label.text()


__all__ = [
    "COLUMNS",
    "HEADERS",
    "COLUMN_WIDTHS",
    "STATUS_LABELS",
    "FindingTableModel",
    "FindingTableView",
    "status_label",
    "status_color_name",
]
