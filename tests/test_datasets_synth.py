import hashlib
import json
from pathlib import Path

from qcpreference.datasets import synth


def test_synth_scale_and_reproducibility(tmp_path):
    a = synth.synthesize(tmp_path / "a", 20260101, 300)
    b = synth.synthesize(tmp_path / "b", 20260101, 300)
    assert (a["findings"], a["pairs"], a["binary"], a["clauses"]) == (300, 80, 40, 12)
    assert a["defect_types"] >= 8 and a["depts"] >= 6
    digests = []
    for folder in ("a", "b"):
        digest = hashlib.sha256()
        for name in ("findings.json", "preferences.json", "clauses.json"):
            digest.update((tmp_path / folder / name).read_bytes())
        digests.append(digest.hexdigest())
    assert digests[0] == digests[1]


def test_variants_and_no_patient_fields(tmp_path):
    stats = synth.synthesize(tmp_path / "v", 7, 6)
    variants = tmp_path / "v" / "variants"
    for name in ("cold_start.json", "model_unreachable.json", "missing_finding_id.json",
                 "mixed_encoding.csv", "fullwidth.json", "null_values.json",
                 "long_field.json", "illegal_transition.json"):
        assert (variants / name).exists(), f"缺分支变体 {name}"
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in variants.glob("*.json"))
    for forbidden in ("患者姓名", "住院号", "身份证"):
        assert forbidden not in blob
    assert stats["files"]


def test_no_network_calls(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("合成器不得出网")
    monkeypatch.setattr("socket.socket.connect", forbidden)
    stats = synth.synthesize(tmp_path / "offline", 1, 4)
    assert stats["findings"] == 4
