from qcpreference.similarity import compare

NEG = [{"id": 1, "finding_id": "F1", "text": "缺什么：记录缺项。怎么改：补齐并复核。限期：本周内。",
        "dept_code": "D01", "defect_type": "首程缺项"}]


def test_high_medium_none_and_explainable_hit():
    high = compare(NEG[0]["text"], NEG)
    assert high["grade"] == "high" and high["hit"]["matched_sample_id"] == 1
    assert high["hit"]["matched_snippet"] and "相似度" in high["readable"]
    medium = compare("缺什么：记录缺项。怎么改：补齐并复核。限期：本周。", NEG)
    assert medium["grade"] in ("medium", "high")
    none = compare("完全不同的措辞", NEG)
    assert none["grade"] == "none" and none["hit"] is None


def test_configurable_threshold_and_empty_negatives():
    strict = compare(NEG[0]["text"], NEG, threshold=0.999, high=1.001)
    assert strict["grade"] in ("medium", "none")
    assert compare("任意正文", [])["grade"] == "none"
