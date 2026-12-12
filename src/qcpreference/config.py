"""环境变量配置与 fail-closed 判定。凭据永不写日志、不进产物。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

ENV_KEYS = (
    "QC_BASE_URL",
    "QC_API_TOKEN",
    "QC_LLM_BASE_URL",
    "QC_LLM_API_KEY",
    "QC_LLM_MODEL",
    "QC_LLM_TIMEOUT",
    "QC_LLM_MAX_RETRIES",
)


def _read_dotenv() -> Dict[str, str]:
    """轻量 .env 读取：环境变量优先；仅读当前工作目录的 .env。"""
    path = Path.cwd() / ".env"
    if not path.exists():
        return {}
    result: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        if key in ENV_KEYS:
            result[key] = value.strip().strip('"').strip("'")
    return result


def _value(key: str, default: str = "") -> str:
    from_env = os.environ.get(key)
    if from_env is not None:
        return from_env.strip()
    return _read_dotenv().get(key, default).strip()


@dataclass
class Config:
    qc_base_url: str = ""
    qc_api_token: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout: float = 30.0
    llm_max_retries: int = 2
    db_path: str = ""
    out_dir: str = "out"

    @classmethod
    def from_env(cls) -> "Config":
        def as_float(key: str, default: float) -> float:
            try:
                return float(_value(key, str(default)))
            except ValueError:
                return default

        def as_int(key: str, default: int) -> int:
            try:
                return max(0, int(_value(key, str(default))))
            except ValueError:
                return default

        return cls(
            qc_base_url=_value("QC_BASE_URL"),
            qc_api_token=_value("QC_API_TOKEN"),
            llm_base_url=_value("QC_LLM_BASE_URL"),
            llm_api_key=_value("QC_LLM_API_KEY"),
            llm_model=_value("QC_LLM_MODEL"),
            llm_timeout=as_float("QC_LLM_TIMEOUT", 30.0),
            llm_max_retries=as_int("QC_LLM_MAX_RETRIES", 2),
            db_path=os.environ.get("QCP_DB_PATH", ""),
            out_dir=os.environ.get("QCP_OUT_DIR", "out"),
        )

    @property
    def qc_connected(self) -> bool:
        return bool(self.qc_base_url and self.qc_api_token)

    @property
    def model_ready(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key and self.llm_model)

    def missing(self) -> list[str]:
        missing = []
        if not self.qc_base_url:
            missing.append("QC_BASE_URL")
        if not self.qc_api_token:
            missing.append("QC_API_TOKEN")
        for key in ("QC_LLM_BASE_URL", "QC_LLM_API_KEY", "QC_LLM_MODEL"):
            if not getattr(self, {"QC_LLM_BASE_URL": "llm_base_url", "QC_LLM_API_KEY": "llm_api_key", "QC_LLM_MODEL": "llm_model"}[key]):
                missing.append(key)
        return missing

    def public_dict(self) -> dict:
        return {
            "qc_base_url_set": bool(self.qc_base_url),
            "qc_api_token_set": bool(self.qc_api_token),
            "llm_base_url_set": bool(self.llm_base_url),
            "llm_api_key_set": bool(self.llm_api_key),
            "llm_model_set": bool(self.llm_model),
            "llm_timeout": self.llm_timeout,
            "llm_max_retries": self.llm_max_retries,
            "qc_connected": self.qc_connected,
            "model_ready": self.model_ready,
        }
