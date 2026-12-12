from pathlib import Path

from qcpreference.qc_client import WRITEBODY_FIELDS
from qcpreference.model_gateway import ProviderGateway
from qcpreference.config import Config

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "integration-contracts.md"


def test_contract_doc_matches_code():
    text = DOC.read_text(encoding="utf-8")
    for path in ("/api/v1/findings", "/api/v1/rectification-drafts", "/v1/chat/completions"):
        assert path in text, f"契约文档缺路径 {path}"
    for field in WRITEBODY_FIELDS:
        assert f"`{field}`" in text or f"| {field} |" in text, f"契约文档缺字段 {field}"
    for key in ("QC_BASE_URL", "QC_API_TOKEN", "QC_LLM_BASE_URL", "QC_LLM_API_KEY",
                "QC_LLM_MODEL", "QC_LLM_TIMEOUT", "QC_LLM_MAX_RETRIES"):
        assert key in text
    assert "未实连" in text and "tests/stubs" in text


def test_default_endpoint_not_stub():
    gw = ProviderGateway(Config(llm_base_url="", llm_api_key="", llm_model=""))
    assert "stub" not in gw.endpoint
    assert "example" not in gw.endpoint
