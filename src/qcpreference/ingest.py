"""清单导入前置清洗：编码混编 · 全半角 · 空值脏行 · 超长字段 · 生僻字。"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from openpyxl import load_workbook

from .models import Finding

ENCODINGS = ("utf-8-sig", "utf-8", "gbk", "gb18030")
MAX_DESC = 2000
ID_FIELDS = ("finding_id", "dept_code", "defect_type", "rule_code", "iso_week", "verdict")


@dataclass
class ImportResult:
    findings: List[Finding] = field(default_factory=list)
    skipped: List[Dict[str, str]] = field(default_factory=list)
    encodings: List[str] = field(default_factory=list)
    header_mismatch: bool = False
    truncated: int = 0

    def as_dict(self) -> Dict[str, Any]:
        return {"rows": len(self.findings), "skipped": len(self.skipped),
                "encodings": sorted(set(self.encodings)), "header_mismatch": self.header_mismatch,
                "truncated": self.truncated}


def decode_bytes(raw: bytes) -> tuple[str, str]:
    for enc in ENCODINGS:
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("gb18030", errors="replace"), "gb18030:replace"


def normalize_text(text: str) -> str:
    """仅归一只作用于描述文本；标识字段保持原样。"""
    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = normalized.replace("\u00a0", " ")
    return re.sub(r"\s+", " ", normalized).strip()


def normalize_ids(raw: Dict[str, Any]) -> Dict[str, Any]:
    result = dict(raw)
    for key in ID_FIELDS:
        result[key] = str(raw.get(key) or "").strip()
    return result


def _from_rows(data_rows: List[List[str]], header_mismatch: bool) -> ImportResult:
    result = ImportResult(header_mismatch=header_mismatch)
    expected = list(Finding.__dataclass_fields__.keys())
    header = [h.strip().lstrip("\ufeff") for h in data_rows[0]] if data_rows else []
    has_header = all(h in header for h in ("finding_id", "defect_type")) or header_mismatch
    rows = data_rows[1:] if has_header else data_rows
    for index, values in enumerate(rows, start=1):
        padded = list(values) + [""] * (max(len(expected), len(values)) - len(values))
        raw = {h: padded[i] for i, h in enumerate(expected)}
        if has_header:
            for i, h in enumerate(header):
                if h in expected and i < len(values):
                    raw[h] = values[i]
        clean = normalize_ids(raw)
        desc_raw = str(raw.get("defect_desc") or "")
        clean["defect_desc"] = normalize_text(desc_raw)
        if len(clean["defect_desc"]) > MAX_DESC:
            digest = hashlib.sha256(desc_raw.encode("utf-8")).hexdigest()
            clean["defect_desc"] = clean["defect_desc"][:MAX_DESC] + f"…[truncated:{digest[:16]}]"
            result.truncated += 1
        finding = Finding.from_dict(clean)
        if not finding.is_complete:
            result.skipped.append({"row": str(index), "finding_id": finding.finding_id,
                                   "reason": ";".join(finding.flags)})
        result.findings.append(finding)
    return result


def load_findings(path: str | Path, limit: Optional[int] = None) -> ImportResult:
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        values = [[("" if c is None else str(c)) for c in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
        return _from_rows(values[:limit + 1] if limit else values, header_mismatch=False)
    text, enc = decode_bytes(path.read_bytes())
    reader = csv.reader(io.StringIO(text))
    data = [row for row in reader if any(str(c).strip() for c in row)]
    if limit:
        data = data[:limit + 1]
    result = _from_rows(data, header_mismatch=False)
    result.encodings.append(enc)
    return result


def from_dicts(items: List[Dict[str, Any]]) -> ImportResult:
    result = ImportResult()
    for index, raw in enumerate(items, start=1):
        clean = normalize_ids(raw)
        raw_desc = str(raw.get("defect_desc") or "")
        clean["defect_desc"] = normalize_text(raw_desc)
        if len(clean["defect_desc"]) > MAX_DESC:
            clean["defect_desc"] = clean["defect_desc"][:MAX_DESC] + "[truncated]"
            result.truncated += 1
        finding = Finding.from_dict(clean)
        if not finding.is_complete:
            result.skipped.append({"row": str(index), "finding_id": finding.finding_id,
                                   "reason": ";".join(finding.flags)})
        result.findings.append(finding)
    return result
