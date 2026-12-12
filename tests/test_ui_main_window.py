"""UI②：三栏顺序、页头四信息位、未连接禁用回写、公开方法可调用。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qcpreference.config import Config  # noqa: E402
from qcpreference.models import DraftRecord, Finding  # noqa: E402
from qcpreference.ui.main_window import MainWindow  # noqa: E402


def connected_config():
    return Config(qc_base_url="http://qc.invalid", qc_api_token="token")


def disconnected_config():
    return Config(qc_base_url="", qc_api_token="")


def test_three_columns_order_and_sizes(qtbot):
    window = MainWindow(config=connected_config())
    qtbot.addWidget(window)
    window.show()
    assert window.splitter.count() == 3
    assert window.splitter.widget(0) is window.finding_view
    assert window.splitter.widget(1) is window.draft_editor
    assert window.splitter.widget(2) is window.priority_panel.parentWidget()
    assert window.finding_view.minimumWidth() > 0
    assert window.draft_editor.minimumWidth() > 0
    assert window.splitter.widget(2).minimumWidth() > 0
    assert window.width() == 1440 and window.height() == 900


def test_header_four_info_slots(qtbot):
    window = MainWindow(config=connected_config())
    qtbot.addWidget(window)
    labels = window.header_labels()
    assert len(labels) == 4
    texts = [label.text() for label in labels]
    assert texts[0].startswith("批次标识")
    assert texts[1].startswith("条目计数")
    assert texts[2].startswith("质控系统")
    assert texts[3].startswith("模型")
    assert all(label.isVisible() or label.parent() is not None for label in labels)


def test_disconnected_disables_writeback_and_shows_hint(qtbot):
    window = MainWindow(config=disconnected_config())
    qtbot.addWidget(window)
    window.show()
    assert "未连接" in window.qc_status_label.text()
    assert not window.writeback_button.isEnabled()
    assert window.config_hint_label.isVisible()
    assert "QC_BASE_URL" in window.config_hint_label.text()


def test_connected_enables_writeback(qtbot):
    window = MainWindow(config=connected_config())
    qtbot.addWidget(window)
    assert "已连接" in window.qc_status_label.text()
    assert window.writeback_button.isEnabled()


def test_public_setters_and_states(qtbot):
    window = MainWindow(config=connected_config())
    qtbot.addWidget(window)
    findings = [
        Finding(finding_id="F1", dept_code="D1", defect_type="病历", defect_desc="描述1", iso_week="W46"),
        Finding(finding_id="F2", dept_code="D2", defect_type="用药", defect_desc="描述2", iso_week="W46"),
    ]
    drafts = [
        DraftRecord(finding_id="F1", dept_code="D1", defect_type="病历", status="drafted", priority_score=7),
        DraftRecord(finding_id="F2", dept_code="D2", defect_type="用药", status="failed", priority_score=3),
    ]
    window.set_findings(findings)
    assert "2" in window.count_label.text()
    assert "D1" in window.batch_label.text()
    window.set_drafts(drafts)
    assert len(window.drafts()) == 2
    assert window.finding_view.model().rowCount() == 2
    window.show_summary({"drafted": 2, "failed": 1, "remaining": 0, "cancelled": True})
    assert "2" in window.state_banner.message_label.text()
    assert "已按用户请求取消" in window.state_banner.message_label.text()
    window.show_error("模型不可达，本条尚未回写。", "F2")
    assert window.state_banner.state() == "error"
    assert window.state_banner.finding_id() == "F2"
    window.set_loading(True)
    assert window.state_banner.state() == "loading"
    assert not window.draft_button.isEnabled()
    assert window.finding_view.isEnabled()
    window.set_loading(False)
    assert window.draft_button.isEnabled()
