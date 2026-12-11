← 返回 [AGENT.md](../AGENT.md)

# 立创 EDA CLI 自动生成微带滤波器版图：调研结论

> 调研日期：2026-12-11。结论来自本文末尾的官方文档和官方示例仓库。
> **尚未在本机安装客户端上实测**：当前 PATH 中未找到 `lceda-pro` / `easyeda-pro`，常见安装目录也未发现客户端。落地前必须按第 8 节做一次实机验证，并以安装版本的 `--help`、`doc api`、`doc format` 输出为准。

## 1. 先回答核心问题

**立创 EDA CLI 没有一个类似 `lceda-pro draw --input layout.svg` 的通用“版图文件导入并绘制”命令。**

官方提供了两条可行路线：

| 路线 | Python 最终交付什么 | CLI 做什么 | 推荐程度 |
| --- | --- | --- | --- |
| **A. API 绘图** | 本项目自己的几何描述，例如 `layout.json` | 启动/连接编辑器，在 PCB 中创建板框、焊盘、铜皮、走线、丝印，保存并导出 | **首选** |
| **B. 直接生成工程文件** | 完整的 `.eprj3` 工程目录，PCB 内容在 `pcb/*.epcb2` | `format validate` 校验，再 `open` 打开工程 | 后续批量化/无 GUI 生成时考虑 |

这里的“文件格式”要分两层看：

- **传输格式**：Python 与绘图程序之间用什么文件。建议自定义 `layout.json`，因为它最能表达滤波器几何、网络和参数。
- **EDA 原生格式**：立创实际保存的设计数据。工程是 `.eprj3`，PCB 文档是 `.epcb2`。

因此，**不要试图让 Python 直接输出 Gerber、SVG、DXF 或图片，再让 CLI 还原成可编辑 PCB**。Gerber 是制造输出，不包含器件、焊盘编号、网络和设计规则等完整工程语义；CLI 文档也没有提供把它作为可编辑 PCB 输入的通用命令。

## 2. CLI 究竟是什么

- 它内置于 **嘉立创 EDA 专业版桌面客户端**，不是独立的 Python 包，也不是在线版功能。
- 国内命令：`lceda-pro`；国际版：`easyeda-pro`，参数基本一致。
- 官方要求客户端 **4.1.70 及以上**；在线文档可能落后于安装版本。
- 真正干活的命令是：

  ```bash
  lceda-pro doctor
  lceda-pro open --path "C:/projects/filter-demo/filter-demo.eprj3"
  lceda-pro invoke --session <session-id> --code-file draw.js
  ```

- `invoke` 在编辑器会话中执行 JavaScript，可以调用完整扩展 API，包括 PCB 图元、保存、DRC、截图和 Gerber 导出。
- 每个窗口是一个 session，`open` 返回 `sessionId`，后续命令都依赖它。
- 所有命令返回 JSON 信封：

  ```json
  {"ok": true, "value": {}, "logs": [], "durationMs": 12}
  ```

  必须检查顶层 `ok`。但 `invoke` 的 `ok:true` 只表示代码执行完成，还要检查业务返回值和产物。

## 3. 原生文件：不是一个文件，而是一个工程目录

`.eprj3` 是“文件夹化工程”。工程目录中有一个同名 `.eprj3` 索引/元数据文件，CLI 的 `open --path` 指向它；PCB、原理图等内容分目录存放。

```text
filter-demo/
├── filter-demo.eprj3          # 工程索引/元数据
├── sch/
│   └── Schematic1/
│       ├── Main.esch2         # 原理图及内嵌库文档
│       ├── Schematic1.ecfg    # 规则/配置
│       └── Schematic1.evar    # 装配变体（如生成）
├── pcb/
│   └── PCB1.epcb2             # PCB 设计数据
├── panel/                     # 拼版，可选
└── outputs/                   # 导出的 Gerber、图片、报告等
```

实际名称以编辑器生成结果为准。

### 3.1 `.epcb2` 长什么样

它不是图片，也不是单个 JSON 文档，而是**逐行的 JSON 记录流**：

```text
{"type":"DOCHEAD","ticket":1,...}||{"docType":"PCB",...}|
{"type":"META","ticket":2,...}||{...}|
{"type":"NET","id":"[\"NET\",\"IN\"]","ticket":3}||{...}|
{"type":"LINE","id":"...","ticket":4}||{"layerId":1,"netName":"IN",...}|
```

要点：

- 外壳与载荷用 `||` 分隔，每行以 `|` 结束，换行必须是 **LF**，不能是 CRLF。
- `type` 决定记录种类，例如 `DOCHEAD`、`META`、`NET`、`COMPONENT`、`ATTR`、`PAD_NET`、`POLY`、`LINE`。
- 一个 `.epcb2` 内还有 `SYMBOL`、`FOOTPRINT`、`DEVICE` 等库文档，然后才是 `PCB` 文档。
- `LAYER`、`LAYER_PHYS`、`RULE`、`PREFERENCE` 等板模板记录建议直接复用编辑器生成结果，不要从零手写。
- 原生记录是只追加日志语义，同一 `id` 可以有多条，由 `ticket` 等判优；不是简单的“最后一行覆盖前一行”。

### 3.2 微带滤波器会用到的原生图元

| 设计对象 | 原生记录/API | 关键语义 |
| --- | --- | --- |
| 板框 | `POLY` + `layerId:11` / `PCB_PrimitivePolyline` | 闭合多边形；不能用 `PCB_PrimitiveLine` 画板框 |
| 铜皮、接头、耦合段 | `FILL` / `PCB_PrimitiveFill`（候选，须实机核实） | 实心铜用填充图元；不要只用线段轮廓代替铜皮 |
| 直线走线 | `LINE` / `PCB_PrimitiveLine.create` | 两端点、线宽、层、网络，单位 mil |
| 焊盘 | `PAD` / `PCB_PrimitivePad.create` | 位置、尺寸、形状、层、焊盘编号、网络、是否有孔 |
| 网络 | `NET`，焊盘映射用 `PAD_NET` | 网络名不是电气仿真结果，但对 DRC、导出和后续编辑重要 |
| 丝印/文本 | `ATTR`、字符串类图元 | 端口名、滤波器标识、尺寸标注等 |

原生坐标单位是 **mil**，`1 mm = 39.3700787 mil`；顶层铜 `layerId = 1`，板框层 `layerId = 11`。角速度、旋转正负号和原理图/PCB 的差异应以对应 API 文档为准。

## 4. 推荐方案：Python 输出 `layout.json`，CLI 调 API 绘制

### 4.1 为什么推荐

1. 滤波器本质上是参数化铜几何 + 端口/网络，不需要从图片“识别”回图形。
2. API 会处理 PCB 文档上下文、图元 ID、网络和保存，比 Python 手写 `.epcb2` 稳健。
3. 外部 Python 可独立测试，EDA 适配层只做翻译，不承担滤波器综合算法。
4. 保留完整工程和网络，后续可 DRC、调整、导出 Gerber。
5. 官方 CLI 指南明确把“通过扩展 API 操作”作为首选工作流。

### 4.2 建议的自有输入格式

下面只是接口草案，不是立创官方格式：

```json
{
  "schema_version": 1,
  "units": "mm",
  "name": "lc-lowpass-2ghz",
  "board": {
    "outline_mm": [[0, 0], [30, 0], [30, 12], [0, 12]],
    "thickness_mm": 1.0,
    "copper_thickness_um": 35,
    "dielectric_epsilon_r": 3.66
  },
  "layers": [
    {"id": 1, "name": "TOP", "role": "signal"}
  ],
  "ports": [
    {"name": "IN", "net": "RF_IN", "x_mm": 2.0, "y_mm": 6.0,
     "pad_width_mm": 2.0, "pad_length_mm": 3.0},
    {"name": "OUT", "net": "RF_OUT", "x_mm": 28.0, "y_mm": 6.0,
     "pad_width_mm": 2.0, "pad_length_mm": 3.0}
  ],
  "copper": [
    {"net": "RF_IN", "layer": 1,
     "polygon_mm": [[2.0, 5.0], [12.0, 5.0], [12.0, 7.0], [2.0, 7.0]]},
    {"net": "COUPLED_1", "layer": 1,
     "polygon_mm": [[13.0, 5.0], [26.0, 5.0], [26.0, 7.0], [13.0, 7.0]]}
  ],
  "texts": [
    {"text": "LC FILTER 2GHz", "layer": 3, "x_mm": 3.0, "y_mm": 10.0}
  ],
  "metadata": {
    "center_frequency_ghz": 2.0,
    "fractional_bandwidth": 0.1,
    "ripple_db": 0.5,
    "generator_version": "0.1.0"
  }
}
```

这一层还可以加入：过孔、阻焊开窗、耦合间隙、边缘缝、谐振器尺寸、参数化衍生尺寸、仿真结果引用、制造约束、校验状态等。**不要把这些项目语义硬编码进 CLI 调用脚本。**

### 4.3 调用链

```text
用户指标
  ↓
Python 综合/优化：拓扑、尺寸、耦合、端口、误差检查
  ↓
layout.json + 设计报告 + 预览图
  ↓
Python 适配层：校验 JSON、mm→mil、检查层/网络/几何
  ↓
生成 draw.js 和 open_pcb.js
  ↓
lceda-pro open --path <工程>
lceda-pro invoke --session <id> --code-file open_pcb.js
lceda-pro invoke --session <id> --code-file draw.js
  ↓
保存 → 读回几何/数量 → DRC → Gerber/PNG
  ↓
在客户端查看 / 外部界面显示截图和报告
```

### 4.4 CLI 命令示例

```bash
lceda-pro --help
lceda-pro doctor
lceda-pro open --path "C:/projects/filter-demo/filter-demo.eprj3"
lceda-pro session list
lceda-pro invoke --session "返回的sessionId" --code-file scripts/open_pcb.js
lceda-pro invoke --session "返回的sessionId" --code-file scripts/draw.js
lceda-pro doc api --class-name PCB_PrimitivePad --method-name create
lceda-pro doc api --class-name PCB_PrimitiveRegion
lceda-pro format validate --file "C:/projects/filter-demo/pcb/PCB1.epcb2"
```

Windows 下建议 Python 使用 `subprocess.run([...], capture_output=True, text=True)` 传参数数组，避免手工拼 PowerShell 命令和 JSON 引号。

## 5. 绘图 API：已核实的关键接口

以下是公开 API 文档中的签名摘要，**实际调用前重新查询安装版本**。

### 5.1 直线

```ts
PCB_PrimitiveLine.create(
  net: string,
  layer: TPCB_LayersOfLine,
  startX: number, startY: number,
  endX: number, endY: number,
  lineWidth?: number,
  primitiveLock?: boolean
): Promise<IPCB_PrimitiveLine | undefined>
```

- 板框必须改用 `PCB_PrimitivePolyline`。
- 创建时可能与已有图元相交并被原生分割，不能只比较返回的线段数量。

### 5.2 焊盘

```ts
PCB_PrimitivePad.create(
  layer, padNumber, x, y,
  rotation?, pad?, net?, hole?, ...,
  primitiveLock?
): Promise<IPCB_PrimitivePad | undefined>
```

焊盘外形示例：

```js
['ELLIPSE', width, height]                 // 圆形/椭圆
['RECTANGLE', width, height, round]        // 矩形，round 为圆角参数
['OBLONG', width, height]                  // 长圆形
['POLYLINE_COMPLEX_POLYGON', polygonData]  // 多边形焊盘
```

官方示例：

```js
// 顶层 60×60 mil 无孔焊盘
await eda.pcb_PrimitivePad.create(
  1, '1', x, y, 0, ['ELLIPSE', 60, 60], '', null, 0, 0, 0, false, 0
);
```

微带滤波器若采用边缘馈电、背地、过孔围栏或测试焊盘，都可以用这些图元表达；但过孔围栏属于设计几何，不会自动改善电磁性能。

### 5.3 折线/板框

```ts
PCB_PrimitivePolyline.create(
  net, layer, polygon: IPCB_Polygon, lineWidth?, primitiveLock?
): Promise<IPCB_PrimitivePolyline | undefined>
```

官方板框示例：

```js
const polygon = eda.pcb_MathPolygon.createPolygon([
  0, 0, 'L', 1000, 0, 1000, 500, 0, 500, 0, 0
]);
await eda.pcb_PrimitivePolyline.create('', 11, polygon, 10, false);
```

**实心铜皮不能只画折线轮廓**：公开 API 中有 `PCB_PrimitiveFill`，原生文件里对应 `FILL`，可作为实心铜的首选候选；`PCB_PrimitiveRegion` 主要用于区域/约束，不应仅凭名字当作铜皮。`Fill` 的稳定性、准确参数和与 `POLY` 的区别，是实机验证的首要事项之一。

## 6. 如何查看和验收

### 6.1 在客户端查看

- 自动打开工程：`lceda-pro open --path "C:/projects/filter-demo/filter-demo.eprj3"`。
- 人工打开：客户端“文件 → 打开”，选择工程目录里的 `.eprj3` 文件。
- 脚本绘图后，显式打开 PCB 标签并等待：

  ```js
  const pcbUuid = (await eda.dmt_Project.getCurrentProjectInfo()).data[0].pcb.uuid;
  const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
  await eda.dmt_EditorControl.waitForDocumentReady(tabId);
  await eda.pcb_Document.zoomToAllPrimitives();
  await eda.pcb_Document.save();
  ```

### 6.2 自动导出预览图

当前视口截图可走 `DMT_EditorControl.getCurrentRenderedAreaImage(tabId)`，再通过 `SYS_FileSystem.saveFileToFileSystem` 保存到工程 outputs 目录。

注意：

- 先打开 PCB、缩放到全部图元、等待文档就绪，再截图。
- `saveFileToFileSystem` 无 `force` 参数；同名文件可能返回 `false`，应检查返回值或使用新的输出目录。
- CLI 的 `open --headless true` 可隐藏窗口，但截图/渲染仍须实测确认；不要把它等同于纯无界面服务。

### 6.3 必须做的验收

1. 工程能重新打开，PCB 文档存在。
2. 端口焊盘数、铜皮数、网络名和关键尺寸与 `layout.json` 一致。
3. 板框闭合，铜皮没有零面积/自交，层号正确。
4. 端口网络与设计意图一致，不能出现全部空网络。
5. 运行 PCB DRC；若有原理图，同时核对原理图与 PCB 网表一致性。
6. 导出 Gerber，并确认输出文件存在且非空。
7. 人工检查截图：耦合间隙、馈线、谐振器、板框和丝印位置。

**DRC 通过不代表射频指标达标。** 铜皮几何正确、网络正确和制造规则正确是必要条件，中心频率、插损、回波、耦合量等仍需外部电磁仿真或实测验证。

## 7. 方案 B：直接生成 `.epcb2` / `.eprj3`

适合希望完全由 Python 产生工程、便于 Git diff、或后续做批量生成的场景。但成本明显更高：

1. 用 API 创建工程骨架，避免手写 `.eprj3` 索引。
2. 从编辑器已保存文件提取板模板和库文档。
3. Python 只生成业务记录：`NET`、`COMPONENT`、`ATTR`、`PAD_NET`、板框 `POLY`、走线 `LINE`、铜皮记录。
4. 保持正确 ID、ticket、引用关系、LF 行尾。
5. 写盘前运行：

   ```bash
   lceda-pro format validate --file "C:/projects/filter-demo/build/PCB1.epcb2"
   ```

6. 编辑器开着时不要并发改 `.eprj3` 文件。工程是双向同步的，外部写盘与编辑器保存可能竞争。更稳妥的是先关闭/不打开目标工程，完成文件后再打开，或使用 API 路线。
7. 重新打开后核对对象数量、网络、DRC 和截图，不能以“文件写成功”作为完成标准。

**建议先做方案 A，等几何模型和 JSON schema 稳定后，再增加一个 `.epcb2` 导出器。** 两者可共用同一个中间模型，而不是维护两套滤波器算法。

## 8. 实机验证清单（下一步）

当前机器尚未发现客户端，以下步骤需要在安装 4.1.70+ 专业版后执行：

- [ ] `lceda-pro --help`：记录版本和实际命令。
- [ ] `lceda-pro doctor`：确认 `connected`。
- [ ] `lceda-pro open --path <测试工程.eprj3>`：确认能创建/打开 session。
- [ ] 查询 `PCB_PrimitiveRegion`、`PCB_PrimitivePolygon`、`PCB_PrimitivePad` 的准确方法签名。
- [ ] 在测试工程中创建一个矩形实心铜皮、一个焊盘、一根走线和一个闭合板框。
- [ ] 保存、关闭、重新打开，确认几何和网络没有丢失。
- [ ] 读回对象数量和关键坐标，确认单位、旋转、Y 轴方向。
- [ ] 导出 Gerber 和 PNG，检查文件和视觉结果。
- [ ] 运行 DRC，确认网络连接与规则行为。
- [ ] 验证 `--headless true` 是否满足无人值守运行需求。
- [ ] 将测试中发现与在线文档不一致的字段/方法记录到本文。

建议第一个验收样品是 **2 阶或 3 阶阶跃阻抗低通**：结构简单、端口和铜皮类型少，但足以验证“指标 → 几何 → PCB → 制造文件”整条链路。

## 9. 对本项目架构的建议

```text
src/lc_filter/
├── synthesis/        # 滤波器综合、优化、几何生成（纯 Python）
├── model/            # layout.json 数据模型与校验
├── preview/          # 外部 SVG/PNG 预览
├── eda/
│   ├── cli.py        # 子进程调用、JSON 信封、错误处理、session 生命周期
│   ├── project.js    # 创建/打开工程与 PCB 的脚本
│   ├── render.js     # 读取几何参数并调用 PCB 扩展 API
│   └── templates/    # JS 模板
└── ui/               # 指标输入、生成、预览、打开 EDA
```

边界原则：

- 滤波器算法不直接依赖 EDA 字段。
- CLI 适配层不做电磁计算，只做模型转换、调用和验收。
- 输入统一用 mm，进入 EDA API 时显式转 mil。
- 每次生成使用独立工程目录，避免覆盖用户正在编辑的设计。
- 工程路径用短的纯英文路径，避免中文和空格。
- 保存每一步返回的 JSON 和导出路径，便于排错。

## 10. 主要参考资料

### 官方指南

- [CLI for AI（中文裸 Markdown，最值得先读）](https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md)
- [命令行客户端](https://prodocs.easyeda.com/cn/api/guide/cli.html)
- [格式文档索引](https://prodocs.easyeda.com/cn/format/index/)
- [PCB 文档层](https://prodocs.easyeda.com/cn/format/documents/pcb/)
- [TPcbLine：PCB 直线字段](https://prodocs.easyeda.com/cn/format/primitives/pcb/line/)
- [PCB_PrimitiveLine.create](https://prodocs.easyeda.com/cn/api/reference/pro-api.pcb_primitiveline.create.html)
- [PCB_PrimitivePad.create](https://prodocs.easyeda.com/cn/api/reference/pro-api.pcb_primitivepad.create.html)
- [TPCB_PrimitivePadShape：焊盘外形](https://prodocs.easyeda.com/cn/api/reference/pro-api.tpcb_primitivepadshape.html)
- [PCB_PrimitivePolyline.create](https://prodocs.easyeda.com/cn/api/reference/pro-api.pcb_primitivepolyline.create.html)
- [客户端下载](https://lceda.cn/page/download)

### 官方仓库

- [easyeda-format-skill](https://github.com/easyeda/easyeda-format-skill)：格式与 JSON Schema 源头。
- [easyeda-pro-eprj3-format](https://github.com/easyeda/easyeda-pro-eprj3-format)：`.eprj3` 目录结构和示例。
- [using-easyeda-cli-to-design-pcb-with-ai](https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai)：完整 CLI 工作流、参考工程和排错表。
- [easyeda-viewer](https://github.com/easyeda/easyeda-viewer)：工程预览参考。
