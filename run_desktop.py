"""桌面启动入口：python run_desktop.py 打开三栏工作台。

不导入 CLI；界面线程不发起质控系统或模型请求，动作由外部注入回调驱动。
未配置质控系统时窗口显式提示，并禁用回写按钮。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from qcpreference.config import Config  # noqa: E402
from qcpreference.ui.main_window import MainWindow  # noqa: E402
from qcpreference.ui.theme import apply_theme  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    config = Config.from_env()
    apply_theme(app, dark=False)
    window = MainWindow(config=config)
    if not config.qc_connected:
        window.status_bar.showMessage(
            "质控系统未连接：请配置 QC_BASE_URL / QC_API_TOKEN 后重启；回写按钮已禁用。"
        )
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
