"""UI⑤：托盘四菜单项、粘注 +1、PHI 拒绝、托盘不可用降级入口。"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from qcpreference.models import Finding  # noqa: E402
from qcpreference.ui.tray import TrayController  # noqa: E402


def finding():
    return Finding(
        finding_id="F1",
        dept_code="心内科",
        defect_type="病历书写",
        defect_desc="记录不完整",
    )


def fake_sink(calls):
    def sink(comment, verdict, finding_id, dept_code, defect_type):
        calls.append((comment, verdict, finding_id, dept_code, defect_type))
        return True, "已入池"
    return sink


def test_menu_has_four_items(qtbot):
    controller = TrayController(note_sink=fake_sink([]), force_fallback=True)
    assert controller.menu_labels() == [
        "打开主窗口",
        "粘一条主任批注",
        "未完成批次数：0",
        "退出",
    ]
    assert len(controller.menu_actions()) == 4
    assert not controller.pending_action.isEnabled()


def test_note_submit_success(qtbot):
    calls = []
    controller = TrayController(note_sink=fake_sink(calls), findings=[finding()], force_fallback=True)
    dialog = controller.create_note_dialog()
    qtbot.addWidget(dialog)
    dialog.comment_edit.setPlainText("这条整改意见太软，请写清复查节点与责任人。")
    dialog.finding_combo.setCurrentIndex(1)
    assert dialog.submit() is True
    assert len(calls) == 1
    assert calls[0][0].startswith("这条整改意见")
    assert calls[0][1] == "认可"
    assert calls[0][2] == "F1"
    assert calls[0][3] == "心内科"


def test_phi_comment_rejected_before_sink(qtbot):
    calls = []
    controller = TrayController(note_sink=fake_sink(calls), force_fallback=True)
    dialog = controller.create_note_dialog()
    qtbot.addWidget(dialog)
    dialog.comment_edit.setPlainText("患者姓名：张三需要复查")
    assert dialog.submit() is False
    assert calls == []
    assert not dialog.error_label.isHidden()
    assert "患者可识别明细" in dialog.error_label.text()


def test_fallback_window_opens(qtbot):
    controller = TrayController(note_sink=fake_sink([]), force_fallback=True)
    assert controller.is_fallback is True
    assert controller.tray_icon is None
    window = controller.show_fallback()
    assert window is not None and window.isVisible()
    assert controller.fallback_note_button.text() == "粘一条主任批注"


def test_pending_count_updates(qtbot):
    controller = TrayController(note_sink=fake_sink([]), force_fallback=True)
    controller.set_pending_count(7)
    assert "7" in controller.pending_action.text()
    assert "7" in controller.fallback_pending_label.text()
