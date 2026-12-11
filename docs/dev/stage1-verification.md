← 返回 [AGENT.md](../AGENT.md)

# 阶段一实机验证记录

> 验证日期：2026-12-11。客户端：JLCEDA Pro **4.1.128.eafc08c8**。
> CLI：`D:\LC_EDA\lceda-pro\lceda-pro.exe`（未加入 PATH）。
> 本记录对应 `scripts/run_stage1.py` 的完整实机运行，不包含滤波器综合。

## 1. 结果

阶段一验收项全部通过：

| 验收项 | 结果 |
| --- | --- |
| CLI 顶层 `ok` | 所有正式步骤返回 `true` |
| 工程重新打开 | 关闭源会话、复制工程、用 CLI 重新打开成功 |
| 图元 | 板框 1、实心铜皮 1、焊盘 2、丝印 1 |
| 网络 | `IN → RF_IN`，`OUT → RF_OUT`；铜皮为 `RF_IN` |
| 几何 | 30 × 20 mm 板框；13 × 2 mm 铜皮；两个直径 2 mm 焊盘 |
| 层号 | 顶层铜 1、顶层丝印 3、板框 11 |
| 坐标 | 数据坐标 X 向右、Y 向上；画布显示 Y 向下 |
| 导出 | PNG 约 77 KB；Gerber ZIP 约 9.5 KB，ZIP 内 11 个非空条目 |
| 会话清理 | 本次创建的会话均以 `session close --destroy true` 关闭 |

最终产物：

```text
build/stage1/
├── lc-stage1-minimal/
│   └── lc-stage1-minimal-<timestamp>.eprj3
├── layout.json
├── preview.png
├── gerber.zip
├── report.json
└── logs/
```

`build/` 已被 `.gitignore` 忽略；可重复生成的源码与样例位于 `scripts/` 和 `examples/`。

## 2. 复现

先启动专业版客户端，再运行：

```bash
uv run python scripts/run_stage1.py
```

可选参数：

```bash
uv run python scripts/run_stage1.py --output D:/Python_project/LC_filter/build/stage1
uv run python scripts/run_stage1.py --no-export
uv run python scripts/run_stage1.py --cli D:/LC_EDA/lceda-pro/lceda-pro.exe
```

脚本拒绝覆盖已存在的 `lc-stage1-minimal` 输出目录。它在客户端默认工作目录创建临时工程，保存并关闭会话后复制到输出目录，再重新打开验收；验收完成后删除本次创建的临时工作目录，不操作用户已有工程或会话。

## 3. 本机 API 签名

以下签名来自本机 `lceda-pro doc api`，而不是仅来自在线文档。

```ts
PCB_PrimitiveFill.create(
  layer: TPCB_LayersOfFill,
  complexPolygon: IPCB_Polygon,
  net?: string,
  fillMode?: EPCB_PrimitiveFillMode, // SOLID = 0
  lineWidth?: number,
  primitiveLock?: boolean
): Promise<IPCB_PrimitiveFill | undefined>

PCB_PrimitivePad.create(
  layer: TPCB_LayersOfPad,
  padNumber: string,
  x: number,
  y: number,
  rotation?: number,
  pad?: TPCB_PrimitivePadShape,
  net?: string,
  hole?: TPCB_PrimitivePadHole | null,
  holeOffsetX?: number,
  holeOffsetY?: number,
  holeRotation?: number,
  metallization?: boolean,
  padType?: EPCB_PrimitivePadType,
  specialPad?: TPCB_PrimitiveSpecialPadShape,
  solderMaskAndPasteMaskExpansion?: IPCB_PrimitiveSolderMaskAndPasteMaskExpansion | null,
  heatWelding?: IPCB_PrimitivePadHeatWelding | null,
  primitiveLock?: boolean
): Promise<IPCB_PrimitivePad | undefined>

PCB_PrimitivePolyline.create(
  net: string,
  layer: TPCB_LayersOfLine,
  polygon: IPCB_Polygon,
  lineWidth?: number,
  primitiveLock?: boolean
): Promise<IPCB_PrimitivePolyline | undefined>
```

辅助接口：

```ts
PCB_MathPolygon.createPolygon(source: TPCB_PolygonSourceArray): IPCB_Polygon
PCB_MathPolygon.createComplexPolygon(
  source: TPCB_PolygonSourceArray | TPCB_PolygonSourceArray[] | IPCB_Polygon | IPCB_Polygon[]
): IPCB_ComplexPolygon | undefined
PCB_PrimitiveString.create(
  layer, x, y, text, fontFamily, fontSize, lineWidth,
  alignMode, rotation, reverse, expansion, mirror, primitiveLock
): Promise<IPCB_PrimitiveString | undefined>
```

## 4. 与在线文档不一致或容易误用的地方

完整说明见 **[立创 EDA 文档与本机实测差异](../api-doc-discrepancies.md)**。该文档逐项记录文档描述、本机现象、复现条件、替代方案和原因确认状态。

本阶段涉及的关键差异：

| 编号 | 差异 | 本项目处理 |
| --- | --- | --- |
| D1 | `createProject()` 实际自动创建默认 Board/Schematic/PCB | 不重复创建 Board |
| D2 | 工程树实际为 `data[].pcb`，不是 `boards[].pcbs[]` | 按运行时结构读取 |
| D3 | 新工程激活存在异步时序 | 关闭空会话，用绝对路径重新 `open` |
| D5 | Fill 需要 `createComplexPolygon(...)` | 使用复杂多边形 |
| D6 | Fill 的 `L` 路径异常，矩形 `R` 路径可用 | 阶段一矩形使用 `R`；任意多边形留待阶段二验证 |
| D7 | `RECTANGLE` 焊盘创建异常，`ELLIPSE` 正常 | 阶段一使用椭圆焊盘 |
| D8 | 焊盘量化到 0.1 mil | 验收使用对应容差 |
| D10 | 数据 Y 向上，画布 Y 向下 | JSON 不做 Y 翻转 |
| D11 | `format validate` 与编辑器默认生成记录存在 Schema 差异 | 不手工修改生成记录，后续建立独立校验基线 |

这些现象**不等于已经证明官方文档整体有错**；可能涉及文档滞后、运行时缺陷或调用前置条件，原因尚未确认。

## 5. 范围说明

- 这是固定样例的实机冒烟测试，不是阶段二的通用 JSON Schema / 转译层。
- 尚未完成自动 DRC、Gerber 内容级校验、headless 无人值守验证；这些属于后续阶段。
- Gerber 非空和 PCB 几何正确不代表射频性能达标。
