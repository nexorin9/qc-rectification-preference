# 真实产物样例

本文件所有样例取自 2026-11-30 的真实运行产物（命令见 `docs/RUNBOOK.md`），没有手写编造。

## 1. 逐条草稿 `drafts.jsonl`

来源：`out/e2e/drafts_D01_2026W45.jsonl` 第 1 行（字段略作换行以便阅读，值未改动）。

```json
{
  "finding_id": "F-20260101-0000",
  "dept_code": "D01",
  "defect_type": "首程缺项",
  "draft_text": "缺什么：记录缺项（候选A）。怎么改：责任科室补齐并复核。限期：本周内完成。",
  "cited_rule_code": "DOM-3-1",
  "candidate_pick": "a",
  "candidate_b": "缺什么：记录缺项（候选B）。怎么改：责任科室补齐并复核。限期：本周内完成。",
  "loser_text": "缺什么：记录缺项（候选B）。怎么改：责任科室补齐并复核。限期：本周内完成。",
  "source_ref": ["73", "49", "10"],
  "status": "awaiting_confirm",
  "similarity_grade": "none",
  "template_baseline": false
}
```

关键字段：`draft_text` 只写胜出方；`candidate_pick` 记 `a|b`；`loser_text` 单独留档供复盘；`source_ref` 是可解释的召回样例 ID。

## 2. 批次指标 `batch_score.json`

来源：`out/e2e/batch_score_D01_2026W45.json`（节选）。

```json
{
  "items": [
    {
      "finding_id": "F-20260101-0000",
      "dept_code": "D01",
      "defect_type": "首程缺项",
      "rouge_l": {"lcs": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0},
      "pick_hit": false,
      "status": "awaiting_confirm"
    }
  ],
  "metrics": {
    "pick_hit_rate": 0.0,
    "pick_hit_numerator": 0,
    "pick_hit_denominator": 0,
    "empty_talk_repetition_rate": 0.0,
    "empty_talk_numerator": 0,
    "empty_talk_denominator": 6
  },
  "groups": {"dept_code": [], "defect_type": []}
}
```

口径：`pick_hit_rate` 的分子是「主任采纳且选中预期侧」的条数，分母是带主任判定的条数；本批未注入主任判定，故分母为 0、命中率为 0，不把无金标样本混入分母。

## 3. 整改意见清单 `.xlsx`

来源：`out/e2e/整改意见清单_D01_2026W45.xlsx` 表头与前 3 行（长正文截断显示）：

| finding_id | dept_code | defect_type | 整改意见正文 | 引用条款 | 优先序 | 状态 | 雷同级 |
|------------|-----------|-------------|--------------|----------|--------|------|--------|
| F-20260101-0000 | D01 | 首程缺项 | 缺什么：记录缺项（候选A）… | DOM-3-1 | 6 | awaiting_confirm | none |
| F-20260101-0001 | D01 | 查房记录缺项 | 缺什么：记录缺项（候选A）… | DOM-3-2 | 3 | awaiting_confirm | none |
| F-20260101-0002 | D01 | 病程记录缺项 | 缺什么：记录缺项（候选A）… | DOM-3-3 | 4 | awaiting_confirm | none |

列序固定，首行冻结，正文列自动换行；导出前扫描患者标识，命中即拒绝整批导出。

## 4. 批跑运行摘要回显

来源：`python scripts/e2e_main_path.py --out out/e2e --count 6` 的真实输出末两行：

```text
总条数 6 / 起草成功 6 / 择优成功 6 / 失败 0 / 择优命中率 0.0% / 雷同命中 0 / 出站写 6 / 模型调用 18
drafts=6 / score_items=6 / xlsx=整改意见清单_D01_2026W45.xlsx / writeback=6 / generate=12 / score_calls=6 / post=6
```

## 5. 择优 vs 单候选基线对比

来源：`out/e2e/eval_compare.json`（由 `qcpreference.eval.compare_harness` 对同一批 6 条合成样例计算）：

```json
{
  "sample_count": 6,
  "excluded_missing_gold": 0,
  "pair_hit_rate": 1.0,
  "baseline_hit_rate": 0.0,
  "pair_high_similarity_rate": 0.0,
  "baseline_high_similarity_rate": 0.0,
  "avg_calls_pair": 3.0,
  "avg_calls_baseline": 1.0
}
```

解读：在这批带金标的合成样例上，成对择优路径命中率高于单候选模板基线；代价是每条多 2 次模型调用（两次起草 + 一次打分 vs 一次起草）。这是同一 seed 可复现的对比结果，不等于院内真实主任采纳率。

## 6. 复现命令

```bash
python scripts/e2e_main_path.py --out out/e2e --count 6
python -m pytest tests/test_e2e_main_path.py -q
python -m pytest tests/test_eval_compare.py -q
```
