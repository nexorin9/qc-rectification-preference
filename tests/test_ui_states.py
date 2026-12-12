"""UI⑥：加载 / 空 / 错三态文案不同、二次确认、重试只重跑该条。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qcpreference.config import Config  # noqa: E402
from qcpreference.models import DraftRecord, Finding  # noqa: E402
from qcpreference.ui.main_window import MainWindow  # noqa: E402
from qcpreference.ui.widgets.states import (  # noqa: E402
    ConfirmDialog,
    ErrorState,
    LoadingState,
    StateBanner,
    error_message_for,
)


def test_three_states_have_distinct_text(qtbot):
    banner = StateBanner()
    qtbot.addWidget(banner)
    banner.set_loading(done=2, total=6)
    loading_text = banner.message_label.text()
    assert banner.state() == "loading" and "已完成 2 / 6" in loading_text
    assert not banner.progress.isHidden()
    banner.set_empty("当前没有条目，请先导入清单。", action_text="导入清单")
    empty_text = banner.message_label.text()
    assert banner.state() == "empty" and banner.action_button.text() == "导入清单"
    banner.set_error("模型不可达，本条尚未回写。", "F1")
    error_text = banner.message_label.text()
    assert banner.state() == "error" and banner.finding_id() == "F1"
    assert "尚未回写" in error_text
    assert len({loading_text, empty_text, error_text}) == 3
    for text in (loading_text, empty_text, error_text):
        assert text.strip()
    assert LoadingState().state() == "loading"
    assert ErrorState().state() == "error"


def test_error_messages_differ_by_stage():
    model = error_message_for("model_unreachable", "超时")
    field = error_message_for("field_missing", "缺列")
    encoding = error_message_for("encoding", "GBK")
    assert len({model, field, encoding}) == 3
    assert "超时" in model and "缺列" in field and "GBK" in encoding


def test_confirm_dialog_cancel_does_not_execute(qtbot):
    dialog = ConfirmDialog(title="确认回写", message="将回写 2 条，不可撤销。")
    qtbot.addWidget(dialog)
    dialog.show()
    executed = []
    dialog.confirmed.connect(lambda: executed.append("confirm"))
    dialog.cancel_button.click()
    assert executed == []
    assert dialog.result() == dialog.DialogCode.Rejected
    dialog.confirm_button.click()
    assert executed == ["confirm"]


def test_retry_only_targets_failed_item(qtbot):
    window = MainWindow(
        config=Config(qc_base_url="http://qc.invalid", qc_api_token="token")
    )
    qtbot.addWidget(window)
    window.set_findings(
        [
            Finding(finding_id="F1", dept_code="D1", defect_type="病历"),
            Finding(finding_id="F2", dept_code="D1", defect_type="用药"),
        ]
    )
    window.set_drafts(
        [
            DraftRecord(finding_id="F1", status="failed", failure_stage="model"),
            DraftRecord(finding_id="F2", status="drafted"),
        ]
    )
    retried = []
    window.callbacks["retry_item"] = lambda finding_id: retried.append(finding_id)
    window.show_error("模型不可达，本条尚未回写。", "F1")
    assert window.state_banner.finding_id() == "F1"
    window.state_banner.action_button.click()
    assert retried == ["F1"]


def test_loading_keeps_interface_interactive(qtbot):
    window = MainWindow(
        config=Config(qc_base_url="http://qc.invalid", qc_api_token="token")
    )
    qtbot.addWidget(window)
    window.set_loading(True)
    assert window.finding_view.isEnabled()
    assert window.draft_editor.isEnabled()
    assert not window.draft_button.isEnabled()
    window.set_loading(False)
    assert window.draft_button.isEnabled()
