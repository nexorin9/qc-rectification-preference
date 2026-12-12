"""条款字典：出厂为空、院内导入、版本快照、无 basis 不引用。"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from openpyxl import load_workbook

from . import storage
from .phi import contains_phi
from .storage import rows

HEADERS = ("code", "text", "version", "source", "applies_to", "basis")


def clause_count() -> int:
    return storage.count("clauses")


def _read_table(path: str | Path) -> tuple[List[Dict[str, str]], bool]:
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        values = [[("" if c is None else str(c)) for c in row] for row in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        raw = path.read_bytes()
        text = None
        for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("条款文件编码无法识别")
        values = [next(csv.reader([line])) for line in text.splitlines() if line.strip()]
    if not values:
        return [], False
    header = [v.strip().lstrip("\ufeff") for v in values[0]]
    matched = all(h in header for h in HEADERS[:4])
    records: List[Dict[str, str]] = []
    for index, row in enumerate(values[1:], start=1):
        padded = list(row) + [""] * (len(HEADERS) - len(row))
        record = {h: str(padded[i]).strip() for i, h in enumerate(HEADERS)}
        if matched:
            for i, h in enumerate(HEADERS):
                if h in header:
                    record[h] = str(row[header.index(h)]).strip()
        record["_row"] = str(index)
        records.append(record)
    return records, not matched


def import_from_file(path: str | Path) -> Dict[str, Any]:
    records, header_mismatch = _read_table(path)
    rejected: List[Dict[str, str]] = []
    accepted: List[Dict[str, str]] = []
    for rec in records:
        if contains_phi(rec.get("text", "")) or contains_phi(rec.get("source", "")):
            rejected.append({"row": rec["_row"], "reason": "patient_identifier"})
            continue
        if not rec.get("code") or not rec.get("basis"):
            rejected.append({"row": rec["_row"], "reason": "missing_code_or_basis"})
            continue
        accepted.append(rec)
    versions: Dict[str, int] = {}
    for rec in rows("SELECT code, MAX(version) AS v FROM clauses GROUP BY code"):
        versions[str(rec["code"])] = int(rec["v"])
    with storage.transaction() as conn:
        for rec in accepted:
            code = rec["code"]
            next_version = versions.get(code, 0) + 1
            versions[code] = next_version
            conn.execute(
                "INSERT INTO clauses(code,text,version,source,applies_to,basis) VALUES(?,?,?,?,?,?)",
                (code, rec["text"], next_version, rec["source"], rec.get("applies_to", ""), rec["basis"]),
            )
            conn.execute(
                "INSERT INTO clause_versions(code,version,text,source,applies_to,basis) VALUES(?,?,?,?,?,?)",
                (code, next_version, rec["text"], rec["source"], rec.get("applies_to", ""), rec["basis"]),
            )
    return {"imported": len(accepted), "rejected": rejected, "header_mismatch": header_mismatch,
            "versions": versions}


def import_seeds(items: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """导入合成/院内的 JSON 条款种子；basis 为空者一律拒绝。"""
    accepted = []
    rejected = []
    for item in items:
        if not item.get("code") or not item.get("basis"):
            rejected.append({"row": str(item.get("code", "")), "reason": "missing_code_or_basis"})
            continue
        if contains_phi(str(item.get("text", ""))):
            rejected.append({"row": str(item.get("code", "")), "reason": "patient_identifier"})
            continue
        accepted.append({
            "code": str(item["code"]), "text": str(item.get("text", "")),
            "version": str(item.get("version", "1")), "source": str(item.get("source", "院内导入")),
            "applies_to": str(item.get("applies_to", "")), "basis": str(item["basis"]),
        })
    versions: Dict[str, int] = {}
    for rec in rows("SELECT code, MAX(version) AS v FROM clauses GROUP BY code"):
        versions[str(rec["code"])] = int(rec["v"])
    with storage.transaction() as conn:
        for rec in accepted:
            code = rec["code"]
            next_version = versions.get(code, 0) + 1
            versions[code] = next_version
            conn.execute(
                "INSERT INTO clauses(code,text,version,source,applies_to,basis) VALUES(?,?,?,?,?,?)",
                (code, rec["text"], next_version, rec["source"], rec["applies_to"], rec["basis"]),
            )
            conn.execute(
                "INSERT INTO clause_versions(code,version,text,source,applies_to,basis) VALUES(?,?,?,?,?,?)",
                (code, next_version, rec["text"], rec["source"], rec["applies_to"], rec["basis"]),
            )
    return {"imported": len(accepted), "rejected": rejected, "header_mismatch": False,
            "versions": versions}


def latest(code: str) -> Optional[dict]:
    return storage.row("SELECT * FROM clauses WHERE code=? ORDER BY version DESC LIMIT 1", (code,))


def version_history(code: str) -> List[dict]:
    return storage.rows("SELECT * FROM clause_versions WHERE code=? ORDER BY version", (code,))


def match(defect_type: str, rule_code: str = "") -> tuple[List[dict], str]:
    """rule_code 精确优先；其次 defect_type + applies_to；无命中不臆造条款号。"""
    if rule_code:
        exact = storage.rows("SELECT * FROM clauses WHERE code=? AND basis<>'' ORDER BY version DESC", (rule_code,))
        if exact:
            return [dict(x) for x in exact], "rule_code_exact"
    candidates = storage.rows(
        "SELECT * FROM clauses WHERE basis<>'' AND (applies_to=? OR applies_to='' OR applies_to LIKE ?) "
        "ORDER BY version DESC", (defect_type, f"%{defect_type}%"),
    )
    if candidates:
        return [dict(x) for x in candidates], "defect_type_applies_to"
    return [], "no_clause_matched"


def register_ref(finding_id: str, clause: Dict[str, Any]) -> None:
    storage.insert_many(
        "INSERT INTO clause_refs(finding_id,code,version) VALUES(?,?,?)",
        [(finding_id, str(clause.get("code", "")), int(clause.get("version", 0)))],
    )


def refs_for(finding_id: str) -> List[dict]:
    return storage.rows("SELECT * FROM clause_refs WHERE finding_id=? ORDER BY created_at, code", (finding_id,))
