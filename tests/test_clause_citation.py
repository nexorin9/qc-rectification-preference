from qcpreference import clauses


def seed(version="1", basis="院内评分细则2026版"):
    return [{"code": "CL-1", "text": "按细则补齐", "version": version, "source": "院内",
             "applies_to": "首程缺项", "basis": basis}]


def test_match_priority_and_no_basis_gate():
    assert clauses.match("首程缺项", "CL-X")[1] == "no_clause_matched"
    clauses.import_seeds(seed())
    assert clauses.match("首程缺项", "CL-1")[1] == "rule_code_exact"
    assert clauses.match("首程缺项", "")[1] == "defect_type_applies_to"
    clauses.import_seeds([{"code": "CL-NO", "text": "无依据", "version": "1",
                           "source": "未知", "applies_to": "首程缺项", "basis": ""}])
    matched, reason = clauses.match("首程缺项", "CL-NO")
    assert not any(m["code"] == "CL-NO" for m in matched) and reason == "defect_type_applies_to"


def test_version_snapshot_not_overwritten():
    clauses.import_seeds(seed("1"))
    clause = clauses.match("首程缺项", "CL-1")[0][0]
    clauses.register_ref("F1", clause)
    clauses.import_seeds(seed("2"))
    assert clauses.latest("CL-1")["version"] == 2
    assert clauses.refs_for("F1")[0]["version"] == 1
