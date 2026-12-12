from qcpreference.eval.compare_harness import run_compare, write_compare

FINDINGS = [{"finding_id": "F1", "defect_type": "首程缺项", "defect_desc": "缺诊疗计划"},
            {"finding_id": "F2", "defect_type": "查房记录缺项", "defect_desc": "缺查房记录"},
            {"finding_id": "F3", "defect_type": "病程记录缺项", "defect_desc": "无金标"}]
GOLD = {"F1": "采纳写法一", "F2": "采纳写法二"}
NEG = [{"id": 1, "text": "采纳写法一", "finding_id": "G1", "dept_code": "D01", "defect_type": "首程缺项"}]


def test_compare_rates_exclusion_and_reproducible(tmp_path):
    a = run_compare(FINDINGS, gold=GOLD, negatives=NEG)
    b = run_compare(FINDINGS, gold=GOLD, negatives=NEG)
    assert a["summary"]["sample_count"] == 2
    assert a["summary"]["excluded_missing_gold"] == 1
    assert a["summary"]["pair_hit_rate"] == 1.0
    assert a["summary"]["baseline_hit_rate"] == 0.0
    assert a["summary"]["pair_high_similarity_rate"] == 0.5
    assert a["summary"]["avg_calls_pair"] == 3.0 and a["summary"]["avg_calls_baseline"] == 1.0
    assert a["rows"] == b["rows"]
    paths = write_compare(a, tmp_path)
    assert paths["jsonl"].exists() and paths["json"].exists()
