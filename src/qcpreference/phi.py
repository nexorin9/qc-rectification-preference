"""患者可识别明细检测：入池与导出前共用的同一道清洗闸门。"""
from __future__ import annotations

import re
from typing import Dict, List

PATTERNS: Dict[str, re.Pattern[str]] = {
    "患者姓名": re.compile(r"(?:患者姓名|病人姓名|姓名)\s*[:：为]?\s*[\u4e00-\u9fa5]{2,4}"),
    "住院号": re.compile(r"(?:住院号|住院流水号|病案号)\s*[:：为#]?\s*[0-9A-Za-z]{6,}"),
    "身份证": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "电话": re.compile(r"(?<![0-9])1[3-9]\d{9}(?![0-9])"),
}


def find_phi(text: str) -> List[Dict[str, object]]:
    """返回命中项；不落命中原文，只落类型与位置，避免把患者明细写进审计。"""
    content = text or ""
    hits: List[Dict[str, object]] = []
    for kind, pattern in PATTERNS.items():
        for match in pattern.finditer(content):
            hits.append({"kind": kind, "start": match.start(), "end": match.end()})
    return hits


def contains_phi(text: str) -> bool:
    return bool(find_phi(text))


def phi_hint(text: str) -> str:
    hits = find_phi(text)
    if not hits:
        return ""
    kinds = sorted({str(h["kind"]) for h in hits})
    return "检测到患者可识别明细（" + "、".join(kinds) + "），请删除后再提交；本地不落此类字段。"
