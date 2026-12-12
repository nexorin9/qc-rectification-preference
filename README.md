# 病历质控整改意见择优系统

> 质控员把本周的病历质控缺陷清单拖进窗口、点一次起草，五分钟内拿到逐条可复制的整改意见正文和一张按复发次数排好的优先清单；逐条确认之后，才会回写质控系统生成整改任务。

面向医院质控科的桌面常驻小工具。质控员每周批量起草病历质控缺陷的整改意见时，产品一次生成两个候选写法并成对择优，把主任更认的那一条送到人工确认界面；主任当场点「退回」并写下一句原因，这条退回理由当场进入偏好池，下一批同类草稿自动避开这种写法。

## 适用场景 / 目标岗位

| 岗位 | 什么时候用 | 得到什么 |
|------|------------|----------|
| 质控科质控员 | 每周五质控例会前，手上有一批本周的病历质控缺陷清单要逐条起草整改意见 | 每条缺陷一段可直接复制的三段式整改意见 + 一张按复发次数与影响面排好的优先清单 |
| 质控科质控员 | 拿到清单但措辞拿不准哪一版更合适 | 每条缺陷两个候选写法并排对照，择优结论写在主区，不必自己比 |
| 质控科主任 | 复核草稿，随手批一句「太软 / 没写期限 / 与上月雷同」 | 一句批注就能入池，下一批同类草稿自动避开被退回的写法与措辞 |
| 科级联络员 | 确认之后要把整改意见发到临床科室 | 一份列好整改意见正文、引用条款、优先序的整改意见清单，可直接转发或打印 |

## 能力要点

- **一批缺陷，一次起草出可直接复制的正文**：把质控系统导出的清单拖进窗口点一次，30–80 条三段式整改意见逐条落盘，中途中断可续跑不丢已起草结果。
- **每条两个候选、成对择优**：两条候选由同一个模型网关出稿、再由独立的打分动作二选一，只有胜出方送到人工确认界面，输出一份不是两份。
- **主任退回当场变成下一批的样例**：采纳 / 退回记录与托盘里粘的一条批注都会成为偏好样例；下一批起草时把被退回的写法作为负样例注入。
- **雷同提醒说得清是哪一条**：命中历史被退回写法时给出可读结论——命中了哪个科室、哪类缺陷、相似度多少，而不是一句笼统的「建议优化」。
- **没确认就不写回**：出站回写的闸门写在服务层而不是按钮回调上，任何绕过界面的路径都拦得住；未逐条确认的草稿，回写请求数恒为 0。
- **条款没有依据就不写进正文**：产品出厂不内置任何未经核实的条款；条款字典由质控科导入并版本化，旧草稿仍能追溯到当时那一版。

## 快速开始

### 依赖

- Python ≥ 3.10（推荐 3.11 / 3.12）；Windows / macOS / Linux 桌面环境，PySide6 自带 Qt，不需另装。
- 无需 GPU、无需数据库服务：本地状态用内置 SQLite（只增不改）。

### 安装

```bash
cd qc-rectification-preference
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

### 配置

所有凭据只从环境变量读取，缺失时产品 fail closed（界面显示「质控系统：未连接」并禁用回写，**不会**回落到本地替身、也不会匿名调用模型）。复制 `.env.example` 为 `.env` 后按院内实际地址与凭据填写；`.env` 已在 `.gitignore` 中。

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `QC_BASE_URL` | 空 | 院内质控系统根地址；为空时界面显示「质控系统：未连接」，回写按钮置灰 |
| `QC_API_TOKEN` | 空 | 质控系统访问令牌，入站读与出站写共用 |
| `QC_LLM_BASE_URL` | 空 | 模型服务根地址（OpenAI 兼容端点） |
| `QC_LLM_API_KEY` | 空 | 模型服务令牌；为空时模型网关直接拒发 |
| `QC_LLM_MODEL` | 空 | 院内部署的模型标识 |
| `QC_LLM_TIMEOUT` | `30` | 单次模型请求超时（秒） |
| `QC_LLM_MAX_RETRIES` | `2` | 仅对 5xx 与连接类错误退避重试的上限 |

### 构建与验证

```bash
python -m qcpreference doctor        # 环境自检，不打印凭据值
pytest tests/ -q                     # 全部测试（97 例）
python scripts/e2e_main_path.py      # 一条命令跑通主路径（测试层替身）
```

### 主命令速查

```bash
python run_desktop.py                                      # 启动桌面主窗口（首屏）
python -m qcpreference doctor                              # 环境与连通性自检
python -m qcpreference batch --dept-code D01 --iso-week 2026W45
python -m qcpreference replay --dept-code D01 --iso-week 2026W45
```

桌面入口：`python run_desktop.py`（或双击同目录快捷方式）启动三栏主窗口；未连接质控系统时页头显式提示并禁用回写按钮。CLI 只作运维与排障通道，完整参数见 `docs/cli.md`。

## 命令 / API / 配置说明

### 关键配置项

| 配置项 | 默认值 | 读取位置 | 缺失时的行为 |
|--------|--------|----------|--------------|
| `QC_BASE_URL` | 空 | `config.py` | 显示「质控系统：未连接」，回写按钮禁用 |
| `QC_API_TOKEN` | 空 | `config.py` | 入站读与出站写均报前置条件不足，不发无凭据请求 |
| `QC_LLM_BASE_URL` | 空 | `config.py` | 模型标记「未就绪」，批跑整批降级为缺项清单 |
| `QC_LLM_API_KEY` | 空 | `config.py` | 模型网关 fail closed 拒发，出站请求数为 0 |
| `QC_LLM_MODEL` | 空 | `config.py` | 标记模型未就绪，不发请求 |
| `QC_LLM_TIMEOUT` | `30` | `config.py` | 单次模型请求超时上限（秒） |
| `QC_LLM_MAX_RETRIES` | `2` | `config.py` | 仅 5xx 与连接类错误退避重试上限 |

### CLI 子命令 / 接口端点

| 命令或路径 | 用途 | 关键参数 |
|------------|------|----------|
| `qcpreference doctor` | 检查环境变量、条款条数、偏好池条数，逐项给结论与修复建议 | 无 |
| `qcpreference batch` | 无界面批跑：读清单 → 起草 → 择优 → 落盘 | `--dept-code` / `--iso-week` / `--limit` / `--seed` / `--input` / `--out` |
| `qcpreference replay` | 从 `drafts.jsonl` 断点续跑，跳过已起草条目 | 同 `batch` |
| `GET {QC_BASE_URL}/api/v1/findings` | 入站读：本周缺陷条目（权威源） | `dept_code`、`iso_week`；头 `Authorization: Bearer $QC_API_TOKEN` |
| `GET {QC_BASE_URL}/api/v1/findings?verdict=rejected` | 入站读：主任退回记录，供负样例入池 | `dept_code`、`since` |
| `POST {QC_BASE_URL}/api/v1/rectification-drafts` | 出站写：回写整改任务（**仅人工逐条确认后**） | 头含 `Idempotency-Key: sha256(dept_code\|finding_id\|iso_week)` |
| `POST {QC_LLM_BASE_URL}/v1/chat/completions` | 模型网关：起草与成对择优打分两个独立动作 | 头 `Authorization: Bearer $QC_LLM_API_KEY`；`temperature=0` |

### 错误与降级

| 场景 | 表现 | 处理方式 |
|------|------|----------|
| 质控系统未配置地址或令牌 | 页头显示「质控系统：未连接」，回写按钮置灰 | 提示配置环境变量；不回落本地替身 |
| 模型服务不可达 | 整批降级为「只出缺项清单 + 待人工起草」 | 不写回、不置已回写态，失败条不计入已起草数 |
| 模型返回非 JSON 或结构校验不通过 | 该条标红「择优失败」，保留两候选交人工二选一 | 不把解析失败当空串继续，不计为已择优 |
| 单条缺陷失败（字段缺失 / 编码异常 / 模型超时） | 该条在草稿清单里标红并写明失败阶段 | 其余条目照常完成，整批不中断 |
| 缺少 `finding_id` 的条目 | 标为 `incomplete` 并隔离出批处理 | 不猜补、不模糊归并 |
| 质控系统返回 401 / 403 | 错误码 `QC_AUTH_FAILED` | 不重试，提示核对令牌 |
| 质控系统返回 200 但字段不符 | 错误码 `QC_SCHEMA_MISMATCH` | 不重试，保留字段差异供排查 |
| 质控系统 5xx 或连接失败 | 错误码 `QC_SERVICE_UNAVAILABLE` | 指数退避重试 ≤2 次后置可重试态 |
| 草稿命中诊断 / 治疗建议句式 | 该候选标红并带命中片段 | 不进入可确认集合，不写回 |

### 对接现有系统

产品只通过三条 HTTP 契约与外部交互（质控系统读、质控系统写、模型端点），另加文件导入作为补充入口。**不连 HIS / EMR、不读病历正文。** 本轮院内端点未实连，正式契约已落盘并有协议兼容性测试；测试替身只在 `tests/stubs/`，不是默认启动路径。完整字段表与接入条件见 `docs/integration-contracts.md`，可复制运行步骤见 `docs/RUNBOOK.md`。

## 典型场景

### 质控员周五批量起草本周 36 条缺陷

1. 在主窗口点「导入清单」选择质控系统导出的 `.xlsx`；页头显示批次标识与条目计数。
2. 点「起草本批」，后台线程逐条出稿并回调进度；界面保持可交互，可随时切走。
3. 完成后按优先序逐条查看正文与命中条款，改好后勾选确认。

等价命令行备选：

```bash
python -m qcpreference batch --dept-code D01 --iso-week 2026W45 --limit 36
```

### 主任复核并退回两条雷同写法

1. 在中间草稿区切换候选 A / B，查看「胜出方」与折叠的负候选留档。
2. 右侧优先序面板显示雷同级与择优命中提示；点「打回重写」写明原因。
3. 退回理由即刻入池，下一批同类草稿自动避开该写法。

等价命令行备选：

```bash
python -m qcpreference replay --dept-code D01 --iso-week 2026W45
```

### 科级联络员导出并回写整改任务

1. 在表格中逐条勾选已确认项，点「确认并回写所选」；服务层再校验状态与幂等键后才发 POST。
2. 点「导出整改意见清单」得到 `.xlsx`；导出前做脱敏校验，命中患者标识即拒绝导出。
3. 产物落在 `out/`，文件名带科室与周次，便于归档。

## 输出样例

### 逐条草稿 `drafts.jsonl`

每行一条缺陷，便于中途查看与断点续跑。以下取自 `out/e2e/drafts_D01_2026W45.jsonl`：

```json
{"finding_id":"F-20260101-0000","dept_code":"D01","defect_type":"首程缺项","draft_text":"缺什么：记录缺项（候选A）。怎么改：责任科室补齐并复核。限期：本周内完成。","cited_rule_code":"DOM-3-1","candidate_pick":"a","candidate_b":"缺什么：记录缺项（候选B）。怎么改：责任科室补齐并复核。限期：本周内完成。","status":"awaiting_confirm","source_ref":["73","49","10"]}
```

### 批次指标 `batch_score.json`

逐条指标 + 分组汇总 + 择优 / 复现率口径。以下取自 `out/e2e/batch_score_D01_2026W45.json`：

```json
{"items":[{"finding_id":"F-20260101-0000","dept_code":"D01","defect_type":"首程缺项","rouge_l":{"f1":0.0,"lcs":0.0,"precision":0.0,"recall":0.0},"pick_hit":false,"status":"awaiting_confirm"}],"metrics":{"pick_hit_denominator":0,"pick_hit_rate":0.0,"empty_talk_repetition_rate":0.0},"groups":{"dept_code":[],"defect_type":[]}}
```

### 整改意见清单 `.xlsx`

列序固定：finding_id / dept_code / defect_type / 整改意见正文 / 引用条款 / 优先序 / 状态 / 雷同级。首行冻结、列宽自适应，可直接打印或转发；真实导出件见 `out/e2e/整改意见清单_D01_2026W45.xlsx`。

### 批跑运行摘要

界面页头与命令行输出共用同一份口径。以下取自端到端实跑：

```text
总条数 6 / 起草成功 6 / 择优成功 6 / 失败 0 / 择优命中率 0.0% / 雷同命中 0 / 出站写 6 / 模型调用 18
drafts=6 / score_items=6 / xlsx=整改意见清单_D01_2026W45.xlsx / writeback=6
```

## 概念 / 实测对照

### 视觉目标

结构化视觉目标卡见 `docs/concepts/visual-target.md`：三状态（起始态 / 首个可用瞬间 / 成形态）、画面类型为桌面窗口、配色与版式 token、8px 间距栅格、三栏布局，以及「只用当前依赖真能做出来」的可达性约束。界面选型见 `docs/ui-stack.md`。

> 上方为**视觉目标**，下方为**真实实测**。目标与实现在视觉上有差距：目标卡是结构化描述而非像素稿，实测截图受离屏字体与窗口尺寸影响；本项目不生成事后效果图去抹平差距，截图如实呈现真实运行画面。

### 实测证据

![主窗口三栏与批跑中状态](docs/screenshots/main_window_loading.png)

![草稿编辑区逐条编辑与优先序面板](docs/screenshots/draft_editor.png)

![真实终端会话：doctor 与 batch 回显](docs/screenshots/terminal_session.png)

![真实导出件：整改意见清单表格片段](docs/screenshots/export_sheet.png)

## 架构与数据流

```
  质控系统（权威源）                  院内模型端点（OpenAI 兼容）
      │ GET /api/v1/findings               │ POST /v1/chat/completions
      ▼                                     ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 接入层 qc_client.py（三键绑定 · 幂等键）/ model_gateway.py      │
  │        （单一网关 · 缺 key 拒发 · 调用留痕）                    │
  └───────────┬───────────────────────────┬───────────────────────┘
              ▼                           ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 资产层 clauses.py（版本化条款 · 无依据不引用）                 │
  │ 偏好层 preference/（成对表 · 二元表 · 配对 · 召回 · 回流入池）  │
  └───────────┬───────────────────────────┬───────────────────────┘
              ▼                           ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 起草层 drafter.py  三段式骨架 → 两候选 → 成对择优 → 后处理拦截  │
  └───────────┬───────────────────────────────────────────────────┘
              ▼
  ┌───────────────────────────────────────────────────────────────┐
  │ 流程层 workflow.py  六态状态机 · 批量幂等 · 失败隔离 · 续跑    │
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

### 关键不变量

- **幂等键**：`sha256(dept_code|finding_id|iso_week)`，接入层与流程层共用同一份实现。
- **未确认不写回**：只有 `awaiting_confirm` 且被逐条勾选确认的条目才允许出站写；未确认时调用数恒为 0，闸门写在服务层。
- **失败不静默改数据**：单条失败标红并写明失败阶段（读 / 起草 / 择优 / 回写），其余条目照常完成。
- **降级不推进业务状态**：模型不可达时整批降级为缺项清单 + 待人工起草，不写回、失败条不计入已起草数。
- **偏好只增不改**：成对表与二元表只提供 insert / select，判定历史不可覆盖。
- **实体绑定只认权威键**：跨系统只认 `finding_id`；缺键标 `incomplete` 并隔离，同描述不同 ID 不合并。

## 安全与合规边界

- 只产出**文书层草稿**（缺什么 / 怎么改 / 限期），**不输出诊断或治疗建议、不给治疗方案**；三道后处理守门：提示词层禁写、输出正则拦截、写回前人工逐条确认。
- **不自动签名、不代替主任放行、不做准入判定与合格判定**；模型输出只是草稿，进入质控系统必须经质控员逐条确认。
- **不连 HIS / EMR、不读病历正文**；本地不落姓名、住院号、身份证等患者可识别明细，导出前强制脱敏校验，命中即拒绝导出。
- 凭据只从环境变量读取，缺失即 fail closed；模型调用与出站写都留痕、可按 `request_id` 反查，留痕不落凭据串。

## 验收与自检

| 验收项 | 命令 | 期望结果 |
|--------|------|----------|
| 环境自检 | `python -m qcpreference doctor` | 逐项给「通过 / 未通过 + 下一步动作」，不打印凭据值 |
| 全量测试 | `pytest tests/ -q` | 97 例通过 |
| 未确认不写回 | `pytest tests/test_writeback_guard.py -q` | 未确认时出站写调用数为 0；确认后恰好 1 次 |
| 幂等稳定 | `pytest tests/test_qc_client.py -q` | 同键重复提交回执 id 不变 |
| 批量不中断 | `pytest tests/test_workflow_batch.py -q` | 300 条批跑不中断，续跑不增行 |
| 指标口径 | `pytest tests/test_metrics.py -q` | 固定金标下 ROUGE-L 数值一致 |
| 金标准对拍 | `pytest tests/test_gold.py -q` | 66 例（负样本 22 例）逐例通过 |
| 主路径回归 | `python scripts/e2e_main_path.py` | 三条产物齐备、四处计数自洽、续跑不重复 |
| 文档不漂移 | `pytest tests/test_contracts_doc.py -q` | 契约文档字段集合 == 代码实际使用值 |

## 项目结构

```
qc-rectification-preference/
├── README.md                    # 产品说明（本文件）
├── LICENSE                      # MIT 许可证
├── qrcode.jpg                   # 关注区块配图
├── run_desktop.py               # 桌面启动入口
├── requirements.txt             # 依赖清单
├── pyproject.toml               # 包元数据与 pytest 配置
├── .env.example                 # 七个环境变量样例（全留空）
├── docs/
│   ├── concepts/                # 视觉目标卡
│   ├── screenshots/             # 四张真实运行截图
│   ├── RUNBOOK.md               # 可复制运行手册与真实回显
│   ├── architecture.md          # 架构 / 状态机 / 审计链 / 错误矩阵
│   ├── examples.md              # 真实产物样例
│   ├── cli.md                   # 三个子命令完整参数
│   ├── integration-contracts.md # 三条 HTTP 契约与凭据位
│   ├── dataset-note.md          # 数据集适配性核验
│   └── ui-stack.md              # 界面选型六项决策
├── src/qcpreference/
│   ├── config.py                # 环境变量与 fail-closed
│   ├── cli.py / __main__.py     # 运维通道与唯一入口
│   ├── qc_client.py             # 质控系统读写契约
│   ├── model_gateway.py         # 单一模型网关
│   ├── drafter.py               # 起草与成对择优
│   ├── clauses.py               # 条款字典与版本快照
│   ├── workflow.py              # 六态状态机与批跑
│   ├── writeback.py             # 确认闸门
│   ├── artifacts.py             # 三类产物落盘
│   ├── metrics.py / similarity.py / priority.py
│   ├── ingest.py / phi.py       # 清单清洗与患者标识检测
│   ├── errors.py / audit.py / summary.py
│   ├── preference/              # store / pairing / retrieval / ingest
│   ├── eval/compare_harness.py  # 择优 vs 基线对比评测
│   ├── datasets/synth.py        # 脱敏基准集合成器
│   └── ui/                      # theme / main_window / workers / tray / widgets
├── scripts/
│   ├── e2e_main_path.py         # 端到端主路径回归
│   └── capture_screenshots.py   # 真实截图采集
├── tests/
│   ├── fixtures/gold/           # 66 例金标准夹具
│   └── stubs/                   # 协议替身（仅测试层）
└── out/                         # 运行时产物（.gitignore 已排除）
```

## License

MIT — 见 `LICENSE` 文件。

---

## 关注我们

欢迎扫码关注公众号，获取项目更新与交流加群：

![关注我们](qrcode.jpg)