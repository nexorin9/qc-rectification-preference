"""离屏采集真实渲染截图（不是设计稿、不手写图片内容）。

用法：
    QT_QPA_PLATFORM=offscreen python scripts/capture_screenshots.py \\
        --drafts out/drafts.jsonl --xlsx out/整改意见清单.xlsx \\
        --cli-log logs/cli.txt --out docs/screenshots

产出：main_window_loading.png / draft_editor.png / terminal_session.png /
export_sheet.png，共四张真实控件 grab。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Windows 离屏 Qt 默认找不到字体目录；显式指向系统字体，避免中文渲染成方块。
if os.name == "nt":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

import argparse  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import List  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtGui import QFont, QStandardItem, QStandardItemModel  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableView, QTextEdit, QWidget  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from qcpreference.config import Config  # noqa: E402
from qcpreference.models import DraftRecord, Finding  # noqa: E402
from qcpreference.ui.main_window import MainWindow  # noqa: E402
from qcpreference.ui.theme import TOKENS, apply_theme  # noqa: E402
from qcpreference.ui.widgets.draft_editor import DraftEditor  # noqa: E402


def load_drafts(path: Path) -> List[DraftRecord]:
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(DraftRecord.from_dict(json.loads(line)))
        except (ValueError, TypeError):
            continue
    return records


def to_findings(drafts: List[DraftRecord]) -> List[Finding]:
    return [
        Finding(
            finding_id=d.finding_id,
            dept_code=d.dept_code,
            defect_type=d.defect_type,
            defect_desc=d.draft_text or d.candidate_a or d.reference_text,
            rule_code=d.cited_rule_code,
            recurrence_count=int(d.extra.get("recurrence_count", 0) or 0),
            impact_level=str(d.extra.get("impact_level", "low") or "low"),
            iso_week=d.iso_week,
            flags=list(d.flags or []),
            source=str(d.extra.get("source", "批量回流")),
        )
        for d in drafts
    ]


def grab(widget: QWidget, path: Path) -> None:
    widget.show()
    QApplication.processEvents()
    widget.grab().save(str(path), "PNG")


def capture_main_window(drafts: List[DraftRecord], out: Path) -> None:
    config = Config(
        qc_base_url="http://local.invalid",
        qc_api_token="demo-token",
        llm_base_url="http://local.invalid",
        llm_api_key="demo-key",
        llm_model="demo-model",
    )
    window = MainWindow(config=config)
    window.set_findings(to_findings(drafts))
    window.set_drafts(drafts)
    window.set_loading(True)
    window.resize(1440, 900)
    grab(window, out / "main_window_loading.png")


def capture_draft_editor(drafts: List[DraftRecord], out: Path) -> None:
    editor = DraftEditor()
    if drafts:
        record = DraftRecord(
            finding_id=drafts[0].finding_id,
            dept_code=drafts[0].dept_code,
            defect_type=drafts[0].defect_type,
            draft_text=drafts[0].draft_text or drafts[0].candidate_a,
            candidate_a=drafts[0].candidate_a or drafts[0].draft_text,
            candidate_b=drafts[0].candidate_b or drafts[0].loser_text,
            candidate_pick="A",
            cited_rule_code=drafts[0].cited_rule_code or "未命中条款",
            source_ref=list(drafts[0].source_ref or []),
            status="drafted",
            model_confidence_hint=float(drafts[0].model_confidence_hint or 0.0),
        )
    else:
        record = DraftRecord(
            finding_id="F-DEMO",
            dept_code="DEMO",
            defect_type="演示缺陷",
            draft_text="整改意见正文示例：请补充复查节点与责任人。",
            candidate_a="请补充复查节点与责任人。",
            candidate_b="建议加强培训并持续追踪。",
            candidate_pick="A",
            status="drafted",
        )
    editor.set_draft(record)
    editor.resize(760, 620)
    grab(editor, out / "draft_editor.png")


def capture_terminal(log_path: Path, out: Path) -> None:
    view = QTextEdit()
    view.setObjectName("terminalView")
    family = TOKENS["light"]["font"]["family_mono"].split(",")[0].strip().strip('"')
    size = int(str(TOKENS["light"]["font"]["size_sm"]).replace("px", ""))
    view.setFont(QFont(family, size))
    view.setReadOnly(True)
    view.setPlainText(log_path.read_text(encoding="utf-8", errors="replace"))
    view.resize(1000, 680)
    grab(view, out / "terminal_session.png")


def capture_export_sheet(xlsx_path: Path, out: Path) -> None:
    workbook = load_workbook(xlsx_path, read_only=True, data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    workbook.close()
    model = QStandardItemModel()
    if rows:
        model.setColumnCount(max(len(row) for row in rows))
        model.setHorizontalHeaderLabels(["" if cell is None else str(cell) for cell in rows[0]])
        for row in rows[1:]:
            model.appendRow(
                [QStandardItem("" if cell is None else str(cell)) for cell in row]
            )
    view = QTableView()
    view.setModel(model)
    view.resize(1100, 680)
    grab(view, out / "export_sheet.png")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="离屏采集真实界面截图")
    parser.add_argument("--drafts", required=True, help="drafts.jsonl 真实产物")
    parser.add_argument("--xlsx", required=True, help="导出的整改意见清单 .xlsx")
    parser.add_argument("--cli-log", required=True, help="真实终端回显文本")
    parser.add_argument("--out", required=True, help="docs/screenshots 输出目录")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    # 离屏渲染环境用系统中文字体替换令牌里的本机字体栈，截图仍是真实控件渲染。
    for palette in TOKENS.values():
        if isinstance(palette.get("font"), dict):
            palette["font"]["family_sans"] = '"Noto Sans SC", sans-serif'
            palette["font"]["family_mono"] = '"Noto Sans SC", monospace'
    app.setFont(QFont("Noto Sans SC", 13))
    apply_theme(app, dark=False)
    drafts = load_drafts(Path(args.drafts))
    capture_main_window(drafts, out)
    capture_draft_editor(drafts, out)
    capture_terminal(Path(args.cli_log), out)
    capture_export_sheet(Path(args.xlsx), out)
    for name in (
        "main_window_loading.png",
        "draft_editor.png",
        "terminal_session.png",
        "export_sheet.png",
    ):
        print(str(out / name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
