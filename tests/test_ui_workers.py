"""UI④：逐条回调顺序、失败信号、取消保留已起草结果、线程不阻塞界面。"""
import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QThread, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from qcpreference.models import DraftRecord, Finding  # noqa: E402
from qcpreference.ui.workers import BatchWorker  # noqa: E402


def make_findings(count=4):
    return [Finding(finding_id=f"F{i}", defect_type="病历") for i in range(1, count + 1)]


def test_no_widget_import_in_worker_module():
    source = Path(__file__).resolve().parents[1] / "src" / "qcpreference" / "ui" / "workers.py"
    text = source.read_text(encoding="utf-8")
    assert "QtWidgets" not in text
    assert "QWidget" not in text


def test_draft_callbacks_order_and_count(qtbot):
    findings = make_findings(4)
    worker = BatchWorker(
        findings,
        lambda f: DraftRecord(finding_id=f.finding_id, status="drafted", draft_text="正文"),
        lambda d: "A",
    )
    ids = []
    picks = []
    summaries = []
    worker.draft_done.connect(lambda d: ids.append(d.finding_id))
    worker.pick_done.connect(lambda fid, pick: picks.append((fid, pick)))
    worker.finished.connect(lambda summary: summaries.append(summary))
    with qtbot.waitSignal(worker.finished, timeout=5000):
        worker.start()
    assert ids == ["F1", "F2", "F3", "F4"]
    assert picks == [(f"F{i}", "A") for i in range(1, 5)]
    assert summaries[0]["drafted"] == 4
    assert summaries[0]["failed"] == 0
    assert summaries[0]["remaining"] == 0


def test_item_failure_signal(qtbot):
    def draft_fn(finding):
        if finding.finding_id == "F2":
            err = RuntimeError("模型不可达")
            err.stage = "model_unreachable"
            raise err
        return DraftRecord(finding_id=finding.finding_id, status="drafted")

    worker = BatchWorker(make_findings(3), draft_fn)
    failures = []
    worker.item_failed.connect(lambda fid, stage, reason: failures.append((fid, stage, reason)))
    with qtbot.waitSignal(worker.finished, timeout=5000):
        worker.start()
    assert failures == [("F2", "model_unreachable", "模型不可达")]
    assert len(worker.results()) == 2


def test_cancel_keeps_existing_drafts(qtbot):
    def draft_fn(finding):
        time.sleep(0.04)
        return DraftRecord(finding_id=finding.finding_id, status="drafted")

    worker = BatchWorker(make_findings(8), draft_fn)
    worker.draft_done.connect(lambda _draft: worker.cancel())
    summaries = []
    worker.finished.connect(lambda summary: summaries.append(summary))
    with qtbot.waitSignal(worker.finished, timeout=5000):
        worker.start()
    summary = summaries[0]
    assert summary["cancelled"] is True
    assert summary["drafted"] >= 1
    assert summary["remaining"] > 0
    assert len(worker.results()) == summary["drafted"]


def test_event_loop_not_blocked_during_batch(qtbot):
    ticks = []

    def draft_fn(finding):
        assert QThread.currentThread() != QApplication.instance().thread()
        time.sleep(0.04)
        return DraftRecord(finding_id=finding.finding_id, status="drafted")

    worker = BatchWorker(make_findings(10), draft_fn)
    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start()
    with qtbot.waitSignal(worker.finished, timeout=8000):
        worker.start()
    timer.stop()
    assert len(ticks) > 2
