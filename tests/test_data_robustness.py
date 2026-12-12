import csv

from qcpreference.ingest import decode_bytes, load_findings, normalize_text


def test_encodings_and_identifier_preserved(tmp_path):
    path = tmp_path / "mixed.csv"
    path.write_bytes("finding_id,dept_code,defect_type,defect_desc\nF1,D01,首程缺项,中文描述\n".encode("gbk"))
    text, enc = decode_bytes(path.read_bytes())
    assert enc == "gbk"
    result = load_findings(path)
    assert result.encodings == ["gbk"]
    assert result.findings[0].finding_id == "F1" and result.findings[0].dept_code == "D01"


def test_fullwidth_null_long_and_rare_char(tmp_path):
    path = tmp_path / "dirty.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["finding_id", "dept_code", "defect_type", "defect_desc"])
        writer.writerow(["F2", "D01", "首程缺项", "２０２６ 年　首程记录　需补齐"])
        writer.writerow(["", "D01", "首程缺项", "缺编号"])
        writer.writerow(["F3", "D01", "首程缺项", "龘靐齉" * 10])
        writer.writerow(["F4", "D01", "首程缺项", "质控描述" * 700])
    result = load_findings(path)
    assert result.findings[0].defect_desc.startswith("2026 年 首程记录")
    assert result.findings[1].finding_id == "" and not result.findings[1].is_complete
    assert any(s["reason"].startswith("incomplete:") for s in result.skipped)
    assert result.findings[2].defect_desc.startswith("龘靐齉")
    assert result.truncated >= 1 and "[truncated:" in result.findings[3].defect_desc


def test_normalize_only_description():
    assert normalize_text("ＡＢＣ　１２３") == "ABC 123"
