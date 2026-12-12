from qcpreference.errors import ERROR_MATRIX, ErrorCode, QCPError, classify_http
from qcpreference.summary import build_summary


def test_matrix_codes_and_no_state_advance():
    for code in ("MODEL_UNREACHABLE", "MODEL_TIMEOUT", "MODEL_SCHEMA_INVALID", "QC_AUTH_FAILED",
                 "QC_SCHEMA_MISMATCH", "QC_SERVICE_UNAVAILABLE", "FINDING_INCOMPLETE", "CLAUSE_MISSING"):
        assert code in ERROR_MATRIX
        assert ERROR_MATRIX[code]["state_impact"]
    err = QCPError(ErrorCode.MODEL_UNREACHABLE, "不可达")
    assert "不推进状态" in ERROR_MATRIX[err.code.value]["state_impact"]
    assert classify_http(401).code == ErrorCode.QC_AUTH_FAILED
    assert classify_http(503).retryable is True


def test_degraded_items_not_counted_as_drafted():
    records = [{"status": "failed", "failure_reason": "MODEL_UNREACHABLE", "similarity_grade": "none"},
               {"status": "drafted", "candidate_pick": "a", "similarity_grade": "none"}]
    report = build_summary(records)
    assert report.total == 2 and report.drafted == 1 and report.failed == 1
    assert report.failures["MODEL_UNREACHABLE"] == 1
    assert "起草成功 1" in report.text()


def test_non_json_not_empty_string():
    from qcpreference.config import Config
    from qcpreference.model_gateway import ProviderGateway
    from tests.stubs.openai_stub import make_openai_transport
    gw = ProviderGateway(Config(llm_base_url="http://x.invalid", llm_api_key="k", llm_model="m",
                                llm_timeout=2, llm_max_retries=0),
                         transport=make_openai_transport({}, bad_json=True))
    try:
        gw.generate("p")
    except QCPError as exc:
        assert exc.code == ErrorCode.MODEL_PARSE_FAILED
    else:
        raise AssertionError("非 JSON 必须报错，不能当空串")
