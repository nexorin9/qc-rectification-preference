from qcpreference.metrics import build_batch_score, group_summary, lcs_length, rouge_l, tokenize


def test_rouge_l_gold_values():
    assert tokenize("病历质控缺陷整改")  # jieba 可用
    assert lcs_length(["a", "b", "c"], ["a", "c"]) == 2
    perfect = rouge_l("病历质控 缺陷 整改", "病历质控 缺陷 整改")
    assert perfect["f1"] == 1.0
    half = rouge_l("甲 乙 丙 丁", "甲 乙")
    assert 0 < half["recall"] < 1 and half["precision"] == 1.0
    assert rouge_l("", "")["f1"] == 0.0


def test_batch_score_group_consistency():
    records = [
        {"finding_id": "F1", "dept_code": "D01", "defect_type": "首程缺项", "draft_text": "缺什么：缺项",
         "candidate_pick": "a", "status": "drafted", "similarity_grade": "high",
         "extra": {"director_verdict": "accepted", "expected_side": "a", "empty_talk": True}},
        {"finding_id": "F2", "dept_code": "D01", "defect_type": "首程缺项", "draft_text": "怎么改：补齐",
         "candidate_pick": "b", "status": "drafted", "similarity_grade": "none", "extra": {}},
    ]
    score = build_batch_score(records)
    assert len(score["items"]) == 2
    assert score["metrics"]["pick_hit_denominator"] == 1
    assert score["metrics"]["pick_hit_rate"] == 1.0
    assert score["metrics"]["empty_talk_repetition_rate"] == 0.5
    groups = group_summary(score["items"])
    assert groups["dept_code"][0]["count"] == 2
    assert groups["defect_type"][0]["mean_rouge_l_f1"] >= 0.0
