"""运维通道：doctor / batch / replay。不 import 任何界面模块，可在无头环境运行。"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, List, Optional

from . import artifacts, audit, clauses, storage, summary
from .config import Config
from .datasets import synth
from .drafter import Drafter
from .errors import QCPError
from .ingest import from_dicts, load_findings
from .metrics import build_batch_score
from .model_gateway import ProviderGateway
from .models import Finding
from .preference.store import PreferenceStore
from .priority import distribution, rank, top_types
from .qc_client import QCClient
from .workflow import BatchRunner

EXIT_OK, EXIT_ARGS, EXIT_PRECONDITION, EXIT_FAILURES = 0, 2, 3, 4


def _check(name: str, ok: bool, hint: str) -> None:
    print(f"[{'通过' if ok else '未通过'}] {name}" + ("" if ok else f" → 下一步：{hint}"))


def doctor(config: Optional[Config] = None) -> int:
    config = config or Config.from_env()
    _check("QC_BASE_URL 已设置", bool(config.qc_base_url), "设置院内质控系统根地址 QC_BASE_URL")
    _check("QC_API_TOKEN 已设置（不显示值）", bool(config.qc_api_token), "由院内统一配置下发 QC_API_TOKEN")
    _check("QC_LLM_BASE_URL 已设置", bool(config.llm_base_url), "设置 OpenAI 兼容端点 QC_LLM_BASE_URL")
    _check("QC_LLM_API_KEY 已设置（不显示值）", bool(config.llm_api_key), "由院内统一配置下发 QC_LLM_API_KEY")
    _check("QC_LLM_MODEL 已设置", bool(config.llm_model), "设置院内模型标识 QC_LLM_MODEL")
    _check("条款字典非空", clauses.clause_count() > 0, "在界面导入院内《病历质控评分细则》或运行合成器")
    store = PreferenceStore()
    counts = store.counts()
    _check("偏好池非空", counts["pairs"] + counts["binary"] > 0, "先在界面回流主任判定或粘一条批注")
    _check("模型端点可达", False if not config.model_ready else True,
           "模型未就绪时不发探测请求；先补齐 QC_LLM_* 配置")
    print("检查完成：凭据值不会被打印，也不回落到本地替身。")
    return EXIT_OK if config.qc_connected and config.model_ready else EXIT_PRECONDITION


def _load_batch_findings(args: argparse.Namespace, config: Config) -> List[Finding]:
    if args.input:
        return load_findings(args.input, limit=args.limit).findings
    if config.qc_connected:
        client = QCClient(config)
        return client.fetch_findings(args.dept_code, args.iso_week)
    sample = Path("data/synth/findings.jsonl")
    if not sample.exists():
        synth.synthesize("data/synth", args.seed, max(args.limit or 300, 300))
    items = [json.loads(line) for line in sample.read_text(encoding="utf-8").splitlines() if line.strip()]
    return from_dicts(items[:args.limit]).findings


def _run(args: argparse.Namespace, *, replay: bool = False) -> int:
    config = Config.from_env()
    out_dir = Path(args.out or config.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dept, week = args.dept_code, args.iso_week
    drafts = artifacts.drafts_path(out_dir, dept, week)
    findings = _load_batch_findings(args, config)
    if replay and not drafts.exists():
        print("无可续跑的 drafts.jsonl，请先执行 batch。", file=sys.stderr)
        return EXIT_PRECONDITION
    store = PreferenceStore()
    if clauses.clause_count() == 0:
        seed_file = Path("data/synth/clauses.json")
        if seed_file.exists():
            clauses.import_seeds(json.loads(seed_file.read_text(encoding="utf-8")))
    gateway = ProviderGateway(config)
    drafter = Drafter(gateway, store)
    runner = BatchRunner(lambda finding, key: drafter.draft_one(finding, key),
                         drafts_path=drafts, iso_week=week)
    records = runner.run(findings, resume=True)
    ranked = rank(records)
    ranks = {str(r["finding_id"]): int(r["priority_rank"]) for r in ranked}
    for record in records:
        record.priority_rank = ranks.get(record.finding_id, 0)
    score = build_batch_score([r.to_dict() for r in records])
    score["distribution"] = distribution(ranked)
    score["top_defect_types"] = top_types(ranked)
    artifacts.write_batch_score(score, artifacts.batch_score_path(out_dir, dept, week))
    guarded = [r for r in records if not r.cited_rule_code or any(
        ref["code"] == r.cited_rule_code for ref in clauses.refs_for(r.finding_id))]
    artifacts.export_xlsx(guarded, artifacts.xlsx_path(out_dir, dept, week), ranks)
    report = summary.build_summary([r.to_dict() for r in records], score,
                                   audit.totals(), writebacks=0)
    print(report.text())
    print(f"产物：{drafts} / {artifacts.batch_score_path(out_dir, dept, week)} / "
          f"{artifacts.xlsx_path(out_dir, dept, week)}")
    return EXIT_FAILURES if report.failed else EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qcpreference", description="病历质控整改意见择优系统运维通道")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="环境与连通性自检")
    batch = sub.add_parser("batch", help="批跑一批缺陷")
    for name in ("batch",):
        p = sub.choices[name]
        p.add_argument("--dept-code", default="D01")
        p.add_argument("--iso-week", default="2026W45")
        p.add_argument("--limit", type=int, default=50)
        p.add_argument("--seed", type=int, default=20260101)
        p.add_argument("--input", default="", help="院内导出的 .xlsx/.csv 缺陷清单")
        p.add_argument("--out", default="", help="产物目录，默认 out/")
    replay = sub.add_parser("replay", help="从 drafts.jsonl 断点续跑")
    replay.add_argument("--dept-code", default="D01")
    replay.add_argument("--iso-week", default="2026W45")
    replay.add_argument("--limit", type=int, default=50)
    replay.add_argument("--seed", type=int, default=20260101)
    replay.add_argument("--input", default="")
    replay.add_argument("--out", default="")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "doctor":
        return doctor()
    if args.command == "batch":
        return _run(args)
    if args.command == "replay":
        return _run(args, replay=True)
    return EXIT_ARGS


if __name__ == "__main__":
    raise SystemExit(main())
