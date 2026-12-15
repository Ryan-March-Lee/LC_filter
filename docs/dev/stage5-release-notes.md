← 返回 [AGENT.md](../AGENT.md)

# 阶段五发布说明：0.2.0 仅低通第一版

> 日期：2026-12-15
> 对应计划：[`stage5-remove-bandpass-refactor-plan.md`](stage5-remove-bandpass-refactor-plan.md)
> 版本：Python `lc-filter` 与 EasyEDA 扩展均为 `0.2.0`
> 状态：**破坏性版本；仅保留阶梯阻抗低通**

## 1. 发布范围

本版本完成阶段五重构：移除平行耦合微带带通与耦合线相关业务逻辑，只保留
阶梯阻抗低通。Python 公开 API、synth CLI 和 EasyEDA 扩展都按低通专用入口
收口，不再提供“名义上保留带通”的兼容层或别名。

## 2. 破坏性变更

### 2.1 Python

- `python -m lc_filter.synth` 只提供 `lowpass` 子命令；`bandpass` 子命令及对应
  参数、处理函数和命令分派已删除，不再保留隐藏别名。
- 删除模块 `lc_filter.synth.bandpass` 与 `lc_filter.synth.coupled`。
- 从 `lc_filter.synth` 公开导出中删除：
  - 带通：`CoupledSection`、`ParallelCoupledBandpassDesign`、`feed_width_mm`、
    `j_inverters`、`synthesize_parallel_coupled_bandpass`
  - 耦合线：`CoupledAnalysis`、`CoupledGeometry`、`analyze_coupled`、
    `synthesize_coupled`
  - 版图：`build_bandpass_layout`、`bandpass_report`
- 旧带通实验脚本不再兼容本版本 API；它们依赖被删除的带通/耦合模块。

### 2.2 EasyEDA 扩展

- 删除 `core/bandpass.js` 与 `core/coupled.js`，核心不再导入或导出带通/耦合
  符号。
- `synthesizeFilter` 冻结为低通专用入口：省略 `topology` 或传 `undefined`、
  `'lowpass'` 时执行低通；`null`、`'bandpass'` 及其他任何非 `'lowpass'` 值
  抛出清晰的 `TypeError`。`'lowpass'` 只是旧低通调用的兼容记号，不是拓扑选择器。
- iframe UI 不再显示 topology 选择器和带通参数，只保留低通参数。
- 扩展 UUID、命令 ID、菜单入口和自检入口保持不变。

## 3. 保留能力

- 阶梯阻抗低通：`synthesize_stepped_lowpass` / `SteppedLowpassDesign`，以及
  低通 synth CLI 的全部现有选项、`build_stepped_layout`、`design_report`。
- 微带单线模型：`analyze`、`synthesize_width`、`effective_permittivity`、
  `characteristic_impedance`、长度换算与 `open_end_extension_mm`。
- 原型：`chebyshev_g_values`、`butterworth_g_values`（含 Butterworth 能力）。
- 通用版图协议：`layout.json` v1/v2 schema、多 polygon、端口焊盘和地平面逻辑
  不变，不因移除带通而收紧。
- 通用 EDA：校验、转译、render、DRC、PNG/Gerber 导出和重开验收能力全部保留。
- JS 核心 `microstrip.js`、`prototype.js`、`lowpass.js` 与共享 layout 辅助函数。

## 4. 旧带通实验与旧版图

- 旧带通/耦合线实验可通过提交 `04cb7b6`
  （`04cb7b6d6feffdc56c41bba6a47b24173ea7b7bb`）复现；该提交保留移除前的
  带通模块与阶段四实现。外部实验目录：
  - `D:\ADS_AutoWorkflow_IO\local\LC_filter_precision_20261214`
  - `D:\ADS_AutoWorkflow_IO\local\LC_filter_500MHz_20261215`
- 外部实验脚本把源码路径写死为 `D:\Python_project\LC_filter\src`；复现时需把
  该路径检出到 `04cb7b6`，或复制脚本并改指旧检出。
- 旧带通 `layout.json` 仍可被 `lc_filter.eda`（v1/v2 通用链路）校验、转译和渲染；
  本版本不做版图拓扑识别，不拒绝旧版图，也不恢复带通综合能力。该边界由
  `tests/fixtures/legacy-bandpass-v2.json` 的 validate/translate/dry-run 回归固定。
- 扩展 `renderLayout` 仍只接受 v2 版图（阶段四起即如此）；旧 v1 版图走 Python EDA 链路。

## 5. 验证结果

- Python：`uv run pytest -q` → `192 passed`（新增旧版图兼容与扩展资产契约回归）。
- Node：`node --test tests/core.test.mjs eda/render.test.mjs` → `16 passed`。
- 旧版图兼容：`tests/fixtures/legacy-bandpass-v2.json` 的 validate/translate 与
  `--dry-run` 通过，固定 D5 的通用 EDA 边界。
- 扩展资产：版本一致性、iframe DOM 引用与已删除带通控件的静态契约测试通过。
- 外部实验基线：剔除 `__pycache__` 后重算三个目录清单，见阶段 0 基线记录。
- 构建：`uv build` 成功；`npm run build`（`build:iframe` + `.eext` 打包）成功。
- 包内容审计：新建 wheel 与 `0.2.0` eext 不含 `bandpass.py`、`coupled.py`、
  `core/bandpass.js`、`core/coupled.js` 或带通综合 fixture；`tests/fixtures/legacy-bandpass-v2.json`
  仅作通用 EDA 历史版图回归，不进入包。旧版本生成物保留在
  `build/`、`dist/` 中作历史产物，不进入源码提交。
- 低通端到端：低通 synth CLI 生成 `layout.json` 与报告，EDA `--dry-run` 通过；
  EasyEDA Pro `4.1.128.eafc08c8` 实机 render 通过，重开读回校验通过，
  DRC **0 违规**，PNG 与 Gerber 导出成功。
- 兼容边界：阶段四旧带通 `layout.json` 的 `--dry-run` 校验/转译仍通过，
  多 polygon v2 通用 EDA 回归继续通过。

## 6. 已知限制

- 当前只支持阶梯阻抗低通；带通/耦合线综合不再提供。
- 旧带通版面只能被通用 EDA 渲染，不会被本工具重新综合或调谐。
- 扩展 `renderLayout` 只接受 v2 版图（阶段四起即如此）；旧 v1 版图仅由
  `lc_filter.eda` 链路处理。
- 低通 DRC 通过不代表射频性能达标，投产前仍需实测或全波验证。
