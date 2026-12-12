import inspect

from qcpreference import audit, storage


def test_model_call_lookup_and_failure_audit():
    audit.record_model_call(request_id="req-1", endpoint="/v1/chat/completions", model="m",
                            prompt_template_version="v1", latency_ms=12, retry_count=1,
                            finish_reason="stop", schema_ok=True)
    audit.record_model_call(request_id="req-2", endpoint="/v1/chat/completions", model="m",
                            prompt_template_version="v1", finish_reason="error", schema_ok=False)
    row = audit.by_request_id("req-1")
    assert row["schema_ok"] == 1 and row["retry_count"] == 1
    assert audit.by_request_id("req-2")["schema_ok"] == 0
    assert len(audit.by_batch("batch")) == 0
    audit.record_model_call(request_id="batch:abc", endpoint="/v1/chat/completions", model="m",
                            prompt_template_version="v1")
    assert len(audit.by_batch("batch")) == 1


def test_writeback_audit_no_secrets():
    audit.record_writeback(finding_id="F1", idempotency_key="k", status="confirmed",
                           request_id="r1", response_summary={"id": "R1", "status": "confirmed"})
    row = audit.writeback_rows()[0]
    assert row["response_summary"].find("Authorization") == -1
    assert "R1" in row["response_summary"]
    assert audit.totals()["writebacks"] == 1


def test_no_update_entrypoint():
    source = inspect.getsource(audit).lower()
    assert "update " not in source and "delete " not in source
