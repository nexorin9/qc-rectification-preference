# 运行手册（真实回显）

本手册中的命令均可复制重跑。回显来自 2026-11-30 在本机真实执行的结果，不是手写示例。工作目录为项目根目录 `qc-rectification-preference/`。

## 0. 环境准备

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .                   # 使 python -m qcpreference 可用
```

本机实测依赖版本：Python 3.13.12、PySide6 6.11.2、pytest-qt 4.5.0、httpx 0.28.1、openpyxl 3.1.5、jieba 0.42.1、rapidfuzz 3.14.5、pydantic 2.13.5。

## 1. 唯一入口与环境自检

唯一入口：`python -m qcpreference <子命令>`。桌面入口单独为 `python run_desktop.py`，两者互不依赖。

```bash
python -m qcpreference doctor
```

真实回显（当前环境未配置院内凭据，全部给可执行提示且不打印凭据值）：

```text
[未通过] QC_BASE_URL 已设置 → 下一步：设置院内质控系统根地址 QC_BASE_URL
[未通过] QC_API_TOKEN 已设置（不显示值） → 下一步：由院内统一配置下发 QC_API_TOKEN
[未通过] QC_LLM_BASE_URL 已设置 → 下一步：设置 OpenAI 兼容端点 QC_LLM_BASE_URL
[未通过] QC_LLM_API_KEY 已设置（不显示值） → 下一步：由院内统一配置下发 QC_LLM_API_KEY
[未通过] QC_LLM_MODEL 已设置 → 下一步：设置院内模型标识 QC_LLM_MODEL
[未通过] 条款字典非空 → 下一步：在界面导入院内《病历质控评分细则》或运行合成器
[未通过] 偏好池非空 → 下一步：先在界面回流主任判定或粘一条批注
[未通过] 模型端点可达 → 下一步：模型未就绪时不发探测请求；先补齐 QC_LLM_* 配置
检查完成：凭据值不会被打印，也不回落到本地替身。
```

退出码：`0` 正常 / `2` 参数错 / `3` 前置条件不足 / `4` 批跑有失败条目。上面这次 doctor 退出码为 `3`（未配置凭据），属预期 fail closed。

## 2. 用合成样例跑一次批跑

合成器零网络、固定 seed，产出属测试数据层，不是最终对接面。

```bash
python -m qcpreference.datasets.synth --out data/synth --seed 20260101 --count 300
python -m qcpreference batch --dept-code D01 --iso-week 2026W45 --limit 12 --out out/cli_batch
```

合成器真实回显：

```text
缺陷条目 300 / 缺陷类型 8 / 科室 6 / 成对样例 80 / 二元样例 40 / 条款种子 12
产物目录：<项目根>/data/synth
```

批跑真实回显（未配置模型端点时走冷启动单候选模板基线稿，不伪装成择优结果）：

```text
总条数 12 / 起草成功 12 / 择优成功 0 / 失败 0 / 择优命中率 0.0% / 雷同命中 0 / 出站写 0 / 模型调用 0
产物：out\cli_batch\drafts_D01_2026W45.jsonl / out\cli_batch\batch_score_D01_2026W45.json / out\cli_batch\整改意见清单_D01_2026W45.xlsx
```

产物字段含义与核对方法见本文第 4 节。

## 3. 一条命令跑通完整主路径

```bash
python scripts/e2e_main_path.py --out out/e2e --count 6
```

该脚本用 `tests/stubs/` 里的协议替身承载 QC 读 / 写与模型端点；**替身只用于验证，不是默认启动路径**。真实回显：

```text
{"event": "progress", "index": 1, "finding_id": "F-20260101-0000", "drafted": 1, "failed": 0, "status": "awaiting_confirm"}
{"event": "progress", "index": 2, "finding_id": "F-20260101-0001", "drafted": 2, "failed": 0, "status": "awaiting_confirm"}
{"event": "progress", "index": 3, "finding_id": "F-20260101-0002", "drafted": 3, "failed": 0, "status": "awaiting_confirm"}
{"event": "progress", "index": 4, "finding_id": "F-20260101-0003", "drafted": 4, "failed": 0, "status": "awaiting_confirm"}
{"event": "progress", "index": 5, "finding_id": "F-20260101-0004", "drafted": 5, "failed": 0, "status": "awaiting_confirm"}
{"event": "progress", "index": 6, "finding_id": "F-20260101-0005", "drafted": 6, "failed": 0, "status": "awaiting_confirm"}
总条数 6 / 起草成功 6 / 择优成功 6 / 失败 0 / 择优命中率 0.0% / 雷同命中 0 / 出站写 6 / 模型调用 18
drafts=6 / score_items=6 / xlsx=整改意见清单_D01_2026W45.xlsx / writeback=6 / generate=12 / score_calls=6 / post=6
```

回归脚本每次启动会清理该输出目录下上一轮的 `audit.db` / drafts / batch_score / xlsx，因此同一命令可重复执行；否则旧幂等回执会命中 `deduped`，让 `writeback > 0` 的回归断言误判。断点续跑仍由同一次运行的 `--interrupt-at` 覆盖。

断点续跑（模拟中途中断）：

```bash
python scripts/e2e_main_path.py --out out/e2e_resume --count 6 --interrupt-at 2
```

实测同样输出 `drafts=6`，续跑不产生重复行、不重复出站写。

## 4. 产物路径与核对方法

| 产物 | 路径 | 怎么核对 |
|------|------|----------|
| 逐条草稿 | `out/e2e/drafts_D01_2026W45.jsonl` | 行数 = 输入条数；每行 `finding_id` 唯一；`draft_text` 非空；`candidate_pick` 只有胜出侧 |
| 批次指标 | `out/e2e/batch_score_D01_2026W45.json` | `items` 逐条指标、`groups` 分组汇总、`metrics` 命中率口径三段齐全 |
| 整改意见清单 | `out/e2e/整改意见清单_D01_2026W45.xlsx` | 8 列固定表头、首行冻结；行数 = 已起草行数；优先序列与排序结果一致 |
| 审计库 | `out/e2e/audit.db` | `model_calls` 行数 = 模型调用次数；`writeback_audit` 行数 = 出站写次数 |

核对命令：

```bash
pytest tests/test_e2e_main_path.py -q
pytest tests/test_run_summary.py -q
```

## 5. 测试与界面

```bash
pytest tests/ -q                      # 97 例全量测试
python run_desktop.py                 # 启动三栏主窗口（需图形环境）
QT_QPA_PLATFORM=offscreen python scripts/capture_screenshots.py \
  --drafts out/e2e/drafts_D01_2026W45.jsonl \
  --xlsx out/e2e/整改意见清单_D01_2026W45.xlsx \
  --cli-log out/cli_session.txt --out docs/screenshots
```

截图脚本采集的是真实控件渲染与真实回显，不是设计稿。Windows 离屏环境需指向系统字体目录（脚本已自动设置 `QT_QPA_FONTDIR`），否则中文字体会渲染成方块。

## 6. 未实连范围

本轮院内 QC 端点与模型端点未实连。正式实现包含：三条 HTTP 契约的路径 / 方法 / 头 / body 字段、环境变量凭据位、错误分类与重试策略、协议兼容性测试。院内接入只需按 `docs/integration-contracts.md` 下发地址与凭据，不需要改业务代码。任何 localhost 地址都只出现在 `tests/stubs/`，不是默认启动路径。
