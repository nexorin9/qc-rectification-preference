# 架构与设计说明

## 1. 架构图

```
  质控系统（权威源）                  院内模型端点（OpenAI 兼容）
      │ GET /api/v1/findings               │ POST /v1/chat/completions
      │ GET ...?verdict=rejected            │  separate schemas: generate / score
      ▼                                     ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 接入层 qc_client.py（三键绑定 · 幂等键 · 错误分类 · 退避重试） │
  │ 模型层 model_gateway.py（单一出口 · 缺 key 拒发 · 调用留痕）  │
  └───────────┬───────────────────────────┬───────────────────────┘
              ▼                           ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 资产层 clauses.py：出厂为空 → 院内导入 → 版本快照 → 引用键登记 │
  │ 偏好层 preference/：成对表 + 二元表 → 配对 → 混合召回 → 回流   │
  └───────────┬───────────────────────────┬───────────────────────┘
              ▼                           ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 起草层 drafter.py：三段式骨架 → 两候选 → 独立打分择优          │
  │ 后处理：诊断/治疗建议正则拦截 → 胜出方单流                      │
  └───────────┬───────────────────────────────────────────────────┘
              ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 流程层 workflow.py：六态状态机 · 批量幂等 · 失败隔离 · 续跑    │
  └───────────┬───────────────────────────────────────────────────┘
              ▼
   ┌────────────────────┐    ┌─────────────────────────────────┐
   │ 产物层 artifacts.py │    │ 出站写 writeback.py（确认闸门）   │
   │ drafts.jsonl       │    │ → POST /rectification-drafts    │
   │ batch_score.json   │    │ 幂等键 · 只增不改审计             │
   │ 整改意见清单 .xlsx │    └──────────────┬──────────────────┘
   └────────────────────┘                   ▼
                              质控系统整改任务 + 主任判定回流
                              └→ 下一批自动避开被退写法
```

界面层 `ui/` 只通过信号与注入回调调用后台 worker，不在界面线程做网络与模型调用；审计层 `audit.py` 与运行摘要 `summary.py` 横切所有动作。

## 2. 六态状态机

状态集合：`pending_draft` / `drafted` / `awaiting_confirm` / `written_back` / `rejected` / `rewritten`。

| 从状态 | 允许迁移到 | 典型原因 |
|--------|------------|----------|
| `pending_draft` | `drafted`、`rejected` | 起草完成；条目复核不通过 |
| `drafted` | `awaiting_confirm`、`rejected` | 送入人工确认；起草后被打回 |
| `awaiting_confirm` | `written_back`、`rejected`、`rewritten` | 确认回写；主任退回；要求重写 |
| `written_back` | `rejected` | 已回写后被主任退回（历史不删） |
| `rejected` | `rewritten` | 按批注重写 |
| `rewritten` | `awaiting_confirm`、`rejected` | 重写后再次确认；再次退回 |

非法跃迁（至少 3 条，均被状态机拒绝并写审计）：

- `pending_draft → written_back`（未起草不能直接回写）
- `pending_draft → awaiting_confirm`（未起草不能进确认队列）
- `awaiting_confirm → drafted`（确认阶段不能倒退回未确认起草态）
- `written_back → drafted`（已回写历史不能倒退）

实体绑定三键：`finding_id` + `dept_code` + `iso_week`；跨系统只认 `finding_id`。缺 `finding_id` 的条目标 `incomplete` 并隔离出批处理，不做模糊归并；同描述不同 `finding_id` 不合并。

## 3. 审计链

```
模型调用（request_id / prompt_template_version / latency_ms / retry_count / schema_ok）
   → drafts.jsonl（finding_id / candidate_pick / source_ref / cited_rule_code）
   → 人工逐条确认（writeback.guard）
   → POST /rectification-drafts（Idempotency-Key + writeback_audit）
   → 主任采纳 / 退回（preference_evolution）
   → 下一批偏好样例（成对表 / 二元表，只增不改）
```

`audit.py` 的 `model_calls` 与 `writeback_audit` 两张表只提供 INSERT / SELECT，可按 `request_id` 或批次反查；留痕不含 API key、Authorization 头与患者可识别明细。

## 4. 错误码 → 降级动作 → 状态影响

下表来自 `src/qcpreference/errors.py` 的 `ERROR_MATRIX`，字段名与代码一致。

| 错误码 | 说明 | 降级 / 建议动作 | 状态影响 |
|--------|------|------------------|----------|
| `MODEL_UNREACHABLE` | 模型端点不可达或未配置凭据 | 整批降级为缺项清单 + 待人工起草；核对 `QC_LLM_*` | 不推进状态、不写回、失败条不计入已起草数 |
| `MODEL_TIMEOUT` | 模型请求超时 | 退避重试 ≤2 次；仍失败则单条标红，其余照常 | 不推进状态、不写回 |
| `MODEL_PARSE_FAILED` | 模型返回非 JSON，无法解析 | 按不可解析处理，保留两候选交人工二选一 | 不计为已择优、不写回 |
| `MODEL_SCHEMA_INVALID` | 模型响应结构不符 | 标红并保留原始响应摘要，不把解析失败当空串 | 不计为已择优、不写回 |
| `QC_AUTH_FAILED` | 质控系统 401/403 | 不重试；核对 `QC_API_TOKEN` 下发 | 不写回 |
| `QC_SCHEMA_MISMATCH` | 质控系统 2xx 但字段不符或 4xx 参数错 | 不重试；保留字段差异供排查 | 不写回 |
| `QC_SERVICE_UNAVAILABLE` | 质控系统 5xx 或连接失败 | 指数退避重试 ≤2 次后置可重试态 | 不写回、保留请求上下文 |
| `FINDING_INCOMPLETE` | 缺陷条目缺关键标识 | 标 `incomplete` 并隔离出批处理，不猜补 | 不进入起草队列 |
| `CLAUSE_MISSING` | 未命中带依据的条款 | 草稿不出现条款号，`cited_rule_code` 留空 | 不影响起草，但禁止引用 |
| `PHI_DETECTED` | 检测到患者可识别明细 | 拒绝入池 / 导出并给出命中位置 | 不写回、不导出 |
| `UNKNOWN` | 未归类错误 | 保留原始摘要并标红，交人工排查 | 不推进状态 |

核心红线：**降级路径绝不推进业务状态**。

## 5. 偏好池演化

- 成对表：`prompt` + `chosen_text`（主任采纳）+ `rejected_text`（主任退回），带 `finding_id` / `defect_type` / `dept_code` / `label_source`。
- 二元表：`prompt` + `completion` + `label`（`desirable` / `undesirable`），不要求成对；托盘粘注直接入此表。
- 配对构造：先按 `finding_id` 精确命中，无命中退化到 `defect_type + dept_code`，两级皆空返回 `no_pair_found`，绝不近似凑对。
- 混合召回：成对与二元并召，先按科室再按类型过滤，预算默认成对 ≤2 对、二元 ≤3 条；返回 `recall_reason` 与 `matched_sample_ids` 供草稿 `source_ref` 留痕。
- 只增不改：两表只提供 insert / select；每次入池写一条 `preference_evolution` 记录，可回看主任口味随时间变化。

## 6. 关键不变量

1. 幂等键 `sha256(dept_code|finding_id|iso_week)` 只有一份实现（`workflow.py`），接入层复用。
2. 未逐条确认时出站写调用数恒为 0，闸门在 `writeback.guard` 而不是按钮回调。
3. 失败不静默改数据：失败条目标红并保留失败阶段（read / draft / pick / writeback）。
4. 降级不推进业务状态，不写回、不置已回写态。
5. 本地不落患者可识别明细；导出前强制扫描，命中即拒绝整批导出。

## 7. 目录与模块对应

模块职责见 `README.md`「项目结构」。每个核心模块都有对应测试文件，例如 `test_workflow_state.py`（状态机）、`test_drafter_preference.py`（成对择优）、`test_metrics.py`（ROUGE-L 口径）、`test_writeback_guard.py`（确认闸门）、`test_e2e_main_path.py`（全链路回归）。
