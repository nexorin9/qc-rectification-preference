"""逐条工作面组件：缺陷表、草稿编辑、优先序、样例池与三态。"""
from __future__ import annotations

from .finding_table import COLUMN_WIDTHS, FindingTableModel, FindingTableView
from .draft_editor import DraftEditor
from .priority_panel import PriorityPanel, PriorityTableModel
from .sample_panel import SamplePanel
from .states import (
    ConfirmDialog,
    EmptyState,
    ErrorState,
    LoadingState,
    StateBanner,
    error_message_for,
)

__all__ = [
    "COLUMN_WIDTHS",
    "FindingTableModel",
    "FindingTableView",
    "DraftEditor",
    "PriorityPanel",
    "PriorityTableModel",
    "SamplePanel",
    "ConfirmDialog",
    "EmptyState",
    "ErrorState",
    "LoadingState",
    "StateBanner",
    "error_message_for",
]
