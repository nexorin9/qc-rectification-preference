"""托盘常驻与主任批注粘注入口（UI⑤）。

入池只走注入的 ``note_sink`` 回调，不在此另写一套入池逻辑。PHI 命中时
对话框就地报错并拒绝提交，绝不静默入库。托盘不可用时降级为独立 QDialog。
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from qcpreference.models import Finding
from qcpreference.phi import contains_phi, phi_hint
from qcpreference.ui.theme import semantic_color

VERDICT_ACCEPT = "认可"
VERDICT_REJECT = "退回"

_EMPTY_COMMENT = "批注内容不能为空，请粘贴主任的原话后再提交。"
_NO_SINK = "未配置入池回调，批注未提交。"


def _default_sink(
    comment: str,
    verdict: str,
    finding_id: Optional[str],
    dept_code: Optional[str],
    defect_type: Optional[str],
) -> Tuple[bool, str]:
    return False, _NO_SINK


class NoteDialog(QDialog):
    """粘一条主任批注：选缺陷 + 文本 + 认可/退回 + 可选科室/类型。"""

    submitted = Signal(str, str)

    def __init__(
        self,
        note_sink: Optional[Callable[..., Tuple[bool, str]]] = None,
        findings: Optional[List[Finding]] = None,
        current_finding_id: Optional[str] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("粘一条主任批注")
        self.note_sink = note_sink or _default_sink
        self.findings = list(findings or [])
        self._build_ui(current_finding_id)

    def _build_ui(self, current_finding_id: Optional[str]) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        intro = QLabel(
            "从微信 / 邮件复制一句批注，选择对应缺陷后提交；命中患者标识将被就地拒绝。"
        )
        intro.setWordWrap(True)
        intro.setObjectName("secondaryLabel")
        layout.addWidget(intro)

        self.finding_combo = QComboBox(self)
        self.finding_combo.addItem("不绑定具体缺陷（仅填科室 / 类型）", "")
        for finding in self.findings:
            label = f"{finding.finding_id} · {finding.defect_type or '未填类型'}"
            self.finding_combo.addItem(label, finding.finding_id)
        if current_finding_id:
            index = self.finding_combo.findData(current_finding_id)
            if index >= 0:
                self.finding_combo.setCurrentIndex(index)
        layout.addWidget(QLabel("对应缺陷：", self))
        layout.addWidget(self.finding_combo)

        row = QHBoxLayout()
        self.dept_edit = QLineEdit(self)
        self.dept_edit.setPlaceholderText("可选：科室编码")
        self.type_edit = QLineEdit(self)
        self.type_edit.setPlaceholderText("可选：缺陷类型")
        row.addWidget(self.dept_edit)
        row.addWidget(self.type_edit)
        layout.addLayout(row)

        self.verdict_combo = QComboBox(self)
        self.verdict_combo.addItem(VERDICT_ACCEPT, VERDICT_ACCEPT)
        self.verdict_combo.addItem(VERDICT_REJECT, VERDICT_REJECT)
        layout.addWidget(QLabel("标注结论：", self))
        layout.addWidget(self.verdict_combo)

        self.comment_edit = QTextEdit(self)
        self.comment_edit.setPlaceholderText("粘贴主任批注原文，例如：这条整改意见太软，要写清复查节点。")
        layout.addWidget(QLabel("批注文字：", self))
        layout.addWidget(self.comment_edit, 1)

        self.error_label = QLabel("", self)
        self.error_label.setObjectName("statusBad")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        self.submit_button = QPushButton("提交入池", self)
        self.submit_button.setObjectName("primaryButton")
        self.cancel_button = QPushButton("取消", self)
        self.submit_button.clicked.connect(self.submit)
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.submit_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)

    # ------------------------------------------------------------------
    # 提交
    # ------------------------------------------------------------------
    def _fail(self, message: str) -> bool:
        self.error_label.setText(message)
        self.error_label.show()
        return False

    def submit(self) -> bool:
        comment = self.comment_edit.toPlainText().strip()
        if not comment:
            return self._fail(_EMPTY_COMMENT)
        if contains_phi(comment):
            return self._fail(phi_hint(comment))
        finding_id = str(self.finding_combo.currentData() or "") or None
        dept_code = self.dept_edit.text().strip() or None
        defect_type = self.type_edit.text().strip() or None
        if finding_id and (not dept_code or not defect_type):
            for finding in self.findings:
                if finding.finding_id == finding_id:
                    dept_code = dept_code or finding.dept_code or None
                    defect_type = defect_type or finding.defect_type or None
                    break
        verdict = str(self.verdict_combo.currentData() or VERDICT_ACCEPT)
        try:
            ok, detail = self.note_sink(comment, verdict, finding_id, dept_code, defect_type)
        except Exception as exc:  # 入池失败要就地可见，不静默吞掉
            return self._fail("入池失败：" + str(exc))
        if not ok:
            return self._fail("入池失败：" + str(detail))
        self.error_label.hide()
        self.submitted.emit(comment, verdict)
        self.accept()
        return True


class TrayController(QObject):
    """托盘控制器；系统托盘不可用时暴露等价的独立小窗口。"""

    open_main_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        app: Optional[QApplication] = None,
        note_sink: Optional[Callable[..., Tuple[bool, str]]] = None,
        findings: Optional[List[Finding]] = None,
        pending_count: int = 0,
        callbacks: Optional[Dict[str, Callable[..., Any]]] = None,
        force_fallback: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.app = app or QApplication.instance()
        self.note_sink = note_sink or _default_sink
        self.findings = list(findings or [])
        self.callbacks: Dict[str, Callable[..., Any]] = dict(callbacks or {})
        self.pending_count = int(pending_count)
        self.main_window: Optional[QWidget] = None
        self.note_dialog: Optional[NoteDialog] = None
        self._menu = QMenu()
        self._build_menu()
        self.tray_icon: Optional[QSystemTrayIcon] = None
        self.fallback_window: Optional[QDialog] = None
        self.is_fallback = bool(
            force_fallback or not QSystemTrayIcon.isSystemTrayAvailable()
        )
        if self.is_fallback:
            self._build_fallback()
        else:
            self._build_tray()

    def _build_menu(self) -> None:
        self.open_action = QAction("打开主窗口", self._menu)
        self.note_action = QAction("粘一条主任批注", self._menu)
        self.pending_action = QAction(f"未完成批次数：{self.pending_count}", self._menu)
        self.pending_action.setEnabled(False)
        self.quit_action = QAction("退出", self._menu)
        self.open_action.triggered.connect(self.open_main_window)
        self.note_action.triggered.connect(self.open_note_dialog)
        self.quit_action.triggered.connect(self.quit)
        self._menu.addActions(
            [self.open_action, self.note_action, self.pending_action, self.quit_action]
        )

    def _build_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(QIcon(), self)
        self.tray_icon.setContextMenu(self._menu)
        self.tray_icon.setToolTip("病历质控整改意见择优系统：主任批注粘注入口")
        self.tray_icon.show()

    def _build_fallback(self) -> None:
        dialog = QDialog()
        dialog.setWindowTitle("质控偏好入口（托盘不可用）")
        layout = QVBoxLayout(dialog)
        label = QLabel("系统托盘不可用，已启用独立小窗口入口；功能与托盘菜单一致。")
        label.setWordWrap(True)
        label.setObjectName("statusWarn")
        layout.addWidget(label)
        self.fallback_open_button = QPushButton("打开主窗口", dialog)
        self.fallback_note_button = QPushButton("粘一条主任批注", dialog)
        self.fallback_pending_label = QLabel(f"未完成批次数：{self.pending_count}", dialog)
        self.fallback_quit_button = QPushButton("退出", dialog)
        self.fallback_open_button.clicked.connect(self.open_main_window)
        self.fallback_note_button.clicked.connect(self.open_note_dialog)
        self.fallback_quit_button.clicked.connect(self.quit)
        layout.addWidget(self.fallback_open_button)
        layout.addWidget(self.fallback_note_button)
        layout.addWidget(self.fallback_pending_label)
        layout.addWidget(self.fallback_quit_button)
        self.fallback_window = dialog

    # ------------------------------------------------------------------
    # 公共接口
    # ------------------------------------------------------------------
    def menu_actions(self) -> List[QAction]:
        return list(self._menu.actions())

    def menu_labels(self) -> List[str]:
        return [action.text() for action in self.menu_actions()]

    def set_findings(self, findings: List[Finding]) -> None:
        self.findings = list(findings or [])

    def set_pending_count(self, count: int) -> None:
        self.pending_count = int(count)
        self.pending_action.setText(f"未完成批次数：{self.pending_count}")
        if self.fallback_window is not None:
            self.fallback_pending_label.setText(f"未完成批次数：{self.pending_count}")

    def attach_main_window(self, window: QWidget) -> None:
        self.main_window = window

    def create_note_dialog(self, current_finding_id: Optional[str] = None) -> NoteDialog:
        return NoteDialog(
            note_sink=self.note_sink,
            findings=self.findings,
            current_finding_id=current_finding_id,
        )

    def open_note_dialog(self, checked: bool = False) -> NoteDialog:
        finding_id = None
        if self.main_window is not None:
            getter = getattr(self.main_window, "selected_finding_id", None)
            if callable(getter):
                finding_id = getter()
        self.note_dialog = self.create_note_dialog(finding_id)
        self.note_dialog.show()
        return self.note_dialog

    def open_main_window(self, checked: bool = False) -> None:
        self.open_main_requested.emit()
        callback = self.callbacks.get("open_main_window")
        if callback is not None:
            callback()
        if self.main_window is not None:
            self.main_window.show()
            self.main_window.raise_()

    def show_fallback(self) -> Optional[QDialog]:
        if self.fallback_window is not None:
            self.fallback_window.show()
            self.fallback_window.raise_()
        return self.fallback_window

    def quit(self, checked: bool = False) -> None:
        self.quit_requested.emit()
        callback = self.callbacks.get("quit")
        if callback is not None:
            callback()
        elif self.app is not None:
            self.app.quit()

    def error_color(self) -> str:
        """供外部统一取错误语义色，避免界面层出现裸色值。"""
        return semantic_color("danger")


__all__ = ["NoteDialog", "TrayController", "VERDICT_ACCEPT", "VERDICT_REJECT"]
