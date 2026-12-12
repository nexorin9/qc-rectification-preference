import inspect

import pytest

from qcpreference import cli


def test_three_commands_and_exit_codes(monkeypatch, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code == cli.EXIT_ARGS
    assert cli.doctor() in (cli.EXIT_OK, cli.EXIT_PRECONDITION)
    out = capsys.readouterr().out
    for label in ("QC_BASE_URL", "QC_API_TOKEN", "QC_LLM_API_KEY", "条款字典", "偏好池"):
        assert label in out
    assert "fake-token" not in out


def test_cli_does_not_import_ui():
    source = inspect.getsource(cli)
    assert "qcpreference.ui" not in source
    assert "PySide6" not in source


def test_batch_with_sample_data(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from qcpreference.datasets import synth
    synth.synthesize(tmp_path / "data" / "synth", 20260101, 3)
    code = cli.main(["batch", "--dept-code", "D01", "--iso-week", "2026W45", "--limit", "3",
                     "--out", str(tmp_path / "out")])
    assert code in (cli.EXIT_OK, cli.EXIT_FAILURES)
    assert (tmp_path / "out" / "drafts_D01_2026W45.jsonl").exists()
