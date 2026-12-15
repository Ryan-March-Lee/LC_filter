← 返回 [AGENT.md](../AGENT.md)

# 阶段五 阶段 0 执行记录：冻结范围与建立基线

> 日期：2026-12-15
> 对应计划：[`stage5-remove-bandpass-refactor-plan.md`](stage5-remove-bandpass-refactor-plan.md)
> 状态：**阶段 0 已完成，阶段 1 尚未开始**

本文件是阶段 0（0.1–0.3）的书面记录，供后续阶段审计和回归对照使用。

## 0.1 基线和工作区边界

### 基线

| 项 | 记录值 |
| --- | --- |
| 工作区 | `D:\Python_project\LC_filter` |
| 分支 | `main` |
| 记录时 HEAD | `9cb8dcb`（`docs: add 500 MHz assessments and stage 5 refactor plan`） |
| 旧带通实验代码基点 | `04cb7b6`（见 0.2） |
| Python 测试 | `uv run pytest -q` → `232 passed in 5.86s` |
| Node 测试 | `node --test tests/core.test.mjs eda/render.test.mjs`（Node v22.24.0）→ `19 tests, 18 passed, 1 failed` |

Node 明细：

- `extension/tests/core.test.mjs`：11 项通过。
- `extension/eda/render.test.mjs`：8 项，7 项通过，1 项失败。
- 已知失败：`extension/eda/render.test.mjs:93` 的 `assert.equal(pad[3], 1000 / 25.4)`，
  `actual 39.370079`，`expected 39.37007874015748`。按决定 D12，该失败不在带通移除
  提交中处理，需另行修复或明确豁免。

### 开始时未提交内容

阶段 0 开始时工作区存在以下未提交内容：

- `AGENT.md`（已修改：追加阶段五计划索引和两份 500 MHz 评估文档索引）
- `docs/dev/stage4-ads-500mhz-assessment.md`（未跟踪）
- `docs/dev/stage4-stepped-lowpass-500mhz-assessment.md`（未跟踪）
- `docs/dev/stage5-remove-bandpass-refactor-plan.md`（未跟踪）

这些内容在阶段 0 记录过程中被整体提交为 `9cb8dcb`，内容未改动；此后工作区干净，
基线以 `9cb8dcb` 为准。

### 工作区边界（受保护内容）

- `AGENT.md`：**仅允许**步骤 5.4 追加本计划及后续文档索引，不覆盖已有条目。
- `docs/dev/stage4-ads-500mhz-assessment.md`：不修改。
- `docs/dev/stage4-stepped-lowpass-500mhz-assessment.md`：不修改。
- 后续所有提交只包含明确列出的文件，不把已有实验报告与代码移除混合提交。
- 不使用 `git reset`、`git clean` 或全工作区 stash。
- 记录时 `git stash list` 为空，工作区无未提交改动。

## 0.2 旧带通实验的复现基点

- 旧带通/耦合线代码的复现提交：
  `04cb7b6d6feffdc56c41bba6a47b24173ea7b7bb`（`04cb7b6`，2026-12-14，
  `docs: add stage 4 precision assessment and ML phase 1 guide`）。
  该提交是带通/耦合模块被移除前最后一个包含它们的提交。
- 外部实验目录（非 Git 仓库），阶段 0 确认保持不变：

| 目录 | 文件数 | 记录时文件清单 SHA-256 |
| --- | --- | --- |
| `D:\ADS_AutoWorkflow_IO\local\LC_filter_precision_20261214` | 192 | `6c34bd9c7396ebd2ec98923b47cd67fac8ddef7cc1b4a602d8aec23091d01361` |
| `D:\ADS_AutoWorkflow_IO\local\LC_filter_500MHz_20261215` | 99 | `28f07c31b75630478363a824a1b5aee456ab3ec11be1aae2cc5ebd53f419a76d` |

文件清单哈希的计算方式：按相对路径排序，对每个文件拼接
`相对路径 + 内容 SHA-256 + LF`，再对拼接结果取 SHA-256。后续如需确认目录未被改动，
可用同一方式复核。

- 旧 ADS 实验通过检出 `04cb7b6` 复现（例如临时 worktree 或旧环境），不尝试让旧脚本
  兼容移除后的新 API，也不在新代码中保留兼容层。
- 阶段 0 未修改上述两个外部目录中的任何文件。

## 0.3 公开 API 契约（冻结）

以下清单是阶段 1–4 删除与保留的审计依据。阶段 0 仅冻结契约，不修改源码。

### 删除清单

**Python 模块与导出**

- 删除文件：`src/lc_filter/synth/bandpass.py`、`src/lc_filter/synth/coupled.py`。
- 从 `lc_filter.synth` 公开导出中删除：
  - 带通：`CoupledSection`、`ParallelCoupledBandpassDesign`、`feed_width_mm`、
    `j_inverters`、`synthesize_parallel_coupled_bandpass`
  - 耦合线：`CoupledAnalysis`、`CoupledGeometry`、`analyze_coupled`、
    `synthesize_coupled`
  - 版图：`build_bandpass_layout`、`bandpass_report`
- `src/lc_filter/synth/layout.py` 删除 `build_bandpass_layout`、`bandpass_report`，
  以及来自 `bandpass` 的 `ParallelCoupledBandpassDesign`、`feed_width_mm` 导入。
- `python -m lc_filter.synth` 删除 `bandpass` 子命令、`_run_bandpass` 和对应分派；
  不保留隐藏别名。

**JS 核心与 UI**

- 删除文件：`extension/core/bandpass.js`、`extension/core/coupled.js`。
- 删除导出：`j_inverters`、`synthesize_parallel_coupled_bandpass`、`feed_width_mm`、
  `analyze_coupled`、`synthesize_coupled`；删除 `extension/core/index.js` 中对两个模块的
  import 和 `export *`。
- `extension/core/layout.js` 删除 `build_bandpass_layout`、`bandpass_report` 及
  `feed_width_mm` 导入。
- `synthesizeFilter` 删除带通分支和 `parallel_coupled_bandpass` summary；不再接受
  `topology: 'bandpass'`。
- iframe UI 删除 `topology` 选择器、`bandpass` 选项、`bandpassFields`、带通参数读取、
  `updateTopology`、topology 事件绑定和带通 summary。

**测试、fixture 与构建产物**

- 删除 Python 测试：`tests/test_bandpass.py`、`tests/test_coupled.py`、
  `tests/test_bandpass_layout.py`。
- 删除 Node 测试：coupled analysis、coupled synthesis、default bandpass；
  改写混合测试中的带通部分。
- fixture 生成器删除 coupled/bandpass 生成流程，删除
  `extension/tests/fixtures/bandpass.json`，并从 `formulas.json` 中移除
  `coupled_points`、`inverters`、`coupled_analysis`、`coupled_synthesis`。
- 重新生成 `extension/iframe/bundle.js`，不手工编辑。

### 保留清单

**Python 公开导出（`lc_filter.synth.__all__` 保留 19 项）**

- 低通：`LowpassSection`、`SteppedLowpassDesign`、`synthesize_stepped_lowpass`
- 微带单线：`MicrostripAnalysis`、`analyze`、`characteristic_impedance`、
  `effective_permittivity`、`synthesize_width`、`guided_wavelength_mm`、
  `electrical_length_deg_to_mm`、`physical_length_mm_to_deg`、
  `open_end_extension_mm`、`ETA0`、`C_MM_PER_S`
- 原型：`chebyshev_g_values`、`butterworth_g_values`
- 低通版图：`stepped_strip_polygon`、`build_stepped_layout`、`design_report`

**Python 内部与 CLI**

- `layout.py` 共享辅助函数：`_r`、`_dedupe`、`_port_pads`、`_segments_polygon`。
- `python -m lc_filter.synth` 保留 `lowpass` 子命令及全部现有选项、`_run_lowpass`、
  `_write_layout` 和写盘前 schema 校验。
- `lc-filter` 根命令仍指向 EDA CLI；`pyproject.toml` 不改动。

**JS 核心与 UI**

- `extension/core/microstrip.js`、`prototype.js`、`lowpass.js` 全部现有导出。
- `extension/core/layout.js` 保留 `stepped_strip_polygon`、`build_stepped_layout`、
  `design_report` 及共享 origin 平移、端口焊盘、地平面逻辑。
- `synthesizeFilter` 冻结为低通专用入口：省略 `topology` 或传
  `topology: 'lowpass'` 时执行低通综合；任何其他 `topology` 值抛出清晰的
  `TypeError`；不再保留 topology 分支。
- 扩展身份与入口不变：UUID、`entry`、命令 ID、菜单入口不改。

**通用 EDA 与协议**

- `layout.json` v1/v2 schema 不变，多 polygon 能力不变。
- 旧带通 `layout.json` 仍可被通用 EDA 渲染（决定 D5）；不收紧 schema、不禁止旧版图。
- EDA 校验、转译、render、DRC 与验收能力全部保留。

### 冻结结论

- 采用 D1、D2、D3：硬移除，不保留弃用别名；CLI 只保留 `lowpass`；扩展 UI 和 JS API
  改为低通专用。
- 采用 D4–D6：通用 schema、旧版图渲染、共享微带/原型/版图能力均不移除。
- 版本提升到 `0.2.0` 按计划留到步骤 6.5，阶段 0 不改版本号。
- 破坏性变更将在发布说明中列出。
