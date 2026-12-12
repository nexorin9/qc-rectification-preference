#!/usr/bin/env python3
"""一条命令跑通主路径：读清单 → 起草 → 择优 → 确认 → 回写 → 三件产物。

外部调用由 tests/stubs/ 的协议替身承载（仅测试层，不是默认启动路径）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from qcpreference import artifacts, audit, clauses, storage, summary  # noqa: E402
from qcpreference.config import Config  # noqa: E402
from qcpreference.datasets import synth  # noqa: E402
from qcpreference.drafter import Drafter  # noqa: E402
from qcpreference.ingest import from_dicts  # noqa: E402
from qcpreference.metrics import build_batch_score  # noqa: E402
from qcpreference.model_gateway import ProviderGateway  # noqa: E402
from qcpreference.preference.store import PreferenceStore  # noqa: E402
from qcpreference.priority import rank  # noqa: E402
from qcpreference.qc_client import QCClient  # noqa: E402
from qcpreference.workflow import BatchRunner  # noqa: E402
from tests.stubs.openai_stub import make_openai_transport  # noqa: E402
from tests.stubs.qc_stub import make_qc_transport  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="端到端主路径回归（测试层替身）")
    parser.add_argument("--out", default=str(ROOT / "out" / "e2e"))
    parser.add_argument("--count", type=int, default=6)
    parser.add_argument("--seed", type=int, default=20260101)
    parser.add_argument("--interrupt-at", type=int, default=0, help="模拟中断，仅处理前 N 条后停")
    args = parser.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # 回归脚本每次从干净运行态开始；否则旧幂等回执会让重跑变成 deduped，
    # 计数断言误判为失败。断点续跑仍在同一进程内由 --interrupt-at 覆盖。
    for stale in (
        out / "audit.db",
        artifacts.drafts_path(out, "D01", "2026W45"),
        artifacts.batch_score_path(out, "D01", "2026W45"),
        artifacts.xlsx_path(out, "D01", "2026W45"),
    ):
        if stale.exists():
            stale.unlink()
    os.environ["QCP_DB_PATH"] = str(out / "audit.db")
    storage._local.conn = None
    storage.init_db()

    generated = synth.synthesize(out / "data", args.seed, args.count)
    findings = from_dicts(generated and json.loads((out / "data" / "findings.json").read_text(encoding="utf-8"))).findings
    prefs = json.loads((out / "data" / "preferences.json").read_text(encoding="utf-8"))
    clauses.import_seeds(json.loads((out / "data" / "clauses.json").read_text(encoding="utf-8")))

    store = PreferenceStore()
    for pair in prefs["pairs"]:
        store.insert_pair(pair["prompt"], pair["chosen_text"], pair["rejected_text"],
                          finding_id=pair["finding_id"], defect_type=pair["defect_type"],
                          dept_code=pair["dept_code"])
    for binary in prefs["binary"]:
        store.insert_binary(binary["prompt"], binary["completion"], binary["label"],
                            finding_id=binary["finding_id"], defect_type=binary["defect_type"],
                            dept_code=binary["dept_code"])

    counters: dict[str, int] = {}
    config = Config(qc_base_url="http://stub.invalid", qc_api_token="stub-token",
                    llm_base_url="http://stub.invalid", llm_api_key="stub-key",
                    llm_model="stub-model", llm_timeout=5.0, llm_max_retries=0,
                    out_dir=str(out))
    gateway = ProviderGateway(config, transport=make_openai_transport(counters), request_id_prefix="e2e")
    qc = QCClient(config, transport=make_qc_transport([f.to_dict() for f in findings], counters),
                  request_id_prefix="e2e")
    drafts = artifacts.drafts_path(out, "D01", "2026W45")
    stopped = {"n": 0}

    def should_stop():
        return bool(args.interrupt_at and stopped["n"] >= args.interrupt_at)

    def progress(event):
        if event.get("finding_id"):
            stopped["n"] += 1
        print(json.dumps({"event": "progress", **event}, ensure_ascii=False))

    runner = BatchRunner(lambda f, key: Drafter(gateway, store).draft_one(f, key),
                         drafts_path=drafts, iso_week="2026W45", progress_cb=progress,
                         should_stop=should_stop if args.interrupt_at else None)
    records = runner.run(findings, resume=True)
    if args.interrupt_at:
        runner2 = BatchRunner(lambda f, key: Drafter(gateway, store).draft_one(f, key),
                              drafts_path=drafts, iso_week="2026W45")
        records = runner2.run(findings, resume=True)
        assert len(records) == len(findings), "断点续跑后条数不一致"

    ranked = rank(records)
    ranks = {str(r["finding_id"]): int(r["priority_rank"]) for r in ranked}
    score = build_batch_score([r.to_dict() for r in records])
    artifacts.write_batch_score(score, artifacts.batch_score_path(out, "D01", "2026W45"))
    export = artifacts.export_xlsx([r for r in records if r.draft_text],
                                   artifacts.xlsx_path(out, "D01", "2026W45"), ranks)
    from qcpreference import writeback
    writeback_result = writeback.writeback_batch(records, [r.finding_id for r in records if r.draft_text],
                                                 qc, batch_id="e2e")
    report = summary.build_summary([r.to_dict() for r in records], score, audit.totals(),
                                   writebacks=writeback_result["written"])
    print(report.text())
    print(f"drafts={len(artifacts.load_drafts(drafts))} / score_items={len(score['items'])} / "
          f"xlsx={export.name} / writeback={writeback_result['written']} / "
          f"generate={counters.get('generate',0)} / score_calls={counters.get('score',0)} / "
          f"post={counters.get('post',0)}")
    assert len(artifacts.load_drafts(drafts)) == len(findings)
    assert writeback_result["written"] > 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
