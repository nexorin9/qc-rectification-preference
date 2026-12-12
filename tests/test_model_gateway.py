import httpx
import pytest

from qcpreference import audit
from qcpreference.config import Config
from qcpreference.errors import ErrorCode, QCPError
from qcpreference.model_gateway import ProviderGateway
from tests.stubs.openai_stub import make_openai_transport


def cfg(*, with_key=True, retries=0):
    return Config(qc_base_url="", qc_api_token="", llm_base_url="http://llm.invalid",
                  llm_api_key="key" if with_key else "", llm_model="m", llm_timeout=5.0,
                  llm_max_retries=retries)


def test_generate_score_and_audit():
    counters = {}
    gw = ProviderGateway(cfg(), transport=make_openai_transport(counters))
    draft, req = gw.generate("请起草")
    assert draft.text and req
    score, score_req = gw.score("A/B", "pairwise-score-v1")
    assert score.winner_side == "a"
    assert counters["generate"] == 1 and counters["score"] == 1
    assert audit.by_request_id(req)["schema_ok"] == 1
    assert audit.by_request_id(score_req)["prompt_template_version"] == "pairwise-score-v1"


@pytest.mark.parametrize("kwargs,code", [
    ({"bad_json": True}, ErrorCode.MODEL_PARSE_FAILED),
    ({"status": 500}, ErrorCode.MODEL_UNREACHABLE),
    ({"fail_score": True}, ErrorCode.MODEL_SCHEMA_INVALID),
])
def test_error_paths(kwargs, code):
    counters = {}
    gw = ProviderGateway(cfg(), transport=make_openai_transport(counters, **kwargs))
    with pytest.raises(QCPError) as exc:
        if kwargs.get("fail_score"):
            gw.score("A/B")
        else:
            gw.generate("请起草")
    assert exc.value.code == code
    assert audit.totals()["model_calls"] >= 1


def test_missing_key_fails_closed():
    def forbidden(request):
        raise AssertionError("缺 key 时不得发出任何请求")
    gw = ProviderGateway(cfg(with_key=False), transport=httpx.MockTransport(forbidden))
    with pytest.raises(QCPError) as exc:
        gw.generate("请起草")
    assert exc.value.code == ErrorCode.MODEL_UNREACHABLE
    assert gw.calls == []
