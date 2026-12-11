← 返回 [AGENT.md](../AGENT.md)

# 阶段三实现说明：保存验收、DRC 与导出

> 实现与验证日期：2026-12-11
> 客户端：JLCEDA Pro **4.1.128.eafc08c8**
> 前置实现：[阶段二 JSON 转译层](stage2-implementation.md)
> 输入契约：[`layout.json` version 1](../layout-json.md)

## 1. 结果

阶段三已实现并完成实机验证。现有 `render` 命令在阶段二的“创建、保存、复制、重新打开、读回”之后，继续执行：

```text
重新打开并读回
  → 非交互 PCB DRC，写 drc.json
  → 导出当前视图 preview.png
  → 导出 gerber.zip
  → 检查 PNG 签名/尺寸、ZIP 完整性与非空条目、实际使用层和钻孔文件
  → 写 report.json（含步骤、失败阶段、产物大小与 SHA-256）
```

**71 项自动化测试全部通过，`uv build` 成功。** 普通模式与 `--headless` 模式均已实机跑通。样例版图的几何读回和导出验收成功，但默认设计规则报告 **6 项 DRC 违规**；因此成功报告明确区分“生成/导出验收成功”和“DRC 通过”。

DRC 通过不代表射频指标达标；电气性能仍需外部电磁仿真或实测验证。

## 2. 模块与文件

| 文件 | 职责 |
| --- | --- |
| `src/lc_filter/eda/acceptance.py` | DRC 结果完整性检查、PNG/Gerber 内容检查、导出编排与产物元数据 |
| `src/lc_filter/eda/templates/run_drc.js` | 在已打开 PCB 上保存并执行 `PCB_Drc.checkDetailed({includeGroups:true})` |
| `src/lc_filter/eda/templates/export_layout.js` | 缩放至板框、导出当前视图 PNG、调用 Gerber API 并保存到新路径 |
| `src/lc_filter/eda/renderer.py` | 将 DRC/导出接入总流程，记录成功步骤和 `failure.stage`，维持失败清理顺序 |
| `src/lc_filter/eda/cli.py` | `open` 显式传递 `--headless true/false`；默认可见，headless 为 opt-in |
| `src/lc_filter/eda/__main__.py` | 新增 `--headless`、`--require-drc`，命令行失败输出包含阶段和报告路径 |

阶段二原有创建、绘图、重开读回和精确清理逻辑保持不变。

## 3. 成功与失败语义

### 3.1 默认模式

以下条件全部满足时 `report.ok=true`：

1. 工程复制后能重新打开；
2. 对象数量、层、网络、几何、通孔尺寸、板框线宽和文本属性与转译计划一致；
3. DRC 返回完整结果，状态只能是 `passed` 或 `failed`，`failedItems=0`，违规总数与明细数量一致；
4. PNG 文件存在且签名、IHDR 尺寸和 IEND 标记有效；
5. Gerber ZIP 可完整读取，无空条目、无路径穿越条目，包含布局实际使用的铜层/丝印层、板框；有通孔时必须包含钻孔文件；
6. 客户端返回的产物字节数与 Python 在磁盘上测得的大小一致。

DRC 状态为 `failed` 时，默认仍保留工程和产物，并在成功摘要中明确写出违规数量。这样适合生成待修正版图，不会把“有 DRC 发现”误报成“DRC 通过”。

### 3.2 强制 DRC 门禁

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage3-required --require-drc
```

`--require-drc` 在完成 DRC 和导出后检查门禁。若 DRC 未通过：

- 命令退出码为 `1`；
- 失败阶段为 `acceptance`；
- `report.ok=false`，`report.failure` 包含阶段和原因；
- 保留 `drc.json`、PNG、Gerber、CLI 日志和报告用于诊断；
- 先关闭本次 session，再删除未通过门禁的工程副本。

DRC 自身不完整、规则执行失败或结果计数矛盾时，阶段为 `drc`，不能视为通过。PNG/Gerber 生成或内容检查失败时，阶段为 `export`。

### 3.3 输出目录与同名文件

正常 `render` 仍只接受新目录或空目录。`preview.png`、`gerber.zip`、`drc.json` 和 `report.json` 使用固定名，导出前再次检查目标不存在。客户端 `saveFileToFileSystem` 本身不覆盖已有文件，Python 不会先删除用户文件来强行覆盖。重复运行必须指定新输出目录。

## 4. 输出与可追溯性

成功运行的输出结构：

```text
build/stage3-<run>/
├── lc-stage2-two-layer/          # 重开验收通过的 .eprj3 工程目录
├── layout.json                   # 输入快照
├── render-plan.json              # 阶段二 mil 转译计划
├── preview.png                   # 当前 PCB 视图
├── gerber.zip                    # Gerber、钻孔及默认制造附件
├── drc.json                      # 完整 DRC 明细、分组、规则配置、时间戳
├── report.json                   # 总报告、产物路径/大小/SHA-256、失败阶段
└── logs/                         # 每步 CLI 原始返回 JSON/文本
```

`drc.json` 保留 `state`、`totalCount`、`failedItems`、`violations`、`groups`、`checkedAt`、`ruleConfigurationName`、工程/PCB UUID，并增加便于消费的 `passed` 布尔值。`report.json` 同时保留该结果，避免只留下一个无法解释的布尔值。

Gerber 检查记录 ZIP 内每个条目的名称和字节数。当前样例导出 12 个非空条目，包括顶/底铜层、顶/底丝印、阻焊、板框、钻孔 drawing、两个 DRL 文件及默认制造附件。

## 5. Headless 验证

CLI 实际调用为：

```text
open --path <project.eprj3> --headless true
```

本机 4.1.128 的结论：

- `--headless` 能完成重新打开、读回、DRC、PNG 和 Gerber 导出；
- `logs/09-reopen.json` 明确返回 `"headless": true`；
- headless PNG 非空、尺寸有效，已人工查看；
- headless 模式仍要求桌面客户端/bridge 正在运行，`doctor.connected` 必须为 `true`；它不是无客户端进程的独立服务；
- 隐藏渲染画布尺寸与可见窗口不同，因此两次 PNG 的像素尺寸不同，这不代表几何验收失败。

默认仍使用可见窗口。只有用户显式传入 `--headless` 才启用隐藏窗口，便于观察和排查客户端运行时差异。

## 6. 实机记录

### 6.1 普通模式成功

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage3-live1
```

- CLI：`ok:true`
- 读回：板框 1、铜皮 3、独立通孔 2、焊盘 0、丝印 2
- PNG：1241 × 880，77,832 字节，已人工查看
- Gerber ZIP：16,459 字节，12 个非空条目
- DRC：`failed`，6 项违规，`failedItems=0`
- 规则配置：`JLCPCB Capability(Two Layers Board)`

### 6.2 Headless 成功

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage3-live2 --headless
```

- CLI：`ok:true`
- 重开日志：`headless:true`
- 读回数量与普通模式一致
- PNG：924 × 762，57,860 字节，已人工查看
- Gerber ZIP：16,455 字节，12 个非空条目
- DRC：`failed`，6 项违规，`failedItems=0`

### 6.3 强制 DRC 门禁失败

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage3-required1 --require-drc
```

- CLI：`ok:false`，退出码 `1`
- `stage: acceptance`
- 原因：`DRC gate failed with 6 violation(s)`
- 工程副本已清理，PNG/Gerber/DRC/日志/报告均保留
- `report.failure.stage=acceptance`

## 7. 样例 DRC 发现

样例的 6 项违规为 5 项安全间距和 1 项未连接：

- `RF_IN` 与 `RF_OUT` 顶层铜皮在边界处间距不足；
- `RF_IN` 通孔与相邻 `RF_OUT` 铜皮/孔壁的间距不足；
- `RF_OUT` 网络存在未连接项。

这些是样例设计规则发现，不是阶段三导出或读回失败。后续滤波器综合阶段应使用 `--require-drc` 作为发布门禁，并修正设计后重新运行。不得把当前样例的 DRC 状态描述为“通过”。

## 8. 自动化验证与打包

```bash
uv run pytest
uv build
```

最终结果：**71 项测试全部通过**，`uv build` 成功。测试覆盖：

- PNG 缺失、假签名、零尺寸和缺少 IEND；
- Gerber 非 ZIP、损坏/空条目、路径穿越、缺少实际使用层、有通孔但无钻孔文件；
- 不把说明文本 `.txt` 误判为钻孔文件，不强制要求未使用层；
- DRC 不完整状态、计数矛盾、无明细失败均被拒绝；
- DRC 完整结果写入 `drc.json`；
- 默认允许 DRC 违规但明确报告，`--require-drc` 在 `acceptance` 阶段失败；
- 导出失败/不完整 DRC 的失败阶段和清理行为；
- headless 仅传给重开步骤；
- 同名导出拒绝覆盖；
- CLI 转发阶段三选项，并从当前报告读取失败阶段。

wheel 已确认包含 `layout.schema.json` 以及 `create_project.js`、`render_layout.js`、`verify_layout.js`、`run_drc.js`、`export_layout.js`。
