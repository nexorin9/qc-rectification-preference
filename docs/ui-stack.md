# 界面栈与视觉基线说明

本项目是带界面的桌面常驻小工具，不是纯 CLI。渲染栈与视觉约束在规划期确定，执行期不做“默认控件随手摆放”的副产品。

## 1. 选型

| 项目 | 选型 | 说明 |
|---|---|---|
| 渲染栈 | PySide6 6.11.2 / Qt Widgets | 单进程桌面主窗口 + 系统托盘，院内网无需浏览器与前端构建链 |
| 样式机制 | QSS + `ui/theme.py` 令牌表 | 颜色、字号、间距、圆角、描边、动效时长全部先定义令牌，再由模板渲染 QSS |
| 视觉基线 | `uis/UI_BASELINE.md` | 令牌先行、一屏一个主角、七态齐备、中文可读、禁止 emoji 图标 |
| 令牌产物 | `src/qcpreference/ui/theme.qss` | 由 `build_qss(False)` 生成并提交，便于机检与离线审阅 |
| 图标 | 非 emoji 的 Qt 标准图标 / 文本符号 | 不使用 emoji 当图标；托盘图标为可替换资源位，系统托盘不可用时降级为独立小窗口 |
| 字体 | Microsoft YaHei / PingFang SC / Source Han Sans SC | 不联网加载字体；离屏截图时显式指向系统字体目录，避免中文方块 |

`run_desktop.py` 是桌面入口；CLI 仅 `doctor` / `batch` / `replay` 三个运维子命令，两者互不依赖。未配置 `QC_BASE_URL` 时界面显示「质控系统：未连接」并禁用回写按钮，**不回落到测试替身**。

---

## 2. 令牌与样式纪律

`theme.py` 暴露 `TOKENS` / `TOKEN_GROUPS` / `semantic_color()` / `build_qss()` / `apply_theme()`：

- 双模式令牌：light 与 dark 各自独立调色板，不做反相；
- 语义色：状态同时有文字与颜色，颜色不单独承载含义（如 `status_failed`、`status_confirmed`）；
- 8px 栅格：4/8/12/16/20/24/32/40px 间距令牌；
- 字号阶梯：12/13/14/16/20/26px，正文不小于 12px；
- 焦点环：按钮、输入框、表格、复选框、单选框、滚动条等均有 `:focus` / `:focus-visible` 样式；
- QSS 覆盖 20+ 类控件：QWidget / QMainWindow / QFrame / QLabel / QPushButton / QLineEdit / QTextEdit / QComboBox / QTableView / QHeaderView / QTabWidget / QScrollBar / QCheckBox / QRadioButton / QProgressBar / QGroupBox / QSplitter / QToolButton / QMenu / QStatusBar 等。

界面层只能通过 `semantic_color()` 或 `TOKENS` 取色；`theme.py` 之外不出现裸色值。`tests/test_theme.py` 断言令牌表键齐全、语义色可查、四态样式齐备、`apply_theme()` 可安全执行。

---

## 3. 一屏一个主角

主窗口默认 1440×900，页头 + 命令条 + 状态横幅 + 三栏工作区 + 状态栏：

```text
┌──────────────────────────────────────────────────────────────┐
│ 批次标识 | 条目计数 | 质控系统状态 | 模型状态 | 配置提示       │  ← 页头
├──────────────────────────────────────────────────────────────┤
│ 导入清单 | 起草本批 | 确认并回写所选 | 导出整改意见清单       │  ← 主命令条
├──────────────────────────────────────────────────────────────┤
│ 状态横幅：加载 / 空 / 错 / 二次确认文案                       │
├───────────────┬──────────────────────┬───────────────────────┤
│ 左：缺陷表     │ 中：草稿编辑区（主角） │ 右：优先序 + 样例池    │
│ QTableView    │ 候选 A/B、正文编辑、   │ 高发类型 top-N、       │
│ 过滤/排序     │ 条款与 source_ref、    │ 入池来源、雷同级       │
│ 语义状态列    │ 确认/打回/跳过         │                       │
└───────────────┴──────────────────────┴───────────────────────┘
```

主角是中间“逐条把整改意见改到可确认”，左右两栏只提供核对上下文，不与主角争视觉权重。左表使用 `QTableView + QAbstractTableModel`（`FindingTableModel`），保留原始顺序，按科室/缺陷类型/状态过滤，按优先序稳定排序；数值列启用 `tabular-nums`。

---

## 4. 七态与反馈

每个交互元素覆盖默认、悬停、按下、焦点可见、禁用、加载、空/错反馈；业务侧另有三条明确文案：

- **加载态**：进度条 + 已起草数 / 失败数 / 剩余数；动作按钮禁用但不锁死界面，可随时切走；
- **空态**：无缺陷、无样例、无产物各给一句人话指引与可点的下一步动作；
- **错态**：失败条标红并写明阶段（字段缺失 / 起草失败 / 择优失败 / 模型不可达 / 编码异常），可重试本条；整批失败给降级说明。

破坏性操作（清空本批草稿、批量确认回写、导出覆盖）弹二次确认，文案写明影响条数。键盘可达：表格、编辑区、动作按钮均可 Tab 到达，焦点环可见，长任务期间不抢焦点。

---

## 5. 后台线程与托盘

`ui/workers.py` 只依赖 `QtCore`：`BatchWorker(QThread)` 通过 `draft_done` / `pick_done` / `item_failed` / `progress` / `finished` 信号把结果送回界面线程，本身不 import 任何 QWidget、不触碰控件。取消采用“当前条完成即停”，`results()` 保留已起草结果，不丢落盘条目。

`ui/tray.py` 提供 `QSystemTrayIcon` 常驻入口：打开主窗口、粘一条主任批注、未完成批次数、退出。粘注对话框可绑定 `finding_id` / `dept_code` / `defect_type`，标记认可或退回；命中患者标识就地报错并拒绝提交。入池统一走注入的 `note_sink` 回调，与批量回流共用 `preference/ingest.py`，不另写一套逻辑。系统托盘不可用时降级为独立小窗口，功能不消失。

---

## 6. 实测证据与机检

真实离屏渲染截图位于 `docs/screenshots/`，由 `scripts/capture_screenshots.py` 采集：

| 截图 | 内容 |
|---|---|
| `main_window_loading.png` | 三栏主窗口与加载/批跑状态 |
| `draft_editor.png` | 草稿编辑区、候选切换、优先序面板 |
| `terminal_session.png` | `doctor` / `batch` 真实终端回显与运行摘要 |
| `export_sheet.png` | 整改意见清单 `.xlsx` 的真实表格片段 |

截图不是设计稿或事后效果图。Windows 离屏环境需设置 `QT_QPA_PLATFORM=offscreen` 与 `QT_QPA_FONTDIR=C:/Windows/Fonts`，并由截图进程临时指定中文字体令牌，否则 Qt 会把中文渲染成方块；脚本已处理这一点。

复检命令：

```bash
pytest tests/test_theme.py tests/test_ui_main_window.py tests/test_ui_widgets.py \
       tests/test_ui_workers.py tests/test_ui_tray.py tests/test_ui_states.py -q
python scripts/capture_screenshots.py --drafts out/e2e/drafts_D01_2026W45.jsonl \
  --xlsx out/e2e/整改意见清单_D01_2026W45.xlsx --cli-log out/cli_session.txt \
  --out docs/screenshots
python cf_ui_ref.py --audit
```

当前机检结果：**0 error / 2 warn**。两条 warn 为 `NO_REDUCED_MOTION` 与 `PX_FONT_SIZE`，均来自 Web/CSS 规则（`@media (prefers-reduced-motion)`、`rem` 字号），对 Qt Widgets + QSS 桌面端不适用；QSS 令牌中已独立定义动效时长与字号阶梯，不引入浏览器字号偏好。

`docs/concepts/visual-target.md` 是视觉目标卡，不是实测证据；目标与实测之间的差距由 README「概念 / 实测对照」小节诚实说明。
