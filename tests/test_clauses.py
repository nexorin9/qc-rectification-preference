import inspect

from qcpreference import clauses


def test_factory_empty_and_import_versions(tmp_path):
    assert clauses.clause_count() == 0
    csv = tmp_path / "clauses.csv"
    csv.write_text("code,text,version,source,applies_to,basis\n"
                   "CL-1,按细则补齐记录,1,院内细则,首程缺项,院内评分细则2026版\n", encoding="utf-8")
    result = clauses.import_from_file(csv)
    assert result["imported"] == 1 and clauses.clause_count() == 1
    csv.write_text("code,text,version,source,applies_to,basis\n"
                   "CL-1,按细则补齐记录（修订）,2,院内细则,首程缺项,院内评分细则2026版\n", encoding="utf-8")
    clauses.import_from_file(csv)
    assert clauses.latest("CL-1")["version"] == 2
    assert [v["version"] for v in clauses.version_history("CL-1")] == [1, 2]


def test_header_mismatch_and_phi_reject(tmp_path):
    csv = tmp_path / "bad.csv"
    csv.write_text("编号,内容\nCL-2,患者姓名：张三 未写记录\n", encoding="utf-8")
    result = clauses.import_from_file(csv)
    assert result["header_mismatch"] is True
    assert result["rejected"][0]["reason"] == "patient_identifier"
    assert clauses.clause_count() == 0


def test_no_hardcoded_clause_in_product_code():
    source = inspect.getsource(clauses)
    assert "医保违规负面清单.md" not in source
    assert "CL-1" not in source
