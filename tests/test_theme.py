"""UI①：令牌齐全、语义色可查、QSS 覆盖与 apply_theme 可运行。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qcpreference.ui.theme import (  # noqa: E402
    TOKEN_GROUPS,
    TOKENS,
    apply_theme,
    build_qss,
    semantic_color,
)

REQUIRED_SEMANTIC = {
    "bg_page",
    "surface",
    "text",
    "text_secondary",
    "border",
    "primary",
    "danger",
    "warning",
    "success",
    "info",
    "focus",
    "selected",
    "hover",
    "on_primary",
}


def test_token_groups_complete():
    for mode in ("light", "dark"):
        assert set(TOKENS[mode]) == set(TOKEN_GROUPS)
        assert REQUIRED_SEMANTIC <= set(TOKENS[mode]["semantic"])
        assert {"1", "2", "3", "4", "6", "8"} <= set(TOKENS[mode]["space"])
        assert {"sm", "md", "lg", "pill"} <= set(TOKENS[mode]["radius"])
        assert {"hairline", "focus"} <= set(TOKENS[mode]["border"])
        assert {"1", "2", "3", "4"} <= set(TOKENS[mode]["duration"])
        assert {"size_xs", "size_base", "size_lg", "family_mono"} <= set(
            TOKENS[mode]["font"]
        )


def test_semantic_color_light_dark_and_unknown():
    assert semantic_color("danger") == TOKENS["light"]["semantic"]["danger"]
    assert semantic_color("danger", dark=True) != semantic_color("danger")
    assert semantic_color("不存在的语义") == ""


def test_qss_covers_widgets_and_states():
    qss = build_qss()
    selectors = [
        "QPushButton",
        "QLineEdit",
        "QTextEdit",
        "QComboBox",
        "QTableView",
        "QHeaderView",
        "QTabWidget",
        "QTabBar",
        "QScrollBar",
        "QToolTip",
        "QCheckBox",
        "QProgressBar",
        "QFrame",
        "QLabel",
        "QGroupBox",
        "QMenu",
        "QSplitter",
    ]
    assert len(selectors) >= 13
    for selector in selectors:
        assert selector in qss, selector
    for state in (":hover", ":pressed", ":disabled", ":focus"):
        assert state in qss, state
    assert "tabular-nums" in qss


def test_apply_theme_on_qapplication(qapp):
    apply_theme(qapp)
    assert qapp.styleSheet()
    apply_theme(qapp, dark=True)
    assert qapp.styleSheet() != ""
