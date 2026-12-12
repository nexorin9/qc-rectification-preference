"""右侧优先序面板：按 score 降序 + 高发类型 Top-N + 雷同级 + 择优提示。"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QHeaderView, QLabel, QTableView, QVBoxLayout, QWidget

from qcpreference.models import DraftRecord
from qcpreference.ui.theme import TOKENS, semantic_color

P_COLUMNS: tuple[str, ...] = (
    "finding_id",
    "defect_type",
    "recurrence_count",
    "impact_level",
    "similarity_grade",
    "priority_score",
    "hint",
)

P_HEADERS: Dict[str, str] = {
    "finding_id": "缺陷编号",
    "defect_type": "缺陷类型",
    "recurrence_count": "复发",
    "impact_level": "影响面",
    "similarity_grade": "雷同级",
    "priority_score": "优先分",
    "hint": "择优提示",
}

P_WIDTHS: Dict[str, int] = {
    "finding_id": 116,
    "defect_type": 108,
    "recurrence_count": 52,
    "impact_level": 64,
    "similarity_grade": 64,
    "priority_score": 64,
    "hint": 120,
}

SIMILARITY_SEMANTIC: Dict[str, str] = {
    "high": "status_failed",
    "medium": "status_pending",
    "low": "status_confirmed",
    "none": "text_secondary",
}

_EMPTY_TEXT = "暂无优先序：先起草本批，系统会按复发次数与影响面计算排序。"


class PriorityTableModel(QAbstractTableModel):
    """按 priority_score 降序展示的只读表格数据源。"""

    def __init__(self, drafts: Optional[List[DraftRecord]] = None, parent=None):
        super().__init__(parent)
        self._rows: List[DraftRecord] = []
        self.set_drafts(drafts or [])

    def set_drafts(self, drafts: List[DraftRecord]) -> None:
        self.beginResetModel()
        self._rows = sorted(drafts or [], key=lambda d: int(d.priority_score or 0), reverse=True)
        self.endResetModel()

    def rows(self) -> List[DraftRecord]:
        return list(self._rows)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(P_COLUMNS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return P_HEADERS[P_COLUMNS[section]] if 0 <= section < len(P_COLUMNS) else None
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        draft = self._rows[index.row()]
        key = P_COLUMNS[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            if key == "recurrence_count":
                return str(int(draft.extra.get("recurrence_count", 0) or 0))
            if key == "hint":
                return f"置信 {float(draft.model_confidence_hint or 0):.0%}"
            value = getattr(draft, key, "")
            return str(value) if value not in (None, "") else "—"
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if key in ("recurrence_count", "priority_score"):
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.FontRole and key in ("recurrence_count", "priority_score"):
            family = TOKENS["light"]["font"]["family_mono"].split(",")[0].strip().strip('"')
            font = QFont(family)
            font.setPointSize(int(str(TOKENS["light"]["font"]["size_sm"]).replace("px", "")))
            return font
        if role == Qt.ItemDataRole.ForegroundRole and key == "similarity_grade":
            name = str(draft.similarity_grade or "none").lower()
            return QColor(semantic_color(SIMILARITY_SEMANTIC.get(name, "text_secondary")))
        return None


class PriorityPanel(QWidget):
    """优先序视图与统计摘要。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("priorityPanel")
        self._model = PriorityTableModel(parent=self)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        self.top_label = QLabel("高发缺陷类型 Top-N：—", self)
        self.top_label.setWordWrap(True)
        self.similarity_label = QLabel("雷同级：—", self)
        self.hint_label = QLabel("择优提示：—", self)
        self.hint_label.setObjectName("secondaryLabel")
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.top_label)
        layout.addWidget(self.similarity_label)
        layout.addWidget(self.hint_label)

        self.table = QTableView(self)
        self.table.setObjectName("priorityTable")
        self.table.setModel(self._model)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setStretchLastSection(False)
        for column, key in enumerate(P_COLUMNS):
            self.table.setColumnWidth(column, P_WIDTHS[key])
        layout.addWidget(self.table, 1)

        self.empty_label = QLabel(_EMPTY_TEXT, self)
        self.empty_label.setObjectName("emptyLabel")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)

    def set_drafts(self, drafts: List[DraftRecord]) -> None:
        self._model.set_drafts(drafts or [])
        self.empty_label.setVisible(self._model.rowCount() == 0)
        self.table.setVisible(self._model.rowCount() > 0)
        rows = self._model.rows()
        if not rows:
            self.top_label.setText("高发缺陷类型 Top-N：—")
            self.similarity_label.setText("雷同级：—")
            self.hint_label.setText("择优提示：先起草本批后再查看命中率。")
            return
        type_counts = Counter(str(d.defect_type or "未分类") for d in rows)
        top_n = " / ".join(f"{name}（{count}）" for name, count in type_counts.most_common(5))
        self.top_label.setText("高发缺陷类型 Top-N：" + top_n)
        grade_counts = Counter(str(d.similarity_grade or "none").lower() for d in rows)
        self.similarity_label.setText(
            "雷同级：高 {high} / 中 {medium} / 低 {low}".format(
                high=grade_counts.get("high", 0),
                medium=grade_counts.get("medium", 0),
                low=grade_counts.get("low", 0) + grade_counts.get("none", 0),
            )
        )
        confirmed = sum(1 for d in rows if d.status == "confirmed")
        drafted = sum(1 for d in rows if d.status != "pending_draft")
        rate = confirmed / drafted if drafted else 0.0
        self.hint_label.setText(
            f"择优提示：已确认 {confirmed} / 已起草 {drafted}，命中率 {rate:.0%}。"
        )

    def score_order(self) -> List[str]:
        return [str(d.finding_id) for d in self._model.rows()]

    def scores(self) -> List[int]:
        return [int(d.priority_score or 0) for d in self._model.rows()]

    def empty_text(self) -> str:
        return self.empty_label.text()


__all__ = ["PriorityPanel", "PriorityTableModel", "P_COLUMNS", "P_HEADERS"]
