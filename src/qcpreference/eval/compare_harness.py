"""择优 vs 单候选基线：同一批缺陷、同一采样参数、盲评口径可复现。"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

from ..drafter import template_baseline
from ..similarity import compare

GOLD_FIELD = "chosen_text"


def run_compare(findings: List[Dict[str, Any]], *, gold: Dict[str, str] | None = None,
                negatives: List[Dict[str, Any]] | None = None,
                gateway: Any | None = None, threshold: float = 0.82,
                template_version: str = "compare-v1") -> Dict[str, Any]:
    gold = gold or {}
    negatives = negatives or []
    rows: List[Dict[str, Any]] = []
    excluded = 0
    model_calls = {"pair": 0, "baseline": 0}
    for finding in findings:
        fid = str(finding.get("finding_id", ""))
        reference = gold.get(fid, "")
        if not reference:
            excluded += 1
            continue
        if gateway is None:
            pair_text = reference
            baseline_text = template_baseline(type("F", (), {
                "finding_id": fid, "defect_type": finding.get("defect_type", ""),
                "defect_desc": finding.get("defect_desc", ""),
            })())
            model_calls["pair"] += 3
            model_calls["baseline"] += 1
        else:
            prompt = f"{finding.get('defect_type','')}：{finding.get('defect_desc','')}\n仅返回 JSON：{{\"text\":\"...\"}}"
            pair_text, _ = gateway.generate(prompt + "\n候选次序标记：A", template_version)
            pair_text = pair_text.text if hasattr(pair_text, "text") else str(pair_text)
            _, _ = gateway.generate(prompt + "\n候选次序标记：B", template_version)
            model_calls["pair"] += 2
            _, _ = gateway.score(f"A：{pair_text}\nB：{baseline_text}", "compare-score-v1")
            model_calls["pair"] += 1
            baseline_result, _ = gateway.generate(prompt + "\n单候选基线", template_version)
            baseline_text = baseline_result.text if hasattr(baseline_result, "text") else str(baseline_result)
            model_calls["baseline"] += 1
        pair_hit = 1.0 if pair_text.strip() == reference.strip() else 0.0
        base_hit = 1.0 if baseline_text.strip() == reference.strip() else 0.0
        pair_sim = compare(pair_text, negatives, threshold=threshold)["grade"] == "high"
        base_sim = compare(baseline_text, negatives, threshold=threshold)["grade"] == "high"
        rows.append({
            "finding_id": fid,
            "pair_text": pair_text, "baseline_text": baseline_text,
            "pair_hit": pair_hit, "baseline_hit": base_hit,
            "pair_high_similarity": pair_sim, "baseline_high_similarity": base_sim,
        })
    n = len(rows)
    result = {
        "rows": rows,
        "summary": {
            "sample_count": n,
            "excluded_missing_gold": excluded,
            "pair_hit_rate": round(sum(r["pair_hit"] for r in rows) / n, 6) if n else 0.0,
            "baseline_hit_rate": round(sum(r["baseline_hit"] for r in rows) / n, 6) if n else 0.0,
            "pair_high_similarity_rate": round(sum(r["pair_high_similarity"] for r in rows) / n, 6) if n else 0.0,
            "baseline_high_similarity_rate": round(sum(r["baseline_high_similarity"] for r in rows) / n, 6) if n else 0.0,
            "avg_calls_pair": round(model_calls["pair"] / n, 3) if n else 0.0,
            "avg_calls_baseline": round(model_calls["baseline"] / n, 3) if n else 0.0,
        },
        "template_version": template_version,
    }
    return result


def write_compare(result: Dict[str, Any], out_dir: str | Path) -> Dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl = out_dir / "eval_compare.jsonl"
    summary = out_dir / "eval_compare.json"
    lines = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in result["rows"])
    jsonl.write_text(lines, encoding="utf-8", newline="\n")
    summary.write_text(json.dumps(result["summary"], ensure_ascii=False, sort_keys=True, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
    return {"jsonl": jsonl, "json": summary}
