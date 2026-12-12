"""逐条草稿编辑区：候选 A/B 择优呈现、条款展开、三条逐条动作信号。"""
from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from qcpreference.models import DraftRecord
from qcpreference.ui.theme import semantic_color

_EMPTY_TEXT = "从左侧缺陷表选择一条，查看候选整改意见并逐条确认。"
_LOSE_COLLAPSED = "展开负候选留档"
_LOSE_EXPANDED = "收起负候选"
_DETAILS_COLLAPSED = "展开命中条款与召回样例"
_DETAILS_EXPANDED = "收起命中条款与召回样例"

_STATUS_TEXT = {
    "pending_draft": "待起草",
    "drafted": "已起草",
    "confirmed": "已确认",
    "rejected": "已打回",
    "skipped": "已跳过",
    "failed": "失败",
}

_STATUS_SEMANTIC = {
    "pending_draft": "status_pending",
    "drafted": "status_drafted",
    "confirmed": "status_confirmed",
    "rejected": "status_rejected",
    "skipped": "status_skipped",
    "failed": "status_failed",
}


def _normalize_pick(pick: Optional[str]) -> str:
    text = (pick or "").strip().upper()
    if "B" in text:
        return "B"
    return "A"


class DraftEditor(QWidget):
    """胜出候选占据主编辑区，负候选折叠留档；正文可直接修改。"""

    confirm_requested = Signal(str, str, str)  # finding_id, 正文, 选中候选
    rewrite_requested = Signal(str)            # finding_id
    skip_requested = Signal(str)               # finding_id
    candidate_changed = Signal(str)            # A / B

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("draftEditor")
        self._draft: Optional[DraftRecord] = None
        self._current = "A"
        self._candidate_texts: Dict[str, str] = {"A": "", "B": ""}
        self._build_ui()

    # ------------------------------------------------------------------
    # 构建
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        self.title_label = QLabel("草稿编辑", self)
        self.meta_label = QLabel(_EMPTY_TEXT, self)
        self.meta_label.setObjectName("metaLabel")
        self.meta_label.setWordWrap(True)
        self.status_label = QLabel("状态：—", self)
        root.addWidget(self.title_label)
        root.addWidget(self.meta_label)
        root.addWidget(self.status_label)

        candidate_row = QHBoxLayout()
        self.candidate_group = QButtonGroup(self)
        self.candidate_group.setExclusive(True)
        self.button_a = QPushButton("候选 A", self)
        self.button_b = QPushButton("候选 B", self)
        self.button_a.setCheckable(True)
        self.button_b.setCheckable(True)
        self.button_a.setChecked(True)
        self.candidate_group.addButton(self.button_a, 0)
        self.candidate_group.addButton(self.button_b, 1)
        self.button_a.clicked.connect(lambda: self.show_candidate("A"))
        self.button_b.clicked.connect(lambda: self.show_candidate("B"))
        candidate_row.addWidget(self.button_a)
        candidate_row.addWidget(self.button_b)
        self.winner_label = QLabel("胜出：—", self)
        self.winner_label.setObjectName("secondaryLabel")
        candidate_row.addWidget(self.winner_label)
        candidate_row.addStretch(1)
        root.addLayout(candidate_row)

        self.text_edit = QTextEdit(self)
        self.text_edit.setObjectName("draftTextEdit")
        self.text_edit.setPlaceholderText("在此修改整改意见正文；确认本条后才会回写。")
        root.addWidget(self.text_edit, 1)

        self.loser_toggle = QPushButton(_LOSE_COLLAPSED, self)
        self.loser_toggle.setCheckable(True)
        self.loser_toggle.toggled.connect(self._toggle_loser)
        self.loser_edit = QTextEdit(self)
        self.loser_edit.setReadOnly(True)
        self.loser_edit.hide()
        root.addWidget(self.loser_toggle)
        root.addWidget(self.loser_edit)

        detail_frame = QFrame(self)
        detail_frame.setObjectName("bannerFrame")
        detail_layout = QVBoxLayout(detail_frame)
        self.detail_toggle = QPushButton(_DETAILS_COLLAPSED, self)
        self.detail_toggle.setCheckable(True)
        self.detail_toggle.toggled.connect(self._toggle_details)
        self.rule_label = QLabel("命中条款：—", self)
        self.ref_label = QLabel("召回样例 ID：—", self)
        self.ref_label.setWordWrap(True)
        self.rule_label.hide()
        self.ref_label.hide()
        detail_layout.addWidget(self.detail_toggle)
        detail_layout.addWidget(self.rule_label)
        detail_layout.addWidget(self.ref_label)
        root.addWidget(detail_frame)

        self.error_label = QLabel("", self)
        self.error_label.setObjectName("statusBad")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        root.addWidget(self.error_label)

        button_row = QHBoxLayout()
        self.confirm_button = QPushButton("确认本条", self)
        self.confirm_button.setObjectName("primaryButton")
        self.rewrite_button = QPushButton("打回重写", self)
        self.skip_button = QPushButton("跳过", self)
        self.confirm_button.clicked.connect(self._on_confirm)
        self.rewrite_button.clicked.connect(self._on_rewrite)
        self.skip_button.clicked.connect(self._on_skip)
        button_row.addWidget(self.confirm_button)
        button_row.addWidget(self.rewrite_button)
        button_row.addWidget(self.skip_button)
        root.addLayout(button_row)
        self._set_enabled(False)

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (
            self.button_a,
            self.button_b,
            self.text_edit,
            self.loser_toggle,
            self.detail_toggle,
            self.confirm_button,
            self.rewrite_button,
            self.skip_button,
        ):
            widget.setEnabled(enabled)

    # ------------------------------------------------------------------
    # 数据装载
    # ------------------------------------------------------------------
    def set_draft(self, draft: DraftRecord) -> None:
        self._draft = draft
        winner = _normalize_pick(draft.candidate_pick)
        self._candidate_texts = {
            "A": draft.candidate_a or (draft.draft_text if winner == "A" else ""),
            "B": draft.candidate_b or (draft.draft_text if winner == "B" else ""),
        }
        if not self._candidate_texts["A"] and not self._candidate_texts["B"]:
            self._candidate_texts[winner] = draft.draft_text or ""
        self.show_candidate(winner, emit=False, save_current=False)
        self.meta_label.setText(
            f"{draft.finding_id} · {draft.dept_code or '未填科室'} · {draft.defect_type or '未填类型'}"
        )
        status = draft.status or "pending_draft"
        status_text = _STATUS_TEXT.get(status, status)
        if draft.failure_stage:
            status_text += "（本条失败）"
        self.status_label.setText("状态：" + status_text + "  文本：" + self.current_candidate())
        self.status_label.setStyleSheet(
            "color: " + semantic_color(_STATUS_SEMANTIC.get(status, "text_secondary"))
        )
        pick = _normalize_pick(draft.candidate_pick)
        confidence = float(draft.model_confidence_hint or 0.0)
        self.winner_label.setText(f"胜出：候选 {pick}（置信度提示 {confidence:.0%}）")
        self.rule_label.setText("命中条款：" + (draft.cited_rule_code or "未命中条款"))
        refs = "、".join(str(ref) for ref in (draft.source_ref or [])) or "无召回样例"
        self.ref_label.setText("召回样例 ID：" + refs)
        if draft.failure_reason:
            self.error_label.setText("失败原因：" + draft.failure_reason)
            self.error_label.show()
        else:
            self.error_label.clear()
            self.error_label.hide()
        self.loser_edit.setPlainText(self._candidate_texts["B" if winner == "A" else "A"])
        self.loser_toggle.setChecked(False)
        self.detail_toggle.setChecked(False)
        self._set_enabled(True)

    def clear(self) -> None:
        self._draft = None
        self.meta_label.setText(_EMPTY_TEXT)
        self.status_label.setText("状态：—")
        self.status_label.setStyleSheet("")
        self.winner_label.setText("胜出：—")
        self.text_edit.clear()
        self.loser_edit.clear()
        self.rule_label.setText("命中条款：—")
        self.ref_label.setText("召回样例 ID：—")
        self.error_label.clear()
        self.error_label.hide()
        self._candidate_texts = {"A": "", "B": ""}
        self._current = "A"
        self.button_a.setChecked(True)
        self._set_enabled(False)

    # ------------------------------------------------------------------
    # 候选切换
    # ------------------------------------------------------------------
    def show_candidate(self, which: str, emit: bool = True, save_current: bool = True) -> None:
        target = "B" if str(which).upper().startswith("B") else "A"
        if save_current:
            self._candidate_texts[self._current] = self.text_edit.toPlainText()
        self._current = target
        self.text_edit.setPlainText(self._candidate_texts.get(target, ""))
        (self.button_b if target == "B" else self.button_a).setChecked(True)
        self.status_label.setText(self.status_label.text().split("  文本：")[0] + "  文本：" + target)
        if emit:
            self.candidate_changed.emit(target)

    def current_candidate(self) -> str:
        return self._current

    def current_text(self) -> str:
        return self.text_edit.toPlainText()

    def _toggle_loser(self, checked: bool) -> None:
        self.loser_toggle.setText(_LOSE_EXPANDED if checked else _LOSE_COLLAPSED)
        self.loser_edit.setVisible(checked)

    def _toggle_details(self, checked: bool) -> None:
        self.detail_toggle.setText(_DETAILS_EXPANDED if checked else _DETAILS_COLLAPSED)
        self.rule_label.setVisible(checked)
        self.ref_label.setVisible(checked)

    # ------------------------------------------------------------------
    # 三条逐条动作
    # ------------------------------------------------------------------
    def _on_confirm(self) -> None:
        if self._draft is None:
            return
        self._candidate_texts[self._current] = self.current_text()
        self.confirm_requested.emit(
            self._draft.finding_id, self._candidate_texts[self._current], self._current
        )

    def _on_rewrite(self) -> None:
        if self._draft is not None:
            self.rewrite_requested.emit(self._draft.finding_id)

    def _on_skip(self) -> None:
        if self._draft is not None:
            self.skip_requested.emit(self._draft.finding_id)


__all__ = ["DraftEditor"]
