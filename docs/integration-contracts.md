# 对接契约规范

本文件是正式接入规范，不是演示说明。路径、方法、请求头、body 字段、幂等键、错误码与重试策略均与 `src/qcpreference/qc_client.py`、`src/qcpreference/model_gateway.py`、`src/qcpreference/writeback.py` 保持一致；`tests/test_contracts_doc.py` 会核对文档与代码的字段集合，防止漂移。

本轮院内 QC 端点与模型端点**未实连**。自动化验证使用 `tests/stubs/` 中的协议替身覆盖请求/响应形态；替身只在测试层启用，不是默认启动路径。接入条件：院内下发 QC 根地址、访问令牌、OpenAI-compatible 模型根地址、模型标识与模型令牌，按 `config.py` 的环境变量注入即可，不需要改业务代码。

---

## 1. 凭据位与读取规则

七个凭据位全部由 `Config.from_env()` 读取：进程环境变量优先，其次读取当前工作目录 `.env`；`Config.public_dict()` 只暴露“是否设置”，任何日志、产物与审计表都不打印值。

| 环境变量 | 用途 | 缺失行为（fail closed） |
|---|---|---|
| `QC_BASE_URL` | 质控系统根地址 | 页头显示「质控系统：未连接」，入站读与出站写均不发请求，回写按钮禁用 |
| `QC_API_TOKEN` | 质控系统访问令牌 | 报 `QC_AUTH_FAILED`，不拼无凭据请求 |
| `QC_LLM_BASE_URL` | 模型服务根地址 | 模型标记未就绪；批跑走冷启动模板基线稿，不静默请求替身 |
| `QC_LLM_API_KEY` | 模型服务令牌 | 网关直接拒发，出站请求数为 0 |
| `QC_LLM_MODEL` | 院内部署模型标识 | 标记模型未就绪，不发请求 |
| `QC_LLM_TIMEOUT` | 单次模型请求超时秒数，默认 `30` | 使用默认值 |
| `QC_LLM_MAX_RETRIES` | 仅 5xx / 连接类 / 超时重试上限，默认 `2` | 使用默认值；代码层再夹到 0–2 |

`doctor` 对每项给「通过 / 未通过 + 下一步动作」，不回落到 `tests/stubs`，也不会把 localhost 列为可用配置。

---

## 2. QC 入站读：GET /api/v1/findings

### 2.1 契约

- 方法：`GET`
- 路径：`{QC_BASE_URL}/api/v1/findings`
- 头：`Authorization: Bearer $QC_API_TOKEN`
- 查询参数形态一（本周缺陷）：`dept_code=D01&iso_week=2026W45`
- 查询参数形态二（主任退回记录）：`dept_code=D01&verdict=rejected&since=2026-11-01`
- 超时：connect 5s / read 10s
- 响应体：可为数组，或 `{ "items": [...] }` / `{ "findings": [...] }` / `{ "data": [...] }` 之一；列表元素为对象

### 2.2 条目字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `finding_id` | string | 是 | 跨系统唯一标识；缺失标 `incomplete`，不猜补、不按描述模糊归并 |
| `dept_code` | string | 是 | 科室编码，参与三键绑定与幂等键 |
| `defect_type` | string | 是 | 缺陷类型，用于条款匹配与偏好召回 |
| `defect_desc` | string | 是 | 脱敏缺陷描述，不含患者可识别明细 |
| `rule_code` | string | 是 | 质控规则编码，用于条款精确匹配 |
| `recurrence_count` | integer | 是 | 复发次数，参与优先序 |
| `impact_level` | string | 是 | `high` / `medium` / `low` |
| `verdict` | string | 是 | 判定状态；`rejected` 记录进入负样例回流 |
| `iso_week` | string | 是（批次上下文） | ISO 周，与 finding_id、dept_code 组成三键 |

### 2.3 示例

请求：

```http
GET /api/v1/findings?dept_code=D01&iso_week=2026W45 HTTP/1.1
Host: qc.example.internal
Authorization: Bearer $QC_API_TOKEN
```

响应：

```json
{
  "items": [
    {
      "finding_id": "F-20260101-0000",
      "dept_code": "D01",
      "defect_type": "首程缺项",
      "defect_desc": "D01 患者本次住院的首程记录未写明必要要点，需按评分细则补齐。",
      "rule_code": "DOM-3-1",
      "recurrence_count": 3,
      "impact_level": "medium",
      "verdict": "pending",
      "iso_week": "2026W45"
    }
  ]
}
```

### 2.4 错误与重试

| 触发 | 错误码 | 重试 |
|---|---|---|
| 401 / 403 | `QC_AUTH_FAILED` | 不重试 |
| 2xx 但响应缺少列表或字段不符 | `QC_SCHEMA_MISMATCH` | 不重试 |
| 5xx / 连接失败 / 连接超时 | `QC_SERVICE_UNAVAILABLE` | 指数退避，最多 2 次 |
| 其他 | `UNKNOWN` | 不重试 |

---

## 3. QC 出站写：POST /api/v1/rectification-drafts

### 3.1 契约

- 方法：`POST`
- 路径：`{QC_BASE_URL}/api/v1/rectification-drafts`
- 头：`Authorization: Bearer $QC_API_TOKEN`、`Idempotency-Key: <sha256 十六进制>`
- Content-Type：`application/json`
- 超时：connect 5s / read 10s
- 闸门：`writeback.guard()` 在服务入口判断；只有状态为 `awaiting_confirm` 且被逐条确认的条目才允许发起 POST。未确认时出站写调用数恒为 0，绕过界面也拦得住。

### 3.2 幂等键

```text
idempotency_key = sha256(dept_code|finding_id|iso_week)
raw = f"{dept_code or ''}|{finding_id or ''}|{iso_week or ''}"
```

三个分段按固定顺序拼接，空值按空串处理，结果取小写十六进制。接入层、流程层、回写层共用同一实现，不各写一份。同一键命中本地 `idempotency_receipts` 回执时返回 `deduped`，不再发第二次 POST；院内端也应按该头保证幂等。

### 3.3 Body 字段表

九个字段为 `WRITEBODY_FIELDS` 的必填集合；`iso_week` 作为第十个字段随 body 传输，仅用于幂等键复算与审计，不改变九字段契约。

| 字段 | 类型 | 说明 |
|---|---|---|
| `finding_id` | string | 跨系统唯一标识 |
| `dept_code` | string | 科室编码 |
| `defect_type` | string | 缺陷类型 |
| `draft_text` | string | 胜出方三段式整改意见正文，非空 |
| `cited_rule_code` | string | 命中的条款编码；无依据时为空，不得臆造 |
| `source_ref` | array | 召回样例 ID / 引用键列表，可追溯 |
| `candidate_pick` | string | `a` / `b` / `template_baseline` |
| `model_confidence_hint` | number | 模型置信提示，仅作提示 |
| `status` | string | 仅允许 `draft` / `confirmed`；确认回写固定为 `confirmed` |
| `iso_week` | string | 幂等键第三段，必传 |

### 3.4 示例

请求：

```http
POST /api/v1/rectification-drafts HTTP/1.1
Host: qc.example.internal
Authorization: Bearer $QC_API_TOKEN
Idempotency-Key: 3f7c...（sha256(dept_code|finding_id|iso_week)）
Content-Type: application/json
```

```json
{
  "finding_id": "F-20260101-0000",
  "dept_code": "D01",
  "defect_type": "首程缺项",
  "draft_text": "缺什么：首程记录未写明必要要点。怎么改：由责任医师按评分细则补齐并经上级医师复核。限期：本周内完成。",
  "cited_rule_code": "DOM-3-1",
  "source_ref": ["pair-20260101-0000"],
  "candidate_pick": "a",
  "model_confidence_hint": 0.86,
  "status": "confirmed",
  "iso_week": "2026W45"
}
```

响应：

```json
{
  "id": "RECT-2026W45-0001",
  "status": "confirmed",
  "finding_id": "F-20260101-0000"
}
```

回执在本地只保留 `{key, receipt_id, status}` 摘要，不落完整响应体。

### 3.5 错误与重试

| 触发 | 错误码 | 重试 |
|---|---|---|
| 401 / 403 | `QC_AUTH_FAILED` | 不重试 |
| 2xx 但回执非 JSON / 结构不符 | `QC_SCHEMA_MISMATCH` | 不重试 |
| 5xx / 连接失败 / 连接超时 | `QC_SERVICE_UNAVAILABLE` | 指数退避，最多 2 次 |
| 其他 | `UNKNOWN` | 不重试 |

---

## 4. 模型端点：POST /v1/chat/completions

### 4.1 契约

- 方法：`POST`
- 路径：`{QC_LLM_BASE_URL}/v1/chat/completions`
- 头：`Authorization: Bearer $QC_LLM_API_KEY`
- Content-Type：`application/json`
- 请求体：`model` / `messages` / `temperature=0` / `response_format={"type":"json_object"}`
- 业务层唯一出口：`ProviderGateway.generate()`（起草）与 `ProviderGateway.score()`（择优打分），两次独立请求、schema 独立；`drafter.py`、`workflow.py`、`ui/` 不直接调用 HTTP 客户端。
- 调用留痕：`request_id` / `endpoint` / `model` / `prompt_template_version` / `latency_ms` / `retry_count` / `finish_reason` / `schema_ok`，写 `audit.model_calls`，失败调用同样留痕。

### 4.2 起草请求 / 响应

请求：

```json
{
  "model": "$QC_LLM_MODEL",
  "messages": [
    {"role": "system", "content": "只输出文书层整改意见，禁止诊断结论、治疗建议、签名或合格判定。只输出 JSON。"},
    {"role": "user", "content": "缺陷：首程缺项；三段式骨架：缺什么/怎么改/限期；..."}
  ],
  "temperature": 0,
  "response_format": {"type": "json_object"}
}
```

响应中 `choices[0].message.content` 为 JSON 字符串，解析后须满足：

```json
{"text": "缺什么：...。怎么改：...。限期：...。", "finish_reason": "stop"}
```

`text` 为空或字段缺失 → `MODEL_SCHEMA_INVALID`，不把解析失败当空串继续。

### 4.3 打分请求 / 响应

打分使用同一端点、独立 system prompt 与模板版本 `pairwise-score-v1`，只比较两条写法，不生成新正文。解析后须满足：

```json
{"winner_side": "a", "confidence_hint": 0.86, "reason": "写明限期且无空话"}
```

`winner_side` 必须是 `a` 或 `b`，否则 `MODEL_SCHEMA_INVALID`；打分失败时保留两候选交人工二选一，不计为已择优、不得写回。

### 4.4 错误与重试

| 触发 | 错误码 | 重试 |
|---|---|---|
| 缺 `QC_LLM_API_KEY` / 端点 / 模型标识 | `MODEL_UNREACHABLE` | 不重试，零出站请求 |
| 连接失败 / 5xx | `MODEL_UNREACHABLE` | 指数退避，最多 2 次 |
| 超时 | `MODEL_TIMEOUT` | 指数退避，最多 2 次 |
| 4xx | `MODEL_SCHEMA_INVALID` | 不重试 |
| 非 JSON / 结构不符 | `MODEL_PARSE_FAILED` / `MODEL_SCHEMA_INVALID` | 不重试 |

任何降级路径都不得推进业务状态、不得写回、失败条不计入已起草数。

---

## 5. 患者数据边界

- 入站只接受第 2.2 节字段，不读病历正文、检查检验明细、处方明细。
- 排除字段：患者姓名、住院号、身份证号、联系电话、床号等可识别明细；条款导入、批注入池与导出前统一走 `phi.py` 模式校验。
- 命中患者标识时：导入拒绝、批注拒绝入池、导出整批拒绝、写回前 `guard()` 拒绝；审计摘要不落完整响应体与凭据。
- 产物中的 `source_ref` 只记偏好样例 ID 与引用键，不记原文中的患者信息。

---

## 6. 契约测试与未实连范围

| 测试文件 | 覆盖内容 |
|---|---|
| `tests/test_qc_client.py` | 三条 QC 动作、401 / 字段不符 / 500 分类、重试次数、请求头与幂等键 |
| `tests/test_model_gateway.py` | 正常 / 超时 / 非 2xx / 非 JSON / 结构不符 / 缺 key 拒发、调用留痕 |
| `tests/test_contracts_doc.py` | 文档路径与字段集合 == 代码常量，默认端点不指向替身 |
| `tests/test_writeback_guard.py` | 未确认出站写 0 次、确认后 1 次、撤回不删历史 |

本轮未实连院内 QC 与模型端点；`tests/stubs/` 仅用于协议兼容性验证。正式进院需下发上述七项配置，先用 `doctor` 做只读自检，再按 `docs/RUNBOOK.md` 的小批量命令验证回执。
