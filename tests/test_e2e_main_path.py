import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*extra):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + str(ROOT)
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "e2e_main_path.py"), *extra],
                          cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=120)


def test_e2e_exit_code_and_counts(tmp_path):
    result = run("--out", str(tmp_path / "e2e"), "--count", "6")
    assert result.returncode == 0, result.stderr[-2000:]
    assert "总条数 6" in result.stdout
    assert "drafts=6" in result.stdout
    assert "post=6" in result.stdout
    for name in ("drafts_D01_2026W45.jsonl", "batch_score_D01_2026W45.json", "整改意见清单_D01_2026W45.xlsx"):
        assert (tmp_path / "e2e" / name).exists()


def test_e2e_guardrails(tmp_path):
    import hashlib
    from qcpreference.workflow import idempotency_key
    expected = hashlib.sha256("D01|F1|2026W45".encode("utf-8")).hexdigest()
    assert idempotency_key("D01", "F1", "2026W45") == expected
    metrics = (ROOT / "src" / "qcpreference" / "metrics.py").read_text(encoding="utf-8")
    assert "lcs" in metrics.lower()
    errors = (ROOT / "src" / "qcpreference" / "errors.py").read_text(encoding="utf-8")
    assert "QC_AUTH_FAILED" in errors and "QC_SERVICE_UNAVAILABLE" in errors


def test_resume_no_duplicate(tmp_path):
    result = run("--out", str(tmp_path / "resume"), "--count", "6", "--interrupt-at", "2")
    assert result.returncode == 0, result.stderr[-2000:]
    assert "drafts=6" in result.stdout
