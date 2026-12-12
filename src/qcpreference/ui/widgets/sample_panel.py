"""样例池面板：成对 / 二元条数、最近来源、打开样例池入口。"""
from __future__ import annotations

from typing import Any, Dict

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

_EMPTY_TEXT = "样例池尚无条目，确认本批意见或粘贴批注后会自动入池。"


class SamplePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("samplePanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.pair_label = QLabel("成对样例：0 条", self)
        self.binary_label = QLabel("二元样例：0 条", self)
        self.source_label = QLabel("最近来源：—", self)
        self.source_label.setObjectName("secondaryLabel")
        self.source_label.setWordWrap(True)
        self.empty_label = QLabel(_EMPTY_TEXT, self)
        self.empty_label.setObjectName("emptyLabel")
        self.empty_label.setWordWrap(True)
        self.open_button = QPushButton("打开样例池", self)
        self.open_button.clicked.connect(self.open_pool_requested.emit)
        layout.addWidget(self.pair_label)
        layout.addWidget(self.binary_label)
        layout.addWidget(self.source_label)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.open_button)
        layout.addStretch(1)

    open_pool_requested = Signal()

    def set_stats(self, stats: Dict[str, Any]) -> None:
        stats = stats or {}
        paired = int(stats.get("paired_count", 0) or 0)
        binary = int(stats.get("binary_count", 0) or 0)
        source = str(stats.get("recent_source") or "—")
        self.pair_label.setText(f"成对样例：{paired} 条")
        self.binary_label.setText(f"二元样例：{binary} 条")
        self.source_label.setText("最近来源：" + source)
        self.empty_label.setVisible(paired + binary == 0)

    def empty_text(self) -> str:
        return self.empty_label.text()


__all__ = ["SamplePanel"]
