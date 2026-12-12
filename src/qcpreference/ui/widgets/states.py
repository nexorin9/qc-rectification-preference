"""三态组件与破坏性操作的二次确认。"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

_LOADING_TEXT = "正在起草本批：完成后自动回到工作台；可随时切走窗口，已起草结果不会丢失。"
_EMPTY_TEXT = "当前没有可显示的条目。先导入质控系统导出的缺陷清单，再起草本批。"
_ERROR_TEXT = "本条处理失败，尚未回写任何内容。请查看原因后重试或打回重写。"

_STAGE_TEXT = {
    "model_unreachable": "模型不可达：已保留缺陷原文，待模型恢复后可重试本条。",
    "model": "模型不可达：已保留缺陷原文，待模型恢复后可重试本条。",
    "field_missing": "字段缺失：清单行缺少必填字段，已标红且不会回写。",
    "field": "字段缺失：清单行缺少必填字段，已标红且不会回写。",
    "encoding": "编码异常：源文件编码无法识别，请另存为 UTF-8 后重新导入。",
    "qc_unreachable": "质控系统不可达：整批降级为缺项清单，尚未写回任何内容。",
    "qc": "质控系统不可达：整批降级为缺项清单，尚未写回任何内容。",
}


def error_message_for(stage: str = "", reason: str = "") -> str:
    """不同失败阶段给不同文案，且始终说明「没有写回」。"""
    prefix = _STAGE_TEXT.get((stage or "").strip().lower(), _ERROR_TEXT)
    if reason:
        return prefix + " 原因：" + str(reason)
    return prefix


class StateBanner(QFrame):
    """一个可复用的状态条：加载 / 空 / 错误三态，文案均为完整中文句子。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("bannerFrame")
        self._state = "idle"
        self._finding_id: Optional[str] = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)
        self.message_label = QLabel("")
        self.message_label.setWordWrap(True)
        self.message_label.setObjectName("statusWarn")
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.hide()
        self.action_button = QPushButton("重试本条", self)
        self.action_button.hide()
        layout.addWidget(self.message_label, 1)
        layout.addWidget(self.progress)
        layout.addWidget(self.action_button)
        self.retry_requested = self.action_button.clicked
        self.hide()

    def state(self) -> str:
        return self._state

    def finding_id(self) -> Optional[str]:
        return self._finding_id

    def set_loading(self, message: str = _LOADING_TEXT, done: int = 0, total: int = 0) -> None:
        self._state = "loading"
        self._finding_id = None
        self.show()
        self.message_label.setObjectName("statusWarn")
        detail = message if total <= 0 else f"{message}（已完成 {done} / {total}）"
        self.message_label.setText(detail)
        self.message_label.show()
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(done)
        self.progress.show()
        self.action_button.hide()
        self._reapply_style()

    def set_empty(self, message: str = _EMPTY_TEXT, action_text: Optional[str] = None) -> None:
        self._state = "empty"
        self._finding_id = None
        self.show()
        self.message_label.setObjectName("statusWarn")
        self.message_label.setText(message)
        self.message_label.show()
        self.progress.hide()
        self._set_action(action_text)
        self._reapply_style()

    def set_error(
        self,
        message: str,
        finding_id: Optional[str] = None,
        action_text: Optional[str] = "重试本条",
    ) -> None:
        self._state = "error"
        self._finding_id = finding_id
        self.show()
        self.message_label.setObjectName("statusBad")
        self.message_label.setText(message or _ERROR_TEXT)
        self.message_label.show()
        self.progress.hide()
        self._set_action(action_text)
        self._reapply_style()

    def clear(self) -> None:
        self._state = "idle"
        self._finding_id = None
        self.message_label.clear()
        self.action_button.hide()
        self.progress.hide()
        self.hide()

    def _set_action(self, text: Optional[str]) -> None:
        if text:
            self.action_button.setText(text)
            self.action_button.show()
        else:
            self.action_button.hide()

    def _reapply_style(self) -> None:
        # 重新触发 objectName 变化对应的 QSS 规则
        style = self.message_label.styleSheet()
        self.message_label.setStyleSheet("")
        self.message_label.setStyleSheet(style)


class LoadingState(StateBanner):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_loading()


class EmptyState(StateBanner):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_empty()


class ErrorState(StateBanner):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_error(_ERROR_TEXT)


class ConfirmDialog(QDialog):
    """破坏性操作二次确认；文案写清将影响多少条。"""

    confirmed = Signal()
    cancelled = Signal()

    def __init__(
        self,
        parent=None,
        title: str = "请确认",
        message: str = "此操作不可撤销，是否继续？",
        confirm_text: str = "确认",
        cancel_text: str = "取消",
        destructive: bool = True,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(False)
        layout = QVBoxLayout(self)
        self.message = QLabel(message)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        buttons = QDialogButtonBox(self)
        self.confirm_button = QPushButton(confirm_text, self)
        self.confirm_button.setObjectName("dangerButton" if destructive else "primaryButton")
        self.cancel_button = QPushButton(cancel_text, self)
        buttons.addButton(self.confirm_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(self.cancel_button, QDialogButtonBox.ButtonRole.RejectRole)
        self.confirm_button.clicked.connect(self._accept)
        self.cancel_button.clicked.connect(self._reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        self.confirmed.emit()
        self.accept()

    def _reject(self) -> None:
        self.cancelled.emit()
        self.reject()

    @staticmethod
    def ask(parent, title: str, message: str, **kwargs) -> bool:
        dialog = ConfirmDialog(parent, title=title, message=message, **kwargs)
        return dialog.exec() == QDialog.DialogCode.Accepted


__all__ = [
    "StateBanner",
    "LoadingState",
    "EmptyState",
    "ErrorState",
    "ConfirmDialog",
    "error_message_for",
]
