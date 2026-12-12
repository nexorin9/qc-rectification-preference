import json

from qcpreference import audit
from qcpreference.summary import RunSummary, build_summary, log_event


def test_summary_fields_and_cross_counts():
    records = [{"status": "drafted", "candidate_pick": "a", "similarity_grade": "high"},
               {"status": "failed", "failure_reason": "QC_AUTH_FAILED", "flags": ["QC_AUTH_FAILED"]}]
    score = {"metrics": {"pick_hit_rate": 0.5}}
    report = build_summary(records, score, audit.totals(), writebacks=1)
    data = report.to_dict()
    for key in ("total", "drafted", "picked", "failed", "failures", "pick_hit_rate",
                "similarity_high", "writebacks", "model_calls"):
        assert key in data
    assert data["total"] == 2 and data["failed"] == 1 and data["similarity_high"] == 1
    assert data["failures"]["QC_AUTH_FAILED"] == 1
    assert report.text().startswith("总条数 2")


def test_structured_log_has_no_credentials():
    line = log_event("batch_done", "F1", 120, "ok")
    assert json.loads(line)["event"] == "batch_done"
    assert "Bearer" not in line and "QC_API_TOKEN" not in line
