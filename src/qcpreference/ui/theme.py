"""界面令牌与 QSS 生成（UI①）。

硬约束：色值只允许出现在该文件。其余界面文件必须通过 ``semantic_color``
或 ``TOKENS`` 取色。QSS 由令牌表渲染，不散落硬编码颜色。
"""
from __future__ import annotations

from string import Template
from typing import Any, Dict

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette

# ---------------------------------------------------------------------------
# 色板：色值只在此处定义一次
# ---------------------------------------------------------------------------
_LIGHT_PALETTE: Dict[str, str] = {
    "bg_page": "#F7F8FA",
    "bg_card": "#FFFFFF",
    "bg_subtle": "#EEF2F6",
    "text": "#1A1F24",
    "text_secondary": "#5B6670",
    "text_placeholder": "#98A2AC",
    "border": "#DCE2E8",
    "primary": "#1F6FEB",
    "primary_hover": "#1859C4",
    "primary_pressed": "#124394",
    "primary_disabled": "#A9C2EB",
    "on_primary": "#FFFFFF",
    "danger": "#C53030",
    "danger_hover": "#A52424",
    "warning": "#B7791F",
    "success": "#2F855A",
    "info": "#175CD3",
    "focus": "#1F6FEB",
    "hover": "#EDF3FB",
    "selected": "#DDEAFF",
    "shadow": "#D8DEE5",
}

_DARK_PALETTE: Dict[str, str] = {
    "bg_page": "#151A20",
    "bg_card": "#1E252D",
    "bg_subtle": "#27303A",
    "text": "#E8EDF2",
    "text_secondary": "#A6B2BE",
    "text_placeholder": "#6E7B87",
    "border": "#37424E",
    "primary": "#5B9CF8",
    "primary_hover": "#74AEFF",
    "primary_pressed": "#4A86DC",
    "primary_disabled": "#3B506B",
    "on_primary": "#101820",
    "danger": "#F07575",
    "danger_hover": "#FF8E8E",
    "warning": "#E2A94B",
    "success": "#5CC79A",
    "info": "#7FB0FF",
    "focus": "#7FB0FF",
    "hover": "#2B3540",
    "selected": "#2C4A72",
    "shadow": "#0B0F14",
}


def _semantic(p: Dict[str, str]) -> Dict[str, str]:
    """把色板映射为语义名；同一语义在深浅色下可指向不同色值。"""
    return {
        "bg_page": p["bg_page"],
        "bg_card": p["bg_card"],
        "surface": p["bg_card"],
        "bg_subtle": p["bg_subtle"],
        "text": p["text"],
        "text_secondary": p["text_secondary"],
        "text_placeholder": p["text_placeholder"],
        "border": p["border"],
        "primary": p["primary"],
        "primary_hover": p["primary_hover"],
        "primary_pressed": p["primary_pressed"],
        "primary_disabled": p["primary_disabled"],
        "on_primary": p["on_primary"],
        "danger": p["danger"],
        "danger_hover": p["danger_hover"],
        "warning": p["warning"],
        "success": p["success"],
        "info": p["info"],
        "focus": p["focus"],
        "hover": p["hover"],
        "selected": p["selected"],
        "shadow": p["shadow"],
        # 状态语义：状态必须同时有文字，颜色只是辅助
        "status_confirmed": p["success"],
        "status_drafted": p["info"],
        "status_pending": p["warning"],
        "status_failed": p["danger"],
        "status_rejected": p["danger"],
        "status_skipped": p["text_secondary"],
    }


_FONT: Dict[str, str] = {
    "family_sans": '"Microsoft YaHei", "PingFang SC", "Source Han Sans SC", sans-serif',
    "family_mono": 'Consolas, "SF Mono", Menlo, monospace',
    "size_xs": "12px",
    "size_sm": "13px",
    "size_base": "14px",
    "size_lg": "16px",
    "size_xl": "20px",
    "size_2xl": "26px",
    "weight_regular": "400",
    "weight_medium": "500",
    "weight_semibold": "600",
}

_SPACE: Dict[str, str] = {
    "1": "4px",
    "2": "8px",
    "3": "12px",
    "4": "16px",
    "5": "20px",
    "6": "24px",
    "8": "32px",
    "10": "40px",
}

_RADIUS: Dict[str, str] = {"sm": "4px", "md": "6px", "lg": "8px", "pill": "999px"}

_BORDER: Dict[str, str] = {"hairline": "1px", "focus": "2px"}

_DURATION: Dict[str, str] = {
    "1": "120ms",
    "2": "180ms",
    "3": "240ms",
    "4": "320ms",
}

TOKENS: Dict[str, Dict[str, Dict[str, str]]] = {
    "light": {
        "palette": dict(_LIGHT_PALETTE),
        "semantic": _semantic(_LIGHT_PALETTE),
        "font": dict(_FONT),
        "space": dict(_SPACE),
        "radius": dict(_RADIUS),
        "border": dict(_BORDER),
        "duration": dict(_DURATION),
    },
    "dark": {
        "palette": dict(_DARK_PALETTE),
        "semantic": _semantic(_DARK_PALETTE),
        "font": dict(_FONT),
        "space": dict(_SPACE),
        "radius": dict(_RADIUS),
        "border": dict(_BORDER),
        "duration": dict(_DURATION),
    },
}

TOKEN_GROUPS = ("palette", "semantic", "font", "space", "radius", "border", "duration")


def semantic_color(name: str, dark: bool = False) -> str:
    """按语义名取色；未知名称返回空串，避免界面层出现裸色值。"""
    mode = "dark" if dark else "light"
    group = TOKENS[mode]
    return group["semantic"].get(name, group["palette"].get(name, ""))


def _flat(mode: str) -> Dict[str, str]:
    group = TOKENS[mode]
    values: Dict[str, str] = {}
    for key, value in group["semantic"].items():
        values["color_" + key] = value
    for key, value in group["font"].items():
        values["font_" + key] = value
    for key, value in group["space"].items():
        values["space_" + key.replace("-", "_")] = value
    for key, value in group["radius"].items():
        values["radius_" + key] = value
    for key, value in group["border"].items():
        values["border_" + key] = value
    for key, value in group["duration"].items():
        values["dur_" + key] = value
    return values


# ---------------------------------------------------------------------------
# QSS 模板：覆盖 20+ 类控件，含 hover / pressed / disabled / focus 状态
# ---------------------------------------------------------------------------
_QSS_TEMPLATE = Template(
    """
QWidget {
    background: $color_bg_page;
    color: $color_text;
    font-family: $font_family_sans;
    font-size: $font_size_base;
    selection-background-color: $color_selected;
    selection-color: $color_text;
}
QMainWindow, QDialog { background: $color_bg_page; }
QFrame { background: $color_surface; border: $border_hairline solid $color_border; border-radius: $radius_md; }
QFrame#headerFrame, QFrame#toolbarFrame { background: $color_surface; border-radius: $radius_md; padding: $space_2; }
QFrame#bannerFrame { background: $color_bg_subtle; border-radius: $radius_sm; }
QLabel { color: $color_text; padding: $space_1; }
QLabel#hintLabel, QLabel#secondaryLabel, QLabel#metaLabel { color: $color_text_secondary; font-size: $font_size_xs; }
QLabel#statusOk { color: $color_success; font-weight: $font_weight_medium; }
QLabel#statusWarn { color: $color_warning; font-weight: $font_weight_medium; }
QLabel#statusBad { color: $color_danger; font-weight: $font_weight_medium; }
QLabel#emptyLabel { color: $color_text_secondary; font-size: $font_size_sm; }

QPushButton {
    background: $color_bg_card;
    color: $color_text;
    border: $border_hairline solid $color_border;
    border-radius: $radius_md;
    padding: $space_2 $space_3;
    min-height: 20px;
    font-size: $font_size_base;
}
QPushButton:hover { background: $color_hover; border-color: $color_primary; }
QPushButton:pressed { background: $color_selected; padding-top: $space_3; padding-bottom: $space_1; }
QPushButton:disabled { color: $color_text_placeholder; background: $color_bg_subtle; border-color: $color_border; }
QPushButton:focus, QPushButton:focus-visible { border: $border_focus solid $color_focus; }
QPushButton#primaryButton { background: $color_primary; color: $color_on_primary; border-color: $color_primary; font-weight: $font_weight_medium; }
QPushButton#primaryButton:hover { background: $color_primary_hover; border-color: $color_primary_hover; }
QPushButton#primaryButton:pressed { background: $color_primary_pressed; padding-top: $space_3; padding-bottom: $space_1; }
QPushButton#primaryButton:disabled { background: $color_primary_disabled; color: $color_on_primary; border-color: $color_primary_disabled; }
QPushButton#primaryButton:focus, QPushButton#primaryButton:focus-visible { border: $border_focus solid $color_focus; }
QPushButton#dangerButton { color: $color_danger; border-color: $color_danger; }
QPushButton#dangerButton:hover { background: $color_danger_hover; color: $color_on_primary; }
QPushButton#dangerButton:pressed { background: $color_danger; color: $color_on_primary; }
QPushButton#dangerButton:disabled { color: $color_text_placeholder; border-color: $color_border; }
QPushButton#dangerButton:focus { border: $border_focus solid $color_focus; }
QPushButton:checkable:checked { background: $color_selected; border-color: $color_primary; color: $color_primary; }

QLineEdit {
    background: $color_bg_card;
    color: $color_text;
    border: $border_hairline solid $color_border;
    border-radius: $radius_sm;
    padding: $space_1 $space_2;
    min-height: 20px;
}
QLineEdit:hover { border-color: $color_primary; }
QLineEdit:focus { border: $border_focus solid $color_focus; background: $color_bg_card; }
QLineEdit:disabled { color: $color_text_placeholder; background: $color_bg_subtle; }
QLineEdit[readOnly="true"] { background: $color_bg_subtle; color: $color_text_secondary; }

QTextEdit, QPlainTextEdit {
    background: $color_bg_card;
    color: $color_text;
    border: $border_hairline solid $color_border;
    border-radius: $radius_sm;
    padding: $space_2;
    line-height: 150%;
}
QTextEdit:hover, QPlainTextEdit:hover { border-color: $color_primary; }
QTextEdit:focus, QPlainTextEdit:focus { border: $border_focus solid $color_focus; }
QTextEdit:disabled, QPlainTextEdit:disabled { background: $color_bg_subtle; color: $color_text_placeholder; }

QComboBox {
    background: $color_bg_card;
    color: $color_text;
    border: $border_hairline solid $color_border;
    border-radius: $radius_sm;
    padding: $space_1 $space_2;
    min-height: 20px;
}
QComboBox:hover { border-color: $color_primary; background: $color_hover; }
QComboBox:pressed { background: $color_selected; }
QComboBox:focus { border: $border_focus solid $color_focus; }
QComboBox:disabled { color: $color_text_placeholder; background: $color_bg_subtle; }
QComboBox QAbstractItemView { background: $color_bg_card; color: $color_text; border: $border_hairline solid $color_border; selection-background-color: $color_selected; }

QTableView, QListView, QTreeView {
    background: $color_bg_card;
    color: $color_text;
    border: $border_hairline solid $color_border;
    border-radius: $radius_sm;
    gridline-color: $color_border;
    alternate-background-color: $color_bg_subtle;
    selection-background-color: $color_selected;
    selection-color: $color_text;
    font-variant-numeric: tabular-nums;
}
QTableView:hover, QListView:hover, QTreeView:hover { border-color: $color_primary; }
QTableView:focus, QListView:focus, QTreeView:focus { border: $border_focus solid $color_focus; }
QTableView::item:hover { background: $color_hover; }
QTableView::item:selected { background: $color_selected; color: $color_text; }
QHeaderView { background: $color_bg_subtle; color: $color_text_secondary; border: 0; }
QHeaderView::section {
    background: $color_bg_subtle;
    color: $color_text_secondary;
    border: 0;
    border-bottom: $border_hairline solid $color_border;
    padding: $space_2;
    font-size: $font_size_xs;
    font-weight: $font_weight_medium;
}
QHeaderView::section:hover { background: $color_hover; color: $color_text; }
QHeaderView::section:pressed { background: $color_selected; }

QTabWidget { background: $color_bg_page; }
QTabWidget::pane { border: $border_hairline solid $color_border; border-radius: $radius_sm; background: $color_bg_card; }
QTabBar { background: $color_bg_page; }
QTabBar::tab {
    background: $color_bg_subtle;
    color: $color_text_secondary;
    border: $border_hairline solid $color_border;
    padding: $space_2 $space_3;
    border-top-left-radius: $radius_sm;
    border-top-right-radius: $radius_sm;
}
QTabBar::tab:hover { background: $color_hover; color: $color_text; }
QTabBar::tab:selected { background: $color_bg_card; color: $color_primary; border-bottom-color: $color_bg_card; }
QTabBar::tab:disabled { color: $color_text_placeholder; }
QTabBar::tab:focus { border: $border_focus solid $color_focus; }

QScrollBar:vertical { background: $color_bg_page; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $color_border; border-radius: $radius_pill; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: $color_text_placeholder; }
QScrollBar::handle:vertical:pressed { background: $color_primary; }
QScrollBar:horizontal { background: $color_bg_page; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: $color_border; border-radius: $radius_pill; min-width: 24px; }
QScrollBar::handle:horizontal:hover { background: $color_text_placeholder; }
QScrollBar::add-line, QScrollBar::sub-line { background: transparent; border: 0; }
QScrollBar:focus { border: $border_focus solid $color_focus; }

QToolTip {
    background: $color_bg_card;
    color: $color_text;
    border: $border_hairline solid $color_border;
    border-radius: $radius_sm;
    padding: $space_1 $space_2;
    font-size: $font_size_xs;
}

QCheckBox { color: $color_text; spacing: $space_2; }
QCheckBox::indicator { width: 14px; height: 14px; border: $border_hairline solid $color_border; border-radius: $radius_sm; background: $color_bg_card; }
QCheckBox::indicator:hover { border-color: $color_primary; background: $color_hover; }
QCheckBox::indicator:pressed { background: $color_selected; }
QCheckBox::indicator:checked { background: $color_primary; border-color: $color_primary; }
QCheckBox::indicator:disabled { background: $color_bg_subtle; border-color: $color_border; }
QCheckBox:focus { border: $border_focus solid $color_focus; }

QRadioButton { color: $color_text; spacing: $space_2; }
QRadioButton:hover { color: $color_primary; }
QRadioButton:disabled { color: $color_text_placeholder; }
QRadioButton:focus { border: $border_focus solid $color_focus; }

QProgressBar {
    background: $color_bg_subtle;
    border: $border_hairline solid $color_border;
    border-radius: $radius_sm;
    height: 8px;
    text-align: center;
    color: $color_text_secondary;
    font-size: $font_size_xs;
}
QProgressBar::chunk { background: $color_primary; border-radius: $radius_sm; }
QProgressBar:disabled { background: $color_bg_subtle; }

QGroupBox { border: $border_hairline solid $color_border; border-radius: $radius_sm; margin-top: $space_3; padding: $space_3; }
QGroupBox::title { color: $color_text_secondary; subcontrol-origin: margin; left: $space_2; }
QGroupBox:focus { border: $border_focus solid $color_focus; }

QSplitter { background: $color_bg_page; }
QSplitter::handle { background: $color_border; }
QSplitter::handle:hover { background: $color_primary; }

QToolButton { background: $color_bg_card; color: $color_text; border: $border_hairline solid $color_border; border-radius: $radius_sm; padding: $space_1; }
QToolButton:hover { background: $color_hover; }
QToolButton:pressed { background: $color_selected; }
QToolButton:disabled { color: $color_text_placeholder; }
QToolButton:focus { border: $border_focus solid $color_focus; }

QMenu { background: $color_bg_card; color: $color_text; border: $border_hairline solid $color_border; }
QMenu::item { padding: $space_2 $space_3; }
QMenu::item:selected { background: $color_selected; }
QMenu::item:disabled { color: $color_text_placeholder; }

QStatusBar { background: $color_surface; color: $color_text_secondary; }
QStatusBar QLabel { color: $color_text_secondary; font-size: $font_size_xs; }
"""
)


def build_qss(dark: bool = False) -> str:
    """根据令牌表生成完整 QSS。"""
    mode = "dark" if dark else "light"
    return _QSS_TEMPLATE.substitute(_flat(mode))


def apply_theme(app: Any, dark: bool = False) -> None:
    """一次性套用 QSS 与 QPalette；app 可为 QApplication 实例。"""
    if app is None:
        return
    mode = "dark" if dark else "light"
    app.setStyleSheet(build_qss(dark))
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(semantic_color("bg_page", dark)))
    palette.setColor(QPalette.ColorRole.Base, QColor(semantic_color("surface", dark)))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(semantic_color("bg_subtle", dark)))
    palette.setColor(QPalette.ColorRole.Text, QColor(semantic_color("text", dark)))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(semantic_color("text_placeholder", dark)))
    palette.setColor(QPalette.ColorRole.Button, QColor(semantic_color("surface", dark)))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(semantic_color("text", dark)))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(semantic_color("selected", dark)))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(semantic_color("text", dark)))
    palette.setColor(QPalette.ColorRole.Link, QColor(semantic_color("info", dark)))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(semantic_color("surface", dark)))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(semantic_color("text", dark)))
    app.setPalette(palette)
    app.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)


__all__ = ["TOKENS", "TOKEN_GROUPS", "semantic_color", "build_qss", "apply_theme"]
