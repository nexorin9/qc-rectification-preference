"""偏好样例存储：只增不改。判定历史不可覆盖，只能追加。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .. import storage
from ..models import content_key

PAIR_COLUMNS = ("id", "prompt", "chosen_text", "rejected_text", "finding_id",
                "defect_type", "dept_code", "label", "label_source", "created_at")
BINARY_COLUMNS = ("id", "prompt", "completion", "label", "finding_id",
                  "defect_type", "dept_code", "label_source", "content_hash", "created_at")


class PreferenceStore:
    """对外只暴露 insert / select 语义，不提供改写入口。"""

    def __init__(self) -> None:
        storage.init_db()

    def insert_pair(self, prompt: str, chosen_text: str, rejected_text: str, *,
                    finding_id: str, defect_type: str = "", dept_code: str = "",
                    label_source: str = "批量回流") -> int:
        digest = content_key(chosen_text + "|" + rejected_text)
        existing = storage.row(
            "SELECT id FROM preference_pairs WHERE finding_id=? AND prompt=?",
            (finding_id, prompt or digest),
        )
        if existing:
            return int(existing["id"])
        with storage.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO preference_pairs(prompt,chosen_text,rejected_text,finding_id,defect_type,"
                "dept_code,label,label_source) VALUES(?,?,?,?,?,?,?,?)",
                (prompt or digest, chosen_text, rejected_text, finding_id, defect_type,
                 dept_code, "chosen|rejected", label_source),
            )
            sample_id = int(cur.lastrowid)
        self.log_evolution(finding_id, "paired", str(sample_id))
        return sample_id

    def insert_binary(self, prompt: str, completion: str, label: str, *,
                      finding_id: str, defect_type: str = "", dept_code: str = "",
                      label_source: str = "批量回流", content_hash: str = "") -> int:
        digest = content_hash or content_key(prompt + "|" + completion + "|" + label)
        existing = storage.row(
            "SELECT id FROM preference_binary WHERE finding_id=? AND content_hash=?",
            (finding_id, digest),
        )
        if existing:
            return int(existing["id"])
        with storage.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO preference_binary(prompt,completion,label,finding_id,defect_type,"
                "dept_code,label_source,content_hash) VALUES(?,?,?,?,?,?,?,?)",
                (prompt, completion, label, finding_id, defect_type, dept_code, label_source, digest),
            )
            sample_id = int(cur.lastrowid)
        self.log_evolution(finding_id, label, str(sample_id))
        return sample_id

    def log_evolution(self, finding_id: str, verdict: str, sample_id: str) -> None:
        storage.insert_many(
            "INSERT INTO preference_evolution(source_finding_id,verdict,sample_id) VALUES(?,?,?)",
            [(finding_id, verdict, sample_id)],
        )

    def query_by_finding(self, finding_id: str) -> Dict[str, List[dict]]:
        return {
            "pairs": storage.rows("SELECT * FROM preference_pairs WHERE finding_id=? ORDER BY id", (finding_id,)),
            "binary": storage.rows("SELECT * FROM preference_binary WHERE finding_id=? ORDER BY id", (finding_id,)),
        }

    def query_by_type_dept(self, defect_type: str, dept_code: str) -> Dict[str, List[dict]]:
        pairs = storage.rows(
            "SELECT * FROM preference_pairs WHERE defect_type=? AND dept_code=? ORDER BY id DESC",
            (defect_type, dept_code),
        )
        binaries = storage.rows(
            "SELECT * FROM preference_binary WHERE defect_type=? AND dept_code=? ORDER BY id DESC",
            (defect_type, dept_code),
        )
        return {"pairs": pairs, "binary": binaries}

    def query_by_range(self, start: str, end: str) -> Dict[str, List[dict]]:
        return {
            "pairs": storage.rows(
                "SELECT * FROM preference_pairs WHERE created_at BETWEEN ? AND ? ORDER BY created_at",
                (start, end),
            ),
            "binary": storage.rows(
                "SELECT * FROM preference_binary WHERE created_at BETWEEN ? AND ? ORDER BY created_at",
                (start, end),
            ),
        }

    def all_pairs(self) -> List[dict]:
        return storage.rows("SELECT * FROM preference_pairs ORDER BY id")

    def all_binary(self) -> List[dict]:
        return storage.rows("SELECT * FROM preference_binary ORDER BY id")

    def evolution(self) -> List[dict]:
        return storage.rows("SELECT * FROM preference_evolution ORDER BY id")

    def counts(self) -> Dict[str, int]:
        return {"pairs": storage.count("preference_pairs"),
                "binary": storage.count("preference_binary"),
                "evolution": storage.count("preference_evolution")}
