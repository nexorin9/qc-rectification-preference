import httpx
import pytest

from qcpreference.config import Config
from qcpreference.errors import ErrorCode, QCPError
from qcpreference.qc_client import QCClient, idempotency_key
from tests.stubs.qc_stub import make_qc_transport


def cfg():
    return Config(qc_base_url="http://qc.invalid", qc_api_token="fake-token",
                  llm_base_url="", llm_api_key="", llm_model="")


def test_fetch_and_incomplete():
    counters = {}
    client = QCClient(cfg(), transport=make_qc_transport(
        [{"finding_id": "F1", "dept_code": "D01", "defect_type": "首程缺项", "defect_desc": "缺项"}], counters))
    rows = client.fetch_findings("D01", "2026W45")
    assert len(rows) == 1 and rows[0].is_complete
    assert client.fetch_findings("D01", "2026W45")[0].finding_id == "F1"
    assert counters["get"] == 2


def test_error_categories_and_retry():
    for status, code, retries in ((401, ErrorCode.QC_AUTH_FAILED, 0),
                                  (200, ErrorCode.QC_SCHEMA_MISMATCH, 0),
                                  (500, ErrorCode.QC_SERVICE_UNAVAILABLE, 2)):
        counters = {}
        if status == 200:
            def handler(request):
                counters["get"] = counters.get("get", 0) + 1
                return httpx.Response(200, json={"unexpected": 1})
            transport = httpx.MockTransport(handler)
        else:
            transport = make_qc_transport([], counters, status=status)
        client = QCClient(cfg(), transport=transport)
        with pytest.raises(QCPError) as exc:
            client.fetch_findings("D01", "2026W45")
        assert exc.value.code == code
        assert client.retry_counts[-1] <= 2
        if status == 401:
            assert client.retry_counts[-1] == 0


def test_writeback_idempotency_and_fields():
    counters = {}
    client = QCClient(cfg(), transport=make_qc_transport([], counters))
    payload = {"finding_id": "F1", "dept_code": "D01", "defect_type": "首程缺项",
               "draft_text": "缺什么：缺项。怎么改：补齐。限期：本周。", "cited_rule_code": "",
               "source_ref": [], "candidate_pick": "a", "model_confidence_hint": 0.8,
               "status": "confirmed", "iso_week": "2026W45"}
    first = client.write_rectification(payload)
    second = client.write_rectification(payload)
    assert first["receipt_id"] == second["receipt_id"]
    assert counters["post"] == 2  # 客户端每次发请求，幂等由对端与本地回执共同保证
    assert first["key"] == idempotency_key("D01", "F1", "2026W45")


def test_no_credentials_hardcoded():
    import inspect
    from qcpreference import qc_client
    source = inspect.getsource(qc_client)
    assert "QC_API_TOKEN" in source
    assert "Bearer fake" not in source
