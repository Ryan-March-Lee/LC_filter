← 返回 [AGENT.md](../AGENT.md)

# 阶段五重构计划：移除平行耦合带通，仅保留阶梯阻抗低通

> 日期：2026-12-15
> 状态：**计划已落盘，阶段 0 已完成（见 [阶段 0 基线记录](stage5-phase0-baseline.md)），阶段 1 尚未开始**
> 目标：第一版仅保留阶梯阻抗低通，移除平行耦合微带带通及耦合线相关业务逻辑。
> 原则：小步骤提交、先解引用再删除、保留共享微带与通用 EDA 能力、历史实验可追溯。

## 1. 目标与非目标

### 1.1 目标

1. Python 综合模块只保留阶梯阻抗低通。
2. `python -m lc_filter.synth` 只提供 `lowpass` 子命令。
3. EasyEDA 扩展只展示低通参数，不再提供拓扑切换。
4. 删除耦合线分析、综合、Cohn 倒相器、带通版图与专属报告逻辑。
5. 删除带通/耦合专属测试和 fixture，保留共享测试。
6. 当前文档只描述低通；历史 ADS/ML 文档保留并标注范围。

### 1.2 非目标

本计划**不**进行以下工作：

- 不修改低通综合算法、微带单线模型或 Chebyshev/Butterworth 原型。
- 不收紧 `layout.json` schema，不禁止 EDA 渲染旧带通版图。
- 不删除 `build/`、`dist/` 或外部 ADS 实验目录中的历史产物。
- 不重写历史实验报告，不删除带通研究结论。
- 不顺便修复与本次移除无关的既有问题；如需修复，单独提交。
- 不修改两份 500 MHz 评估报告的正文；它们保持为独立历史记录。

## 2. 调研结论与规模

依赖方向：

```text
bandpass → coupled → microstrip
bandpass → prototype
layout → bandpass
synth/__init__、synth/__main__ → bandpass/coupled/layout
```

阶梯阻抗低通只依赖 `lowpass.py`、`microstrip.py`、`prototype.py` 和共享 layout
辅助函数，不依赖 `bandpass.py` 或 `coupled.py`。

| 工作项 | 规模 |
| --- | --- |
| 删除 Python 带通/耦合模块 | 2 个文件，约 720 行 |
| 删除 JS 带通/耦合模块 | 2 个文件，约 347 行 |
| 改写 Python 主链路 | 3 个文件，约 305 行带通逻辑移除 |
| 改写扩展核心与 UI | 5 个源码/配置文件 |
| 删除 Python 带通测试 | 3 个文件，43 项 |
| 删除 Node 带通/耦合测试 | 3 项，改写 4 项 |
| 改写 fixture 生成器与共享 fixture | 2 个文件 |
| 同步现行文档 | 5–7 个文件 |
| 预计剩余测试 | Python 189 项；Node 16 项 |

整体为**中等规模、低算法风险、中等 API/UI 回归风险**。按本计划拆步后，单步工作量
控制在 15 分钟至 2 小时，整体建议按 1.5–3 个工作日估算。

## 3. 工作量标记

| 标记 | 含义 | 建议时长 |
| --- | --- | --- |
| XS | 机械删除、配置或文档注释 | 15–30 分钟 |
| S | 单一模块改写与局部测试 | 30–60 分钟 |
| M | 跨两个模块或需要同步测试 | 1–2 小时 |

每个步骤应单独形成可审查的提交；若步骤超出半天，继续拆分，不合并成“大重构提交”。

## 4. 技术决定

| 编号 | 决定 | 理由 |
| --- | --- | --- |
| D1 | **硬移除，不保留弃用别名** | 第一版明确只支持低通，保留别名会持续维持耦合线依赖和测试负担 |
| D2 | Python synth CLI 删除 `bandpass` 子命令 | CLI 是公开入口，保留名义选项会造成误导 |
| D3 | 扩展 UI 删除 topology 控件；JS API 改为低通专用 | 避免留下永远只有低通的下拉框和无效分支 |
| D4 | 保留通用 `layout.json` v1/v2 schema 和多 polygon 能力 | EDA 层接收通用几何，不应为移除一个拓扑而削弱协议 |
| D5 | 允许旧带通 `layout.json` 继续被 render | 第一版不做版图拓扑识别；阻止旧版图属于独立范围 |
| D6 | 保留 `microstrip.py`、`prototype.py` 和共享 layout 辅助函数 | 低通直接依赖；`open_end_extension_mm`、Butterworth 也属于通用能力 |
| D7 | 历史 ADS/ML 文档保留，加“历史/已移除拓扑”说明 | 保留实验证据，不抹去研究过程 |
| D8 | 旧 ADS 实验固定到移除前提交 `04cb7b6` | 外部脚本直接导入带通 API，移除后不能基于新代码直接复现 |
| D9 | 项目与扩展按破坏性 API 变更提升到 `0.2.0` | 公开 Python/JS API 和 CLI 行为发生变化 |
| D10 | 生成文件只通过构建产生，不手工编辑 | `bundle.js`、wheel、eext 均为产物，手工修改会掩盖源文件遗漏 |
| D11 | 不做全局自动格式化 | 避免产生与移除无关的大面积 diff |
| D12 | 既有 Node 测试失败单独处理 | 当前 `render.test.mjs:93` 已有 mil 严格相等失败，不应混入带通移除提交 |

## 5. 分阶段执行计划

### 阶段 0：冻结范围与建立基线

#### 0.1 记录基线和工作区边界（XS）

**执行策略**

- 记录当前 HEAD、Python 测试结果和 Node 测试结果。
- 列出当前未提交文件，明确保护既有内容：
  - `AGENT.md`：仅允许步骤 5.4 追加本计划索引，不覆盖已有条目。
  - `docs/dev/stage4-ads-500mhz-assessment.md`：不修改。
  - `docs/dev/stage4-stepped-lowpass-500mhz-assessment.md`：不修改。
- 后续所有提交只包含明确列出的文件。

**技术决定**

- 不使用 `git reset`、`git clean` 或全工作区 stash。
- 不把已有实验报告与代码移除混合提交。

**验收标准**

- 基线记录为 Python `232 passed`。
- Node 基线记录为 `18 passed, 1 failed`，并注明失败位置 `extension/eda/render.test.mjs:93`。

#### 0.2 归档旧带通实验的复现基点（XS）

**执行策略**

- 在重构说明中记录旧实验基于提交 `04cb7b6`。
- 确认外部目录 `LC_filter_precision_20261214` 和 `LC_filter_500MHz_20261215` 保持不变。
- 不尝试让旧 ADS 脚本兼容移除后的新 API。

**技术决定**

- 历史实验通过旧提交复现，不在新代码中保留兼容层。

**验收标准**

- 计划或提交说明中包含旧提交号和外部实验目录。
- 外部实验文件无改动。

#### 0.3 确认公开 API 契约（XS）

**执行策略**

- 确认 Python 公开导出只保留低通与共享模型。
- 确认扩展 `synthesizeFilter` 不再接受 topology，或只接受低通并清晰拒绝其他值。
- 确认 CLI 帮助只显示 `lowpass`。

**技术决定**

- 采用 D1、D2、D3：硬移除，不保留带通入口。
- 将 API 破坏性变更写入发布说明。

**验收标准**

- 形成书面的 API 删除清单和保留清单，作为后续审计依据。

---

### 阶段 1：Python 主链路解耦与删除

#### 1.1 先解耦 `synth/layout.py`（M）

**执行策略**

- 删除 `ParallelCoupledBandpassDesign`、`feed_width_mm` 导入。
- 删除 `build_bandpass_layout` 和 `bandpass_report`。
- 保留 `_r`、`_dedupe`、`_port_pads`、`_segments_polygon`、`stepped_strip_polygon`、
  `build_stepped_layout`、`design_report`。

**技术决定**

- 先改调用方，再删除模块，避免中间状态 import 失败。
- 不把共享辅助函数误判为带通专用。

**验收标准**

- 低通 layout 输出与改动前一致。
- `tests/test_layout.py`、`tests/test_pads.py` 通过。

#### 1.2 清理公开导出与 synth CLI（M）

**执行策略**

- 改写 `synth/__init__.py`，删除带通/耦合导入与 `__all__` 条目。
- 改写 `synth/__main__.py`，删除带通参数、`_run_bandpass` 和命令分派。
- 保留 `_write_layout`、`_run_lowpass` 和写盘前 schema 校验。

**技术决定**

- `lc-filter` 根命令仍指向 EDA CLI，不修改 `pyproject.toml` 来“移除” synth 子命令。
- 不新增替代命令或隐藏别名。

**验收标准**

- `python -m lc_filter.synth --help` 只显示 `lowpass`。
- 低通 CLI 可正常生成 layout 和 report。

#### 1.3 删除 Python 带通与耦合模块（XS）

**执行策略**

- 删除 `src/lc_filter/synth/bandpass.py`。
- 删除 `src/lc_filter/synth/coupled.py`。
- 更新 `microstrip.py` 文件头中残留的耦合线假设说明。

**技术决定**

- 保留 `microstrip.py` 算法不变，只改文档字符串。
- 不删除 `open_end_extension_mm` 或 Butterworth 工具。

**验收标准**

- `lc_filter.synth` 可正常 import。
- 全仓库 Python 源码无带通/耦合业务 import。

---

### 阶段 2：Python 测试收敛

#### 2.1 删除带通/耦合专属测试（XS）

**执行策略**

删除：

- `tests/test_bandpass.py`（16 项）
- `tests/test_coupled.py`（19 项）
- `tests/test_bandpass_layout.py`（8 项）

**技术决定**

- 保留 `test_microstrip.py`、`test_prototype.py`、`test_lowpass.py`、
  `test_layout.py`、`test_pads.py` 及通用 EDA 测试。

**验收标准**

- Python 测试数量由 232 降为 189。

#### 2.2 补充低通 CLI 与 API 边界回归（S）

**执行策略**

- 在现有 layout/CLI 测试中确认低通命令仍可用。
- 确认 `bandpass` 不再是合法 synth 子命令。
- 如采用低通专用 JS/Python API，增加拒绝非法 topology 的清晰错误测试。

**技术决定**

- 不测试“私有模块文件不存在”，只测试公开行为，避免测试与实现细节绑定。

**验收标准**

- `uv run pytest -q` 为 `189 passed`。
- 低通 CLI 冒烟通过，带通命令返回非零退出码。

---

### 阶段 3：扩展 JS 核心与 UI 移除

#### 3.1 解耦扩展 `core/index.js` 与 `core/layout.js`（M）

**执行策略**

- 删除 coupled/bandpass import 和 export。
- 将 `synthesizeFilter` 改为低通专用入口。
- 删除 `build_bandpass_layout`、`bandpass_report` 及 `feed_width_mm` 导入。
- 保留共享 layout、origin 平移、port pad 和地平面逻辑。

**技术决定**

- 采用 D3：不在 UI 或 API 中保留名义 topology。
- 先改引用再删除 JS 模块。

**验收标准**

- 扩展核心可 import。
- 低通 design/layout/report/summary 与 Python fixture 一致。

#### 3.2 删除扩展带通与耦合模块（XS）

**执行策略**

- 删除 `extension/core/bandpass.js`。
- 删除 `extension/core/coupled.js`。
- 更新 `extension/extension.json` 的描述，移除带通说明。

**技术决定**

- 保留命令 ID、UUID 和菜单入口，避免无关的扩展身份变更。

**验收标准**

- 扩展核心无带通/耦合 import。
- 扩展加载入口不变。

#### 3.3 清理 iframe UI（M）

**执行策略**

- 修改 `extension/iframe/app.js`：
  - 删除带通字段读取、`updateTopology` 和带通 summary。
  - 删除 topology 事件绑定。
- 修改 `extension/iframe/index.html`：
  - 删除 topology 选择器、bandpass option 和 `bandpassFields`。
  - 保留全部低通参数。
- 检查被删除 DOM ID 的所有引用。

**技术决定**

- UI 与事件逻辑同批修改，避免空引用。
- 版本显示不一致可作为独立小修复，不与移除逻辑绑定。

**验收标准**

- 页面只显示低通参数。
- 修改参数后可正常生成低通版图，无控制台空引用错误。

#### 3.4 重建 iframe bundle（XS）

**执行策略**

- 运行 `npm run build:iframe`。
- 不手工编辑 `extension/iframe/bundle.js`。

**技术决定**

- bundle 是生成产物，以源文件和构建命令为准。

**验收标准**

- 新 bundle 不再包含带通/耦合业务代码。
- 构建命令成功。

---

### 阶段 4：扩展测试与 fixture 迁移

#### 4.1 迁移 fixture 生成器与共享数据（S）

**执行策略**

- 改写 `extension/tests/generate_fixtures.py`：
  - 删除 coupled/bandpass import。
  - 删除 `coupled_points`、`inverters`、`coupled_analysis`、`coupled_synthesis`。
  - 删除带通 fixture 生成流程。
- 重新生成 `extension/tests/fixtures/formulas.json`。
- 删除 `extension/tests/fixtures/bandpass.json`。

**技术决定**

- `formulas.json` 由生成器产生，不手工删除字段后继续使用。
- 保留微带、原型和低通 fixture。

**验收标准**

- 生成器可独立运行。
- fixture 中只剩微带、原型和低通数据。

#### 4.2 收敛 Node 测试（S）

**执行策略**

- 在 `extension/tests/core.test.mjs` 删除：
  - coupled analysis；
  - coupled synthesis；
  - default bandpass。
- 改写原型、origin、standalone layout、invalid inputs 四项混合测试。
- 保留 `extension/eda/render.test.mjs` 的 8 项通用测试。

**技术决定**

- 既有 mil 严格相等失败按 D12 单独记录；若发布要求全绿，先独立修复或明确豁免。
- 不通过删除通用 render 测试来“制造全绿”。

**验收标准**

- Node 测试总数由 19 降为 16。
- 在不处理既有失败时，结果为 `15 passed, 1 known failure`。

---

### 阶段 5：文档与历史范围同步

#### 5.1 更新当前产品说明（S）

**执行策略**

- 更新 `README.md`：只描述阶梯阻抗低通，更新测试总数。
- 更新 `extension/core/README.md`：删除 topology、带通参数和耦合导出说明。

**技术决定**

- 当前说明只描述受支持功能，不把带通写成“暂不可用但保留入口”。

**验收标准**

- README 中的命令和 API 示例只包含低通。

#### 5.2 更新实施文档的当前范围（M）

**执行策略**

- 更新 `docs/dev/stage4-implementation.md`：
  - 顶部增加“历史实现记录，带通已于阶段五移除”的说明。
  - 删除或标注已停用的 bandpass CLI。
  - 更新当前模块树、测试数量和已知限制。
- 更新 `docs/implementation-plan.md` 与 `docs/layout-json.md` 的当前范围说明。

**技术决定**

- 保留阶段四历史事实，不用新文档覆盖旧研究过程。
- schema 规则本身不改，只改拓扑相关说明。

**验收标准**

- 读者能明确区分“当前支持低通”和“阶段四曾支持带通”。

#### 5.3 标注历史实验与 ML 指南（XS）

**执行策略**

- 在 `stage4-ads-precision-assessment.md`、`stage4-ml-correction-phase1-guide.md`
  增加历史范围说明。
- 两份 500 MHz 评估报告保持正文不变，不追加、不改写。

**技术决定**

- 历史结果仍有效，但对应代码需通过旧提交复现。
- ML 指南标记为“待按低通范围重定”，不直接删除。

**验收标准**

- 历史文档不再被误认为当前带通功能的使用说明。

#### 5.4 同步文档索引（XS）

**执行策略**

- 在 `AGENT.md` 中更新阶段四描述，登记本计划。
- 保留已有两份 500 MHz 评估文档索引。
- 将本计划的索引行与已有改动一起审查，避免覆盖。

**技术决定**

- 只做精确的局部编辑，不重写整个 `AGENT.md`。

**验收标准**

- `AGENT.md` 能链接到本计划，且原有索引不丢失。

---

### 阶段 6：构建、验收与发布准备

#### 6.1 独立处理既有 Node 失败（S，可选前置）

**执行策略**

- 若发布门槛要求 Node 全绿，将 `render.test.mjs:93` 的严格相等改为合理容差比较。
- 该修复单独提交，不混入带通移除。

**技术决定**

- 不把既有失败归因于本次重构，也不静默忽略。

**验收标准**

- 独立修复后 Node 16 项全部通过；或发布说明明确记录既有失败豁免。

#### 6.2 包内容审计（S）

**执行策略**

- 运行 `uv build`。
- 运行 `npm run build`。
- 检查 wheel 和 eext 内容，确认不再包含：
  - `bandpass.py`、`coupled.py`
  - `core/bandpass.js`、`core/coupled.js`
  - 带通 UI 字段与 fixture。

**技术决定**

- 不提交 `build/`、`dist/` 生成物，只提交源代码和构建配置变化。

**验收标准**

- 构建成功，包内无带通业务模块。

#### 6.3 低通端到端冒烟（M）

**执行策略**

- 运行低通 synth CLI，生成新的 layout/report。
- 运行 EDA `--dry-run`。
- 如 EasyEDA 客户端可用，执行一次低通实机 render。
- 检查 DRC、PNG/Gerber 和重开验收结果。

**技术决定**

- 以低通端到端结果作为发布门槛，而不是只依赖单元测试。
- 新产物写入新的 build 目录，不覆盖历史带通实验。

**验收标准**

- CLI、JSON 校验、dry-run 均通过。
- 实机可用时低通 render 验收通过。

#### 6.4 最终关键词与 diff 审计（S）

**执行策略**

- 在 `src`、`extension`、`tests` 中审计：
  - `parallel_coupled`
  - `bandpass`
  - `coupled`
  - `cohn`
  - `eps_eff_even`、`eps_eff_odd`、`z0e`、`z0o`
- 允许历史说明和明确的拒绝测试命中。
- 审查最终 diff，确认无共享微带能力或通用 EDA 能力被误删。

**技术决定**

- 关键词审计是辅助手段，最终以 import 关系、测试和构建结果为准。

**验收标准**

- 受控源码和测试无带通/耦合业务残留。
- 低通测试、构建和冒烟结果均达到预期。

#### 6.5 版本与发布说明（XS）

**执行策略**

- 项目版本与扩展版本提升到 `0.2.0`。
- 发布说明列出：
  - 删除的 CLI/API。
  - 保留的低通与共享模型。
  - 旧带通实验的复现提交。
  - 旧带通 layout 仍可被通用 EDA 渲染这一边界。

**技术决定**

- 版本提升放在所有删除和文档同步之后，避免中间提交版本混乱。

**验收标准**

- 版本号一致，发布说明完整，破坏性变更明确可见。

## 6. 提交拆分建议

建议至少拆为以下可审查提交：

1. `docs: record bandpass removal refactor plan`
2. `refactor: detach lowpass layout from bandpass`
3. `refactor: remove bandpass from synth public API and CLI`
4. `refactor: delete coupled-line synthesis modules`
5. `test: remove bandpass-only Python coverage`
6. `refactor: make extension core lowpass-only`
7. `refactor: remove bandpass controls from extension UI`
8. `test: migrate extension fixtures and coverage`
9. `docs: update supported topology and archive historical notes`
10. `build: verify lowpass-only packages and end-to-end flow`
11. `chore: release 0.2.0 lowpass-only first version`

如既有 Node 测试失败需要先修复，增加一个独立提交，不并入上述带通移除提交。

## 7. 总体验收清单

- [ ] Python 测试 `189 passed`
- [ ] Node 测试 16 项；既有失败已独立修复或明确豁免
- [ ] synth CLI 只提供 `lowpass`
- [ ] 扩展 UI 只显示低通参数
- [ ] wheel/eext 不含带通或耦合模块
- [ ] 低通 CLI → layout → EDA dry-run 通过
- [ ] EasyEDA 客户端可用时低通实机 render 通过
- [ ] 当前文档只描述低通，历史文档已标注
- [ ] 旧 ADS 实验仍可通过提交 `04cb7b6` 复现
- [ ] `AGENT.md` 与两份 500 MHz 评估报告未被误覆盖
- [ ] 无共享微带模型、原型或通用 EDA 能力被误删

## 8. 回退策略

- 每个阶段单独提交，可逐级回退，不做不可分割的大提交。
- 若扩展 UI 迁移出现问题，可单独回退阶段 3–4，不影响已完成的 Python 低通主链路。
- 若文档同步滞后，可先发布代码，再补文档；但发布说明必须明确当前支持范围。
- 不通过恢复带通模块来解决低通回归；低通回归应在其自身提交中定位和修复。
