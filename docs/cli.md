# 运维通道：CLI 参考

CLI 只作运维与排障通道；日常使用走桌面主窗口。模块无头可跑，不 import 任何界面模块。

## 唯一入口

```bash
python -m qcpreference <doctor|batch|replay>
```

退出码约定：`0` 正常 / `2` 参数错 / `3` 前置条件不足（如 QC 未连接）/ `4` 批跑有失败条目。

## doctor

```bash
python -m qcpreference doctor
```

无参数。逐项检查：

- `QC_BASE_URL` / `QC_API_TOKEN` 是否设置（只报「已设置 / 未设置」，不打印值）
- `QC_LLM_BASE_URL` / `QC_LLM_API_KEY` / `QC_LLM_MODEL` 是否设置
- 条款字典条数、偏好池样例条数
- 模型端点可达性（模型未就绪时不发探测请求）

每项给「通过 / 未通过 + 下一步动作」。凭据值永不出现在输出中。

## batch

```bash
python -m qcpreference batch \
  --dept-code D01 --iso-week 2026W45 \
  --limit 50 --seed 20260101 \
  --input "" --out out/
```

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--dept-code` | `D01` | 科室编码，参与三键绑定与产物文件名 |
| `--iso-week` | `2026W45` | ISO 周，参与三键绑定与幂等键 |
| `--limit` | `50` | 本地样例回退时最多取多少条 |
| `--seed` | `20260101` | 本地样例合成 seed |
| `--input` | 空 | 院内导出的 `.xlsx` / `.csv` 缺陷清单路径；为空时先读质控接口，再回退到本地合成样例 |
| `--out` | `out/` | 产物目录，可用 `QCP_OUT_DIR` 覆盖 |

批处理按输入顺序逐条落盘；单条失败标红并保留失败阶段，不中断整批。未配置模型端点时走冷启动单候选模板基线稿，产物标 `template_baseline=true`，不伪装成择优结果。

## replay

```bash
python -m qcpreference replay --dept-code D01 --iso-week 2026W45 --out out/
```

参数与 `batch` 一致。从 `drafts.jsonl` 读取已起草键（幂等键）并跳过，只处理剩余条目；已起草数不重复计入。失败条目会重新处理并在原位置替换，不产生重复行。

## 产物

三个子命令共用同一产物目录约定：

- `drafts_{dept_code}_{iso_week}.jsonl`
- `batch_score_{dept_code}_{iso_week}.json`
- `整改意见清单_{dept_code}_{iso_week}.xlsx`

字段含义见 `docs/examples.md`；契约字段见 `docs/integration-contracts.md`。
