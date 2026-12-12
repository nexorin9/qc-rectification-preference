"""三栏主窗口与页头状态（UI②）。

界面线程不执行网络 / 模型调用：整批与逐条动作经注入回调或 ``BatchWorker``
在后台完成，结果通过信号回填。未连接质控系统时回写按钮禁用，且明确提示
如何配置，绝不回落到本地替身。
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from qcpreference.config import Config
from qcpreference.models import DraftRecord, Finding
from qcpreference.ui.theme import semantic_color
from qcpreference.ui.widgets.draft_editor import DraftEditor
from qcpreference.ui.widgets.finding_table import FindingTableView
from qcpreference.ui.widgets.priority_panel import PriorityPanel
from qcpreference.ui.widgets.sample_panel import SamplePanel
from qcpreference.ui.widgets.states import ConfirmDialog, StateBanner, error_message_for
from qcpreference.ui.workers import BatchWorker

_NOT_CONNECTED_HINT = (
    "质控系统未连接：请先在 .env 配置 QC_BASE_URL 与 QC_API_TOKEN 后重启程序；"
    "本工具不会回落到本地替身，也不会在本地模拟回写。"
)
_NO_CALLBACK = "未配置相应的回调，无法执行该动作；请在启动入口注入实现。"


class MainWindow(QMainWindow):
    batch_finished = Signal(object)
    writeback_requested = Signal(object)

    def __init__(
        self,
        config: Optional[Config] = None,
        callbacks: Optional[Dict[str, Callable[..., Any]]] = None,
        dark: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.config = config if config is not None else Config.from_env()
        self.callbacks: Dict[str, Callable[..., Any]] = dict(callbacks or {})
        self.dark = dark
        self._findings: List[Finding] = []
        self._drafts: List[DraftRecord] = []
        self._drafts_by_id: Dict[str, DraftRecord] = {}
        self._findings_by_id: Dict[str, Finding] = {}
        self._worker: Optional[BatchWorker] = None
        self._progress = (0, 0, 0)
        self.setWindowTitle("病历质控整改意见择优系统")
        self.resize(1440, 900)
        self._build_ui()
        self._apply_config_state()

    # ------------------------------------------------------------------
    # 骨架
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)

        root.addWidget(self._build_header())
        root.addWidget(self._build_toolbar())

        self.state_banner = StateBanner(self)
        root.addWidget(self.state_banner)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.finding_view = FindingTableView(parent=self.splitter)
        self.draft_editor = DraftEditor(self.splitter)
        right = QWidget(self.splitter)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)
        self.priority_panel = PriorityPanel(right)
        self.sample_panel = SamplePanel(right)
        right_layout.addWidget(self.priority_panel, 3)
        right_layout.addWidget(self.sample_panel, 1)
        self.splitter.addWidget(self.finding_view)
        self.splitter.addWidget(self.draft_editor)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 5)
        self.splitter.setStretchFactor(2, 2)
        self.finding_view.setMinimumWidth(260)
        self.draft_editor.setMinimumWidth(420)
        right.setMinimumWidth(280)
        for index in range(self.splitter.count()):
            self.splitter.setCollapsible(index, False)
        self.splitter.setSizes([360, 660, 420])
        root.addWidget(self.splitter, 1)

        self.status_bar = QStatusBar(self)
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("就绪：从左侧选择一条缺陷开始逐条处理。")

        self.finding_view.selection_changed.connect(self._select_finding)
        self.draft_editor.confirm_requested.connect(self._confirm_item)
        self.draft_editor.rewrite_requested.connect(self._rewrite_item)
        self.draft_editor.skip_requested.connect(self._skip_item)
        self.draft_editor.candidate_changed.connect(self._on_candidate_changed)
        self.state_banner.retry_requested.connect(self._on_retry)

    def _build_header(self) -> QFrame:
        frame = QFrame(self)
        frame.setObjectName("headerFrame")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(16)
        self.batch_label = QLabel("批次标识：—", frame)
        self.batch_label.setObjectName("metaLabel")
        self.count_label = QLabel("条目计数：0", frame)
        self.count_label.setObjectName("metaLabel")
        self.qc_status_label = QLabel("质控系统：未连接", frame)
        self.model_status_label = QLabel("模型：未就绪", frame)
        self.config_hint_label = QLabel(_NOT_CONNECTED_HINT, frame)
        self.config_hint_label.setObjectName("hintLabel")
        self.config_hint_label.setWordWrap(True)
        for label in (
            self.batch_label,
            self.count_label,
            self.qc_status_label,
            self.model_status_label,
        ):
            label.setMinimumWidth(180)
        layout.addWidget(self.batch_label)
        layout.addWidget(self.count_label)
        layout.addWidget(self.qc_status_label)
        layout.addWidget(self.model_status_label)
        layout.addWidget(self.config_hint_label, 1)
        return frame

    def _build_toolbar(self) -> QFrame:
        frame = QFrame(self)
        frame.setObjectName("toolbarFrame")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(8)
        self.draft_button = QPushButton("起草本批", frame)
        self.draft_button.setObjectName("primaryButton")
        self.writeback_button = QPushButton("确认并回写所选", frame)
        self.export_button = QPushButton("导出整改意见清单", frame)
        self.import_button = QPushButton("导入清单", frame)
        self.draft_button.clicked.connect(self.on_draft_batch)
        self.writeback_button.clicked.connect(self.on_writeback)
        self.export_button.clicked.connect(self.on_export)
        self.import_button.clicked.connect(self.on_import)
        layout.addWidget(self.draft_button)
        layout.addWidget(self.writeback_button)
        layout.addWidget(self.export_button)
        layout.addWidget(self.import_button)
        layout.addStretch(1)
        return frame

    # ------------------------------------------------------------------
    # 配置态
    # ------------------------------------------------------------------
    def _apply_config_state(self) -> None:
        connected = bool(self.config.qc_connected)
        self.qc_status_label.setText("质控系统：已连接" if connected else "质控系统：未连接")
        self._set_status_object_name(self.qc_status_label, "statusOk" if connected else "statusBad")
        ready = bool(self.config.model_ready)
        self.model_status_label.setText("模型：就绪" if ready else "模型：未就绪")
        self._set_status_object_name(self.model_status_label, "statusOk" if ready else "statusBad")
        self.config_hint_label.setVisible(not connected)
        self.writeback_button.setEnabled(connected)

    def _set_status_object_name(self, label: QLabel, name: str) -> None:
        label.setObjectName(name)
        style = label.styleSheet()
        label.setStyleSheet("")
        label.setStyleSheet(style)

    # ------------------------------------------------------------------
    # 公开数据接口（供测试与外部驱动调用）
    # ------------------------------------------------------------------
    def set_findings(self, findings: List[Any]) -> None:
        self._findings = [
            f if isinstance(f, Finding) else Finding.from_dict(dict(f)) for f in (findings or [])
        ]
        self._findings_by_id = {f.finding_id: f for f in self._findings}
        self.finding_view.model().set_findings(self._findings)
        self.count_label.setText(f"条目计数：{len(self._findings)}")
        if self._findings:
            dept = self._findings[0].dept_code or "未填科室"
            week = self._findings[0].iso_week or "未填周次"
            self.batch_label.setText(f"批次标识：{dept} / {week}")
        else:
            self.batch_label.setText("批次标识：—")
            self.draft_editor.clear()
        if self._findings and not self._drafts:
            self._select_finding(self._findings[0].finding_id)
        if not self._findings:
            self.state_banner.set_empty(
                "本周该科室没有导入缺陷清单，先拖入质控系统导出的清单，再点击「导入清单」。",
                action_text="导入清单",
            )
        elif self.state_banner.state() != "loading":
            self.state_banner.clear()

    def set_drafts(self, drafts: List[Any]) -> None:
        self._drafts = [
            d if isinstance(d, DraftRecord) else DraftRecord.from_dict(dict(d))
            for d in (drafts or [])
        ]
        self._drafts_by_id = {d.finding_id: d for d in self._drafts}
        self.finding_view.model().set_drafts(self._drafts)
        self.priority_panel.set_drafts(self._drafts)
        current = self.selected_finding_id()
        if current and current in self._drafts_by_id:
            self.draft_editor.set_draft(self._drafts_by_id[current])
        elif self._drafts:
            self.draft_editor.set_draft(self._drafts[0])

    def show_summary(self, summary: Dict[str, Any]) -> None:
        summary = summary or {}
        message = (
            "整批完成：起草 {drafted} 条，失败 {failed} 条，剩余 {remaining} 条。".format(
                drafted=summary.get("drafted", 0),
                failed=summary.get("failed", 0),
                remaining=summary.get("remaining", 0),
            )
        )
        if summary.get("cancelled"):
            message += " 已按用户请求取消，已起草条目全部保留。"
        self.state_banner.set_empty(message)
        self.status_bar.showMessage(message)

    def show_error(self, message: str, finding_id: Optional[str] = None) -> None:
        self.state_banner.set_error(message, finding_id, action_text="重试本条")
        if finding_id:
            draft = self._drafts_by_id.get(finding_id)
            if draft is None:
                finding = self._findings_by_id.get(finding_id)
                draft = DraftRecord(
                    finding_id=finding_id,
                    dept_code=finding.dept_code if finding else "",
                    defect_type=finding.defect_type if finding else "",
                    status="failed",
                )
                self._drafts.append(draft)
                self._drafts_by_id[finding_id] = draft
            draft.status = "failed"
            draft.failure_stage = draft.failure_stage or "model"
            draft.failure_reason = message
            self.finding_view.model().set_drafts(self._drafts)
            self.priority_panel.set_drafts(self._drafts)
            if self.selected_finding_id() == finding_id:
                self.draft_editor.set_draft(draft)
        self.status_bar.showMessage(message)

    def set_loading(self, loading: bool) -> None:
        if loading:
            done, drafted, failed = self._progress
            total = len(self._findings)
            self.state_banner.set_loading(done=done, total=total)
            self.draft_button.setEnabled(False)
            self.writeback_button.setEnabled(False)
            self.export_button.setEnabled(False)
            self.import_button.setEnabled(False)
        else:
            self._progress = (0, 0, 0)
            if self.state_banner.state() == "loading":
                self.state_banner.clear()
            self.draft_button.setEnabled(True)
            self.export_button.setEnabled(True)
            self.import_button.setEnabled(True)
            self.writeback_button.setEnabled(bool(self.config.qc_connected))

    def selected_finding_id(self) -> Optional[str]:
        finding = self.finding_view.current_finding()
        return finding.finding_id if finding else None

    def current_draft(self) -> Optional[DraftRecord]:
        finding_id = self.selected_finding_id()
        return self._drafts_by_id.get(finding_id) if finding_id else None

    def drafts(self) -> List[DraftRecord]:
        return list(self._drafts)

    def toolbar_buttons(self) -> List[QPushButton]:
        return [self.draft_button, self.writeback_button, self.export_button, self.import_button]

    def header_labels(self) -> List[QLabel]:
        return [
            self.batch_label,
            self.count_label,
            self.qc_status_label,
            self.model_status_label,
        ]

    # ------------------------------------------------------------------
    # 交互槽
    # ------------------------------------------------------------------
    def _select_finding(self, finding_id: str) -> None:
        draft = self._drafts_by_id.get(finding_id)
        if draft is None:
            finding = self._findings_by_id.get(finding_id)
            if finding is None:
                return
            draft = DraftRecord(
                finding_id=finding.finding_id,
                dept_code=finding.dept_code,
                defect_type=finding.defect_type,
                status="pending_draft",
                candidate_a=finding.defect_desc,
                draft_text="",
                reference_text=finding.defect_desc,
            )
        self.draft_editor.set_draft(draft)
        self.status_bar.showMessage(f"当前条目：{finding_id}")

    def _on_candidate_changed(self, _pick: str) -> None:
        # 候选切换只改变展示，不触碰其它条目的数据。
        return

    def _on_retry(self) -> None:
        self._retry_item(self.state_banner.finding_id())

    def _retry_item(self, finding_id: Optional[str]) -> None:
        if not finding_id:
            return
        callback = self.callbacks.get("retry_item")
        if callback is not None:
            callback(finding_id)
            return
        finding = self._findings_by_id.get(finding_id)
        draft_fn = self.callbacks.get("draft_item")
        if finding is not None and draft_fn is not None:
            worker = BatchWorker([finding], draft_fn, self.callbacks.get("pick_item"), self)
            worker.draft_done.connect(self._on_draft_done)
            worker.item_failed.connect(self._on_item_failed)
            worker.start()
            self._worker = worker

    def _on_draft_done(self, draft: Any) -> None:
        record = draft if isinstance(draft, DraftRecord) else DraftRecord.from_dict(dict(draft))
        existing = next((d for d in self._drafts if d.finding_id == record.finding_id), None)
        if existing is None:
            self._drafts.append(record)
        else:
            index = self._drafts.index(existing)
            self._drafts[index] = record
        self._drafts_by_id[record.finding_id] = record
        self.finding_view.model().set_drafts(self._drafts)
        self.priority_panel.set_drafts(self._drafts)
        if self.selected_finding_id() == record.finding_id:
            self.draft_editor.set_draft(record)

    def _on_pick_done(self, finding_id: str, pick: str) -> None:
        draft = self._drafts_by_id.get(finding_id)
        if draft is not None:
            draft.candidate_pick = pick
            if self.selected_finding_id() == finding_id:
                self.draft_editor.set_draft(draft)

    def _on_item_failed(self, finding_id: str, stage: str, reason: str) -> None:
        self.show_error(error_message_for(stage, reason), finding_id)

    def _on_progress(self, index: int, drafted: int, failed: int) -> None:
        self._progress = (int(index), int(drafted), int(failed))
        done, draft_count, fail_count = self._progress
        self.state_banner.set_loading(done=done, total=len(self._findings))
        self.status_bar.showMessage(
            f"批跑中：已处理 {done} / {len(self._findings)}，已起草 {draft_count}，失败 {fail_count}。"
        )

    def _on_batch_finished(self, summary: Dict[str, Any]) -> None:
        self.set_loading(False)
        self.show_summary(summary)
        self.batch_finished.emit(summary)

    def _confirm_item(self, finding_id: str, text: str, pick: str) -> None:
        draft = self._drafts_by_id.get(finding_id)
        if draft is None:
            return
        draft.draft_text = text
        draft.candidate_pick = pick
        draft.status = "confirmed"
        self.finding_view.model().set_drafts(self._drafts)
        self.priority_panel.set_drafts(self._drafts)
        callback = self.callbacks.get("confirm_item")
        if callback is not None:
            callback(draft.to_dict())
        self.status_bar.showMessage(f"已确认本条：{finding_id}（其它条目未改动）")

    def _rewrite_item(self, finding_id: str) -> None:
        draft = self._drafts_by_id.get(finding_id)
        if draft is not None:
            draft.status = "rejected"
            self.finding_view.model().set_drafts(self._drafts)
            self.priority_panel.set_drafts(self._drafts)
        callback = self.callbacks.get("rewrite_item")
        if callback is not None:
            callback(finding_id)

    def _skip_item(self, finding_id: str) -> None:
        draft = self._drafts_by_id.get(finding_id)
        if draft is not None:
            draft.status = "skipped"
            self.finding_view.model().set_drafts(self._drafts)
            self.priority_panel.set_drafts(self._drafts)
        callback = self.callbacks.get("skip_item")
        if callback is not None:
            callback(finding_id)

    # ------------------------------------------------------------------
    # 四个主命令
    # ------------------------------------------------------------------
    def on_draft_batch(self) -> None:
        if not self._findings:
            self.state_banner.set_empty(
                "请先导入质控系统导出的缺陷清单，再点击「起草本批」。",
                action_text="导入清单",
            )
            return
        draft_fn = self.callbacks.get("draft_item")
        batch_fn = self.callbacks.get("draft_batch")
        if draft_fn is None and batch_fn is None:
            self.state_banner.set_error(_NO_CALLBACK, None, action_text=None)
            return
        if draft_fn is None:
            # 整批回调也放进后台线程，逐条调用，避免界面线程阻塞。
            def draft_one(finding: Finding) -> Any:
                result = batch_fn([finding])
                if isinstance(result, (list, tuple)):
                    return result[0] if result else None
                return result
            draft_fn = draft_one
        self._progress = (0, 0, 0)
        self.set_loading(True)
        worker = BatchWorker(
            self._findings,
            draft_fn,
            self.callbacks.get("pick_item"),
            self,
        )
        worker.draft_done.connect(self._on_draft_done)
        worker.pick_done.connect(self._on_pick_done)
        worker.item_failed.connect(self._on_item_failed)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_batch_finished)
        self._worker = worker
        worker.start()

    def cancel_batch(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self.status_bar.showMessage("已请求取消：当前条完成后停止，已起草结果保留。")

    def on_writeback(self) -> None:
        if not self.config.qc_connected:
            self.state_banner.set_error(_NOT_CONNECTED_HINT, None, action_text=None)
            return
        confirmed = [d for d in self._drafts if d.status == "confirmed"]
        if not confirmed:
            self.state_banner.set_empty("没有已确认条目：先在中间编辑区确认本条，再回写。")
            return
        message = (
            f"将回写 {len(confirmed)} 条已确认整改意见到质控系统；"
            "未确认条目不会回写，操作不可撤销。"
        )
        if not ConfirmDialog.ask(self, "确认回写", message, confirm_text="确认回写"):
            self.status_bar.showMessage("已取消回写，未发送任何请求。")
            return
        callback = self.callbacks.get("writeback")
        if callback is None:
            self.state_banner.set_error(_NO_CALLBACK, None, action_text=None)
            return
        self.writeback_requested.emit([d.to_dict() for d in confirmed])
        callback([d.to_dict() for d in confirmed])

    def on_export(self) -> None:
        message = (
            f"将导出 {len(self._drafts)} 条整改意见清单；"
            "若目标文件已存在将被覆盖，请确认。"
        )
        if not ConfirmDialog.ask(self, "确认导出", message, confirm_text="覆盖并导出"):
            self.status_bar.showMessage("已取消导出，未写入文件。")
            return
        callback = self.callbacks.get("export")
        if callback is None:
            self.state_banner.set_error(_NO_CALLBACK, None, action_text=None)
            return
        callback([d.to_dict() for d in self._drafts])

    def on_import(self) -> None:
        callback = self.callbacks.get("import")
        if callback is None:
            self.state_banner.set_error(_NO_CALLBACK, None, action_text=None)
            return
        result = callback()
        if isinstance(result, dict):
            if result.get("findings"):
                self.set_findings(result["findings"])
            if result.get("drafts"):
                self.set_drafts(result["drafts"])
        elif isinstance(result, list):
            self.set_findings(result)

    def _open_sample_pool(self) -> None:
        callback = self.callbacks.get("open_sample_pool")
        if callback is not None:
            callback()
        else:
            self.status_bar.showMessage("样例池入口已触发；未配置打开回调。")


__all__ = ["MainWindow"]
