"""UI③：缺陷表、候选切换、逐条确认只影响选中项、优先序降序、样例池。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qcpreference.config import Config  # noqa: E402
from qcpreference.models import DraftRecord, Finding  # noqa: E402
from qcpreference.ui.main_window import MainWindow  # noqa: E402
from qcpreference.ui.widgets.draft_editor import DraftEditor  # noqa: E402
from qcpreference.ui.widgets.finding_table import FindingTableModel  # noqa: E402
from qcpreference.ui.widgets.priority_panel import PriorityPanel  # noqa: E402
from qcpreference.ui.widgets.sample_panel import SamplePanel  # noqa: E402


def findings():
    return [
        Finding(finding_id="F1", dept_code="心内科", defect_type="病历书写", defect_desc="描述一"),
        Finding(finding_id="F2", dept_code="心内科", defect_type="抗菌药物", defect_desc="描述二"),
        Finding(finding_id="F3", dept_code="骨科", defect_type="病历书写", defect_desc="描述三"),
    ]


def drafts():
    return [
        DraftRecord(finding_id="F1", dept_code="心内科", defect_type="病历书写", priority_score=2, status="drafted"),
        DraftRecord(finding_id="F2", dept_code="骨科", defect_type="病历书写", priority_score=9, status="confirmed"),
        DraftRecord(finding_id="F3", dept_code="骨科", defect_type="抗菌药物", priority_score=5, status="drafted"),
    ]


def test_table_rows_filters_and_priority_sort(qtbot):
    model = FindingTableModel(findings())
    assert model.rowCount() == 3
    model.set_drafts(drafts())
    model.set_filters(dept_code="心内科")
    assert model.rowCount() == 2
    model.set_filters(dept_code="", defect_type="病历书写")
    assert model.rowCount() == 2
    model.set_filters()
    model.sort_by_priority(descending=True)
    assert [f.finding_id for f in model.visible_findings()] == ["F2", "F3", "F1"]


def test_candidate_switch_updates_body(qtbot):
    editor = DraftEditor()
    qtbot.addWidget(editor)
    record = DraftRecord(
        finding_id="F1",
        candidate_a="候选甲正文",
        candidate_b="候选乙正文",
        candidate_pick="A",
        draft_text="候选甲正文",
        status="drafted",
    )
    editor.set_draft(record)
    assert "候选甲" in editor.current_text()
    editor.button_b.click()
    assert "候选乙" in editor.current_text()
    assert editor.current_candidate() == "B"
    editor.button_a.click()
    assert "候选甲" in editor.current_text()


def test_confirm_only_affects_selected_item(qtbot):
    window = MainWindow(
        config=Config(qc_base_url="http://qc.invalid", qc_api_token="token")
    )
    qtbot.addWidget(window)
    window.set_findings(findings())
    items = drafts()
    items[1].status = "drafted"
    window.set_drafts(items)
    window._select_finding("F1")
    window.draft_editor.text_edit.setPlainText("确认后的正文")
    window.draft_editor.confirm_button.click()
    first = next(d for d in window.drafts() if d.finding_id == "F1")
    second = next(d for d in window.drafts() if d.finding_id == "F2")
    assert first.status == "confirmed"
    assert first.draft_text == "确认后的正文"
    assert second.status == "drafted"
    assert second.draft_text == ""


def test_priority_panel_descending(qtbot):
    panel = PriorityPanel()
    qtbot.addWidget(panel)
    panel.set_drafts(drafts())
    assert panel.scores() == [9, 5, 2]
    assert panel.score_order() == ["F2", "F3", "F1"]
    assert "病历书写" in panel.top_label.text()
    assert "择优提示" in panel.hint_label.text()


def test_sample_panel_stats(qtbot):
    panel = SamplePanel()
    qtbot.addWidget(panel)
    panel.set_stats({"paired_count": 4, "binary_count": 7, "recent_source": "托盘粘注"})
    assert "4" in panel.pair_label.text()
    assert "7" in panel.binary_label.text()
    assert "托盘粘注" in panel.source_label.text()
    assert panel.empty_label.isHidden()
