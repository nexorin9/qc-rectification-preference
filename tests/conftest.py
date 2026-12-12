import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from qcpreference import storage  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("QCP_DB_PATH", str(tmp_path / "test.db"))
    if hasattr(storage._local, "conn"):
        del storage._local.conn
    yield
    if hasattr(storage._local, "conn"):
        del storage._local.conn
