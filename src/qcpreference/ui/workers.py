"""后台批跑线程（UI④）。

本模块只依赖 QtCore：后台线程仅执行注入的 callable，绝不触碰控件；
所有结果通过信号回到界面线程。取消后当前条完成即停，已起草结果保留在
``results()`` 与 ``draft_done`` 信号中。
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QThread, Signal


class BatchWorker(QThread):
    """逐条起草 / 择优的后台线程。

    Signals:
        draft_done: 一条草稿完成，参数为 DraftRecord（object 避免跨模块耦合）。
        pick_done: 一条择优完成，参数为 (finding_id, pick)。
        item_failed: 单条失败，参数为 (finding_id, stage, reason)。
        progress: (已处理数, 已起草数, 失败数)。
        finished: 整批摘要 dict。
    """

    draft_done = Signal(object)
    pick_done = Signal(str, str)
    item_failed = Signal(str, str, str)
    progress = Signal(int, int, int)
    finished = Signal(object)

    def __init__(
        self,
        findings: List[Any],
        draft_fn: Callable[[Any], Any],
        pick_fn: Optional[Callable[[Any], Any]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self._findings = list(findings or [])
        self._draft_fn = draft_fn
        self._pick_fn = pick_fn
        self._cancel_requested = False
        self._results: List[Any] = []
        self._failures: List[Dict[str, str]] = []

    # ------------------------------------------------------------------
    # 取消与结果
    # ------------------------------------------------------------------
    def cancel(self) -> None:
        """请求取消：当前条跑完即停，不丢失已起草结果。"""
        self._cancel_requested = True

    def is_cancel_requested(self) -> bool:
        return self._cancel_requested

    def results(self) -> List[Any]:
        return list(self._results)

    def failures(self) -> List[Dict[str, str]]:
        return list(self._failures)

    # ------------------------------------------------------------------
    # 线程体
    # ------------------------------------------------------------------
    def run(self) -> None:
        drafted = 0
        failed = 0
        processed = 0
        cancelled = False
        try:
            for index, finding in enumerate(self._findings, start=1):
                if self._cancel_requested:
                    cancelled = True
                    break
                processed = index
                finding_id = str(getattr(finding, "finding_id", "") or "")
                try:
                    draft = self._draft_fn(finding)
                    if draft is None:
                        failed += 1
                        self.item_failed.emit(finding_id, "field_missing", "未返回草稿记录")
                    else:
                        self._results.append(draft)
                        self.draft_done.emit(draft)
                        drafted += 1
                        if self._pick_fn is not None:
                            pick = self._pick_fn(draft)
                            if pick is not None:
                                self.pick_done.emit(finding_id, str(pick))
                except Exception as exc:  # 单条失败不打断整批
                    failed += 1
                    stage = str(getattr(exc, "stage", None) or "model")
                    reason = str(exc) or exc.__class__.__name__
                    self._failures.append(
                        {"finding_id": finding_id, "stage": stage, "reason": reason}
                    )
                    self.item_failed.emit(finding_id, stage, reason)
                self.progress.emit(index, drafted, failed)
        finally:
            summary = {
                "total": len(self._findings),
                "processed": processed,
                "drafted": drafted,
                "failed": failed,
                "remaining": len(self._findings) - processed,
                "cancelled": cancelled,
            }
            self.finished.emit(summary)


__all__ = ["BatchWorker"]
