"""PySide6 桌面界面层。

本包只负责呈现与交互：所有网络、模型与持久化调用均由外部注入的回调或
``workers.BatchWorker`` 在后台线程完成，界面线程不直接访问外部系统。
"""
from __future__ import annotations

__all__ = ["theme", "widgets", "workers", "main_window", "tray"]
