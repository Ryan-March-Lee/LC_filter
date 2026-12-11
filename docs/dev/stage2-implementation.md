← 返回 [AGENT.md](../AGENT.md)

# 阶段二实现说明：JSON 校验与 CLI 转译层

> 更新日期：2026-12-11
> 输入契约：[`layout.json` 格式 version 1](../layout-json.md)
> 前置基础：[阶段一实机验证记录](stage1-verification.md)、[API 文档与实测差异](../api-doc-discrepancies.md)

## 1. 当前状态

阶段二已完成：**56 项自动化测试全部通过，最终 `uv build` 成功且 wheel 包含 Schema 与 JS 模板；JLCEDA Pro 4.1.128.eafc08c8 最终实机运行 live7 的渲染、保存、重新打开和增强读回验收成功**。阶段三随后已完成，PNG、Gerber 和 DRC 的实机结果见 [阶段三实现说明](stage3-implementation.md)。

| 项目 | 状态 |
| --- | --- |
| `layout.json` version 1 契约 | 已记录，并有 `src/lc_filter/eda/layout.schema.json` |
| Python 校验与转译模块 | 已实现 `translator.py`、`cli.py`、`renderer.py` 与 JS 模板 |
| `python -m lc_filter.eda render` | 已实现 `render`/`validate` 子命令；实机运行返回 `ok:true` |
| `--dry-run --preview-plan` | 已实现并验证：仅校验转译并写出指定 JSON，不调用客户端 |
| 自动化测试 `uv run pytest` | 已执行：**56 项全部通过**，详见第 8 节 |
| 打包 `uv build` | **最终版本通过**；已确认 wheel 包含 `layout.schema.json` 与 JS 模板 |
| 客户端实机渲染 | **通过**：JLCEDA Pro `4.1.128.eafc08c8`，最终 live7 返回 `ok:true` |
| 工程读回 | **通过**：对象数量、层、网络、几何、通孔尺寸、板框线宽及文本字号/线宽/旋转均符合预期 |
| PNG/Gerber/DRC | 阶段二结束时未执行；阶段三现已完成，详见 [阶段三实现说明](stage3-implementation.md) |

最终成功工程：`build/stage2-live7/lc-stage2-two-layer/lc-filter-20261211-152342-612589.eprj3`。
运行报告为 `build/stage2-live7/report.json`，逐步 CLI 日志位于 `build/stage2-live7/logs/`。

## 2. 目标与范围

阶段二把阶段一的固定绘图脚本整理为可复用的 Python → CLI 适配层：

```text
layout.json
  → Python 读取并严格校验
  → 单位转换与图元参数组织（mm → mil）
  --dry-run→ 仅输出转译计划 JSON
  → 通过 --code-file 调用 JS 绘图扩展
  → 在新建工程中创建板框、铜皮、通孔和丝印
  → 检查 CLI 与绘图业务返回值
```

阶段二负责“输入合法且能转译”，并包含基本的重新打开读回核对；不把完整的保存验收、DRC、Gerber 内容级校验或射频性能验收混入完成声明。

## 3. 模块职责

计划与实施顺序中的模块划分保持一致：

| 模块 | 职责 |
| --- | --- |
| `src/lc_filter/eda/__main__.py` | 提供 `validate` 和 `render` 子命令、dry-run 与统一错误输出 |
| `src/lc_filter/eda/cli.py` | 定位/调用立创 CLI，构造参数，解析返回 JSON，检查退出码与顶层 `ok`，管理本次创建的 session |
| `src/lc_filter/eda/translator.py` | 校验 `layout.json`，转换层名和单位，生成与客户端 API 对应的转译计划 |
| `src/lc_filter/eda/renderer.py` | 编排新建工程、打开 PCB、执行绘图、检查业务返回值、复制工程、重新打开验证与清理 |
| `src/lc_filter/eda/templates/create_project.js` | 创建工程骨架，遵循阶段一确认的 `createProject()` 实际行为 |
| `src/lc_filter/eda/templates/render_layout.js` | 读取工程目录内的数据文件并调用 PCB 图元 API |
| `src/lc_filter/eda/templates/verify_layout.js` | 在重新打开的工程中核对对象数量、层、网络、几何与通孔尺寸 |

具体文件名可在实现中调整，但职责不应重新合并成无法独立校验的巨型脚本。

## 4. 校验规则

校验必须在调用客户端或创建工程之前完成。非法输入应返回非零退出码和可定位到 JSON 路径的错误，不能只在 JavaScript 端失败后才报告。

### 4.1 结构与字段

- 根对象只允许 `schema_version`、`units`、`name`、`board`、`copper`、`vias`、`texts`、`nets`。
- `schema_version == 1`，`units == "mm"`；根对象 `name` 为 1～128 字符，字母或数字开头，仅含字母、数字、下划线和连字符，防止路径穿越。
- `board`、每个铜皮、每个通孔和每段文本都禁止额外字段。
- 缺少必填字段、类型错误、未知枚举值均报错；未知字段不能静默忽略。
- 输入文件最大 5 MiB；非 UTF-8 输入返回 JSON 读取错误。
- JSON 数值必须有限；拒绝布尔值冒充数值以及非标准 `NaN`/`Infinity`。

### 4.2 几何

- 板框和铜皮多边形均含 3～1000 个顶点，每个顶点为两个有限数值；所有多边形顶点总数最多 10000。
- 多边形隐式闭合，不重复首点；不允许连续重复点、零长度边、零面积或自交。
- 非相邻边不得相交或接触；不强制顺时针或逆时针。
- 只支持实心简单多边形铜皮，不支持孔洞、圆弧或复合多边形。
- 坐标保持 X 右、Y 上，不做 Y 翻转。

### 4.3 网络、尺寸与层

- `nets` 中名称为 1～128 字符且至少含一个非空白字符，内部可含空格，且不重复；所有铜皮和通孔的 `net` 必须已声明。
- `copper` 最多 100 项，`vias` 最多 10000 项，`texts` 最多 1000 项，`nets` 最多 10000 项。
- 通孔中心坐标有限，钻孔直径与外径均在 `[0.001, 10000] mm`，且外径严格大于钻孔直径。
- 文本字号与线宽均在 `[0.001, 10000] mm`；可选 `rotation` 为有限角度，省略时为 `0`。
- 层名只接受 Schema 枚举：`top`、`bottom`、`top_silkscreen`、`bottom_silkscreen`；板框固定使用层 `11`。

### 4.4 不支持的能力

`ports`、无端口焊盘、器件、盲埋孔、数字层号及任何扩展字段都必须明确拒绝。通孔只能使用独立 `PCB_PrimitiveVia`，不得退化为 `PCB_PrimitivePad`。

当前实现通过递归有限数值检查拒绝 `NaN`/`Infinity`；相关回归测试已通过。

### 4.5 转换安全

mm → mil 转换后继续检查几何：不得因舍入而坍缩、产生零长度边或零面积，不得出现零尺寸；通孔转换后也必须满足钻孔直径严格小于外径。资源上限与最小尺寸在绘图前拒绝，避免无界几何进入客户端。

## 5. 转译规则

| JSON 对象 | EDA 图元 | 层/网络处理 |
| --- | --- | --- |
| `board.outline_mm` | `PCB_PrimitivePolyline` | 层 `11`，无网络 |
| `copper[]` | `PCB_PrimitiveFill`（实心） | `top → 1`，`bottom → 2`，携带声明网络 |
| `vias[]` | `PCB_PrimitiveVia` | 独立通孔图元，携带钻孔直径、外径、坐标与网络 |
| `texts[]` | `PCB_PrimitiveString` | `top_silkscreen → 3`，`bottom_silkscreen → 4` |

所有长度和坐标按 `value_mil = value_mm × 1000 / 25.4` 转换。`translator.py` 生成的内部计划使用 mil，保留公开 JSON 的 X 右、Y 上顺序，且不包含文件路径；数值保留到小数点后 9 位，相同输入可得到相同计划。

本机 JLCEDA Pro **4.1.128** 联调实测：**多边形源数组必须保持正 Y 向上，不做在线文档所述的 SVG Y 取反**。取反后 Fill 会创建异常 phantom 对象，随后 `getState_PrimitiveId` 报 `primitiveId undefined`。该现象作为**本地运行时临时差异**记录，原因尚未确认，不据此宣称官方文档整体错误；升级客户端时需重新回归。通孔使用独立 `PCB_PrimitiveVia`，其中心坐标同样保持 X 右、Y 上。

Fill 使用复杂多边形。实机联调确认：轴对齐矩形使用 `R` 路径；其他多边形使用 `L` 路径时，必须在转译端**显式追加首点闭合**。公开 `layout.json` 仍保持隐式闭合、不重复首点，显式闭合由 JS 模板完成。示例中的 L 形凹铜皮已通过该方式实机创建、保存和读回，不再属于待验证能力。

保存后，客户端会把矩形 `R` 规范化成不同起点或方向的 `L`。因此读回验收不再要求源数组逐项相等，而是提取顶点后进行**循环起点无关、方向无关**的几何比较。Via 尺寸按 0.1 mil 量化且部分值被截断，读回容差为 `0.101 mil`；其他几何容差为 `0.051 mil`。矩形焊盘异常不影响本 Schema，因为本 Schema 不支持焊盘。

实心 Fill 的 `lineWidth` 在本机读回固定为 **0.2 mil**，而非创建时传入的 10 mil。该属性对实心 Fill 没有图形效果，因此读回验收**不核对实心 Fill 的轮廓线宽**，也不宣称已核对；板框线宽和文本字号/线宽/旋转则属于增强读回核对项。

## 6. Python CLI

项目命令入口 `lc-filter` 已接通，等价于 `python -m lc_filter.eda`。仅校验输入：

```bash
uv run lc-filter validate examples/layout.json
```

### 6.1 正常渲染

`render` 也可写作 `uv run lc-filter render ...`。先启动嘉立创 EDA 专业版客户端，在项目根目录运行：

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage2
```

正常 `render` 的 `--output` 必须是**新目录或空目录**；非空目录会被拒绝，防止覆盖之前的 `report.json`、`render-plan.json` 或 `logs/`。重复运行请使用新的输出目录。

### 6.2 仅校验并输出转译计划

```bash
uv run python -m lc_filter.eda render examples/layout.json --dry-run --preview-plan build/preview-plan.json
```

`--dry-run` 只做读取、校验和转译，并写出 `--preview-plan` 指定的 JSON；它不启动客户端、不创建工程、不调用绘图 API，也不生成 PCB 工程产物。该模式用于在实机运行前检查输入和转译结果，不能替代实机验证。参数名以实际代码 `--preview-plan` 为准。

## 7. CLI 与 session 管理

- 绘图脚本通过 CLI `--code-file` 传递，避免把大段 JavaScript 放在命令行中。
- 大几何数据通过工程目录内的文件传递，由 JS 读取，避免命令行长度限制。
- 同时检查进程退出码、CLI 顶层 `ok` 和绘图业务返回值；任一层失败都不能报告成功。
- 只关闭本次适配层创建的 session，不关闭用户自行打开的会话。
- 失败运行也会清理本次创建的精确工作区工程；路径必须位于本次返回的工作区根目录、名称符合本次生成前缀且包含本次工程索引，否则拒绝删除。
- 验证失败时先关闭本次 session，再删除工程；复制到输出目录前即设置清理责任，`copytree` 中途失败也会删除本次复制的部分未验收工程。两种失败路径均保留诊断 `logs/` 与 `report.json`。
- 新建/打开工程使用绝对路径，并遵循阶段一确认的 `data[].pcb` 运行时结构。
- 不手工修改客户端生成的 `.epcb2` 记录。
- 正常渲染要求 `--output` 为新目录或空目录，并在 `logs/` 保留每步 CLI JSON。
- 正常输出包含 `layout.json`、`render-plan.json`、`report.json`、`logs/` 和复制后的工程目录；渲染流程还会重新打开工程执行读回核对。当前不输出 PNG 或 Gerber。
- 重新打开工程后，必须等待 PCB 文档 ready 再读取 `render-plan.json`；立即读取会与工程激活时序竞争。验证模板已按此顺序执行并通过实机验收。

## 8. 自动化验证

统一测试命令：

```bash
uv run pytest
```

测试至少覆盖：

1. 合法最小版图通过校验，并生成预期层映射和 mil 数值。
2. 所有必填字段、类型、枚举、有限数值和额外字段规则，包括安全工程名、布尔值不是数值、非 UTF-8 输入、文件与数组/顶点资源上限。
3. 板框与铜皮多边形的重复首点、重复点、零面积、自交、相邻边重叠和非法顶点，以及 mil 转换后的坍缩/零尺寸拒绝。
4. 网络未声明、重复网络、非正尺寸及钻孔直径不小于外径。
5. 文本 `rotation` 省略与显式角度、正文字号/线宽。
6. 通孔映射为 `PCB_PrimitiveVia`，不会生成焊盘。
7. `--dry-run` 写出转译计划且不调用客户端；`validate` 与 `lc-filter` 命令入口行为正确。
8. CLI 非零退出、顶层 `ok:false`、业务 `stageError` 等失败不会被报告为成功。
9. 输出目录必须为新目录或空目录；只清理本次创建的 session 和精确工作区工程；验证失败先关 session 再删工程，部分复制失败也清理部分工程并保留诊断文件。

### 当前执行结果

最终已实际执行 `uv run pytest`：**收集 56 项，56 全部通过**。覆盖安全工程名、布尔非数值、相邻边重叠、资源上限、转换安全、dry-run/validate CLI、输出目录保护、验证失败清理顺序和部分复制失败清理等行为。

同时已实际执行 `--dry-run --preview-plan <path>`，成功写出转译计划并返回 `ok:true`。最终 `uv build` 再次成功，并已确认 wheel 包含 `layout.schema.json` 与 JS 模板。阶段二自动化与打包验证通过。

## 9. 实机验证结果

### 9.1 成功运行

- 日期：2026-12-11
- 客户端：JLCEDA Pro **4.1.128.eafc08c8**
- 最终成功命令：

  ```bash
  uv run python -m lc_filter.eda render examples/layout.json --output build/stage2-live7
  ```

- CLI 返回：`ok:true`
- 最终工程索引：

  ```text
  build/stage2-live7/lc-stage2-two-layer/lc-filter-20261211-152342-612589.eprj3
  ```

- 最终报告与日志：`build/stage2-live7/report.json`、`build/stage2-live7/logs/`
- 增强读回：除对象数量、层、网络、几何和通孔尺寸外，还核对板框线宽及文本字号、线宽和旋转。
- 实心 Fill 的 `lineWidth` 读回固定为 0.2 mil，而非传入的 10 mil；该轮廓线宽无图形效果，实机验收不核对也不宣称核对该属性。
- 此前 live5/live6 两次成功运行的 `render-plan.json` 完全一致（SHA-256 相同），读回数量也完全一致；live7 为加固后的最终成功记录。

### 9.2 验收清单

- [x] 正常渲染命令成功，输出目录与工程文件位置明确；
- [x] 板框、铜皮、通孔、丝印的对象数量与 JSON 一致；
- [x] L 形凹铜皮经显式闭合的 `L` 复杂 Fill 创建、保存并读回成功；
- [x] 两个通孔均为独立 `PCB_PrimitiveVia`，`pads=0`；
- [x] 通孔坐标、孔径、外径和网络正确，尺寸读回在 `0.101 mil` 量化容差内；
- [x] 顶层铜层 `1`、底层铜层 `2`、顶/底丝印层 `3/4`、板框层 `11`；
- [x] 网络 `RF_IN`、`RF_OUT`、`GND` 正确；
- [x] 保存并重新打开后关键对象仍存在；
- [x] 增强读回核对板框线宽及文本字号、线宽、旋转；
- [x] 重新打开后等待 PCB 文档 ready，再读取计划并完成读回；
- [x] `--dry-run --preview-plan` 与正常渲染使用同一转译逻辑；
- [x] 非法 JSON 在调用客户端前失败，CLI/业务失败不会误报成功；
- [x] 运行报告、逐步 CLI 日志和实机差异已记录；
- [x] live5/live6 重复运行一致：转译计划完全相同，读回数量与几何一致；
- [x] 56 项自动化测试通过，最终 `uv build` 成功且 wheel 包含 Schema 与 JS 模板；
- [x] 正常 render 仅接受新目录或空目录，非空输出目录被拒绝；
- [x] 非 UTF-8 输入返回 JSON 错误，文件/数量/顶点/最小尺寸与转换安全限制生效；
- [x] 失败运行只清理本次创建的精确工作区工程，不删除用户已有工程；
- [x] 验证失败先关闭本次 session 再删除工程；部分复制失败也删除本次复制的部分工程，并保留诊断 logs/report。

重新打开后的读回数量：

| 对象 | 数量 |
| --- | --- |
| 板框 `outline` | 1 |
| 实心铜皮 `fills` | 3 |
| 独立通孔 `vias` | 2 |
| 焊盘 `pads` | 0 |
| 丝印 `texts` | 2 |

### 9.3 实机发现与处理

1. **复杂 Fill 的隐式闭合 `L`**：会触发 `primitiveId` 异常；显式追加首点闭合后成功。矩形仍使用 `R`。
2. **`R` 保存后规范化**：客户端保存后转换为不同起点/方向的 `L`；验收改为循环起点无关、方向无关的几何比较。
3. **Via 量化与截断**：尺寸按 0.1 mil 量化且部分截断；通孔读回容差设为 0.101 mil。
4. **重新打开后的读取时序**：必须等 PCB 文档 ready 后再读 `render-plan.json`，避免工程激活竞争。
5. **实心 Fill 线宽读回**：本机固定返回 0.2 mil 而非传入的 10 mil；该属性无图形效果，验收不核对实心 Fill 线宽。

这些现象均按本机 4.1.128 运行时差异记录，不宣称官方文档整体错误。完整差异和升级回归项见 [API 文档与实测差异](../api-doc-discrepancies.md)。

### 9.4 阶段三边界

阶段二已完成；**PNG、Gerber 和 DRC 已由阶段三完成实机验证**，headless 也在本机 4.1.128 上验证通过。完整语义和结果见 [阶段三实现说明](stage3-implementation.md)。射频性能仍需外部电磁仿真或实测验证。
