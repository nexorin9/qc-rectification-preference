from qcpreference.models import DraftRecord
from qcpreference.priority import IMPACT_WEIGHTS, distribution, impact_weight, rank, score_of, top_types


def rows():
    return [
        DraftRecord(finding_id="F1", dept_code="D01", defect_type="首程缺项", priority_score=0,
                    candidate_pick="a", similarity_grade="high"),
        DraftRecord(finding_id="F2", dept_code="D02", defect_type="查房记录缺项", priority_score=0),
        DraftRecord(finding_id="F3", dept_code="D01", defect_type="首程缺项", priority_score=0,
                    candidate_pick="a"),
    ]


def test_weights_and_stable_rank():
    assert (impact_weight("high"), impact_weight("medium"), impact_weight("low")) == (6, 3, 1)
    assert impact_weight("unknown", IMPACT_WEIGHTS) == 1
    data = rows()
    data[0].extra["recurrence_count"] = 3
    data[0].extra["impact_level"] = "high"
    r1 = rank(data)
    r2 = rank(data)
    assert [x["finding_id"] for x in r1] == [x["finding_id"] for x in r2]
    assert r1[0]["priority_rank"] == 1


def test_distribution_and_top_types():
    ranked = rank(rows())
    for item in ranked:
        item["score"] = item["priority_score"]
        item["recurrence_count"] = 1
    dist = distribution(ranked)
    assert sum(x["count"] for x in dist["defect_type"]) == 3
    assert sum(x["count"] for x in dist["dept_code"]) == 3
    assert len(top_types(ranked, 2)) == 2
