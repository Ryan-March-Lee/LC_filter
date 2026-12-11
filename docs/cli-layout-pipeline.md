← 返回 [AGENT.md](../AGENT.md)

# 立创EDA CLI 版图落地调研（微带滤波器）

调研时间：2026-12；依据：官方 CLI 文档、格式文档、扩展 API 参考与格式仓库。
**本机客户端 4.1.128（`D:\LC_EDA\lceda-pro`）已实测跑通“建工程 → 画铜皮 → 保存 → 截图 → 导出 Gerber”闭环**，
实测结论见 §7；字段与签名仍以安装后的 `lceda-pro --help`、`doc api`、`doc format` 输出为准。

## 0. 一句话结论

立创EDA **没有**“把 DXF / Gerber / SVG 之类版图文件交给 CLI 自动画出来”的接口。
CLI 自动化只有两条路：

1. **`invoke` 里跑 JS，直接调 PCB 图元 API 画铜皮**（适合本项目的滤波器几何）；
2. **Python 直接生成 `.epcb2` 文本文件**，放进 `.eprj3` 工程目录，编辑器双向同步后显示。

“版图文件”在立创里就是 **`.epcb2`**（单个 PCB 文档，纯文本记录流），工程是
**`.eprj3`** 文件夹。DXF 只能 GUI 手动导入，而且导入结果是**线条**，不是铜皮，
不能直接当微带图形用。

## 1. CLI 到底能“输入”什么

| 输入形态 | CLI 支持 | 说明 |
| --- | --- | --- |
| `.eprj3` 文件夹工程 | ✅ `open --path` | 推荐形态；编辑器与磁盘**双向同步** |
| `.epro2` 单文件工程 | ✅ `open --path` | ZIP 容器形态 |
| `.epcb2` PCB 文档 | ✅ 间接 | 写在工程的 `pcb/` 下即可；也可 `SYS_FileManager.setDocumentSource`（BETA） |
| 其他 EDA 工程 | ⚠️ BETA | `SYS_FileManager.importProjectByProjectFile`，`fileType` 仅支持 `JLCEDA` / `EasyEDA` / `Allegro` / `OrCAD` / `EAGLE` / `KiCad` / `PADS` / `LTspice` |
| DXF | ❌ | 仅 GUI：文件 → 导入 → 导入 DXF；导入为线条，可转板框/挖槽/禁止区，**无 CLI/API** |
| DWG | ❌ | 需 GUI 装扩展 `eext-dwg-importer` |
| Gerber / SVG / 位图 | ❌ | 无导入接口（位图只有 `PCB_ImageTool` 贴图/描摹，不是制造铜皮） |

对微带滤波器来说，DXF 这条路既不能自动化，也不是铜，直接排除。

## 2. `.epcb2` / `.eprj3` 是什么

```
MyFilter/
├─ MyFilter.eprj3            # 工程索引
├─ sch/<原理图名>/<页名>.esch2
├─ pcb/<PCB名>.epcb2          # 一个 PCB 文档 = 一个文件
└─ panel/<拼板名>.epan2
```

`.epcb2` 是**纯文本、一行一条图元记录**：

```
{"type":"<类型>","ticket":<递增序号>,"id":"<16位小写hex>"}||{<body>}|
```

- 行尾必须是 `|` + **LF**（不能 CRLF）；
- 只追加日志式：同一 `id` 可多行，按 `ticket`/`client` 判优；
- `ticket` 文档内唯一且递增；`id` 文档内唯一；
- PCB 坐标单位 **mil**；层号：`1`=顶层铜、`2`=底层铜、`11`=板框、`12`=多层；
- **实测坐标：数据原点在板子左下，X 向右、Y 向上**（Y 不是反的；官方示例里的负 Y 只是原点偏移）；
- 文档由 `DOCHEAD` 分段：`SYMBOL` → `FOOTPRINT` → `DEVICE` → `PCB`；`PCB` 段里
  `LAYER` / `LAYER_PHYS` / `RULE` / `PREFERENCE` / `PRIMITIVE` 等**模板记录**建议从真实导出工程原样复制；
  业务记录（`NET` / `COMPONENT` / `ATTR` / `PAD_NET` / `LINE` / `POLY` / `FILL` / `POUR` / `REGION`）可脚本生成；
- 写盘后用 `lceda-pro format validate --file <x.epcb2>` 校验（结构、必填字段、引用完整性）。

## 3. 微带滤波器用哪些图元

| 需求 | 运行时 API | 落盘记录 |
| --- | --- | --- |
| 板框 | `pcb_PrimitivePolyline.create(net, 11, polygon, width, lock)` | `POLY`，`polyType:"BOARD_OUTLINE"` |
| 铜皮：耦合线、谐振器、任意多边形 | `pcb_PrimitiveFill.create(1, complexPolygon, net, 0, 10, false)` | `FILL`，`fillStyle:"SOLID"` |
| 等宽走线 / 馈线 / 简单直线段 | `pcb_PrimitiveLine.create(net, 1, x1,y1,x2,y2, width, lock)` | `LINE` |
| 地平面覆铜 | `pcb_PrimitivePour.create(...)` 或底层大 `FILL` | `POUR` / `FILL` |
| 禁布 / 约束区 | `pcb_PrimitiveRegion.create(...)` | `REGION` |

几何构造：
`pcb_MathPolygon.createPolygon(sourceArray)` 或 `createComplexPolygon([sourceArray, ...])`
得到 `IPCB_ComplexPolygon`，再喂给 `Fill` / `Pour` / `Region`。

`sourceArray` 语法（单位 mil）：

- 折线/多边形：`[x0, y0, 'L', x1, y1, x2, y2, ...]`（自动闭合）
- 圆弧段：`[x0, y0, 'ARC', angle, x1, y1, ...]`（`ARC` 逆时针为正，`CARC` 为中心弧）
- 矩形：`['R', x, y, w, h, rot, cornerRadius]`
- 圆：`['CIRCLE', cx, cy, r]`

> `Fill` / `Pour` / `Region` 均标注 **BETA**；版本升级可能变。稳妥兜底是用
> `Line`（直段）+ `Polyline` 拼出与多边形等价的轮廓，或改走第 4 节路径 B。

`.epcb2` 业务记录示例（`ticket`/`id` 需自己生成，`path` 单位 mil）：

```text
{"type":"POLY","ticket":10,"id":"a1b2c3d4e5f60718"}||{"partitionId":"","groupId":0,"layerId":11,"locked":false,"zIndex":-1,"netName":"","width":10,"path":[0,0,"L",2000,0,2000,1200,0,1200,0,0],"polyType":"BOARD_OUTLINE"}|
{"type":"FILL","ticket":11,"id":"a1b2c3d4e5f60719"}||{"partitionId":"","groupId":0,"layerId":1,"locked":false,"zIndex":-1,"netName":"P1","width":10,"fillStyle":"SOLID","path":[[0,100,"L",300,100,300,140,0,140,0,100]]}|
{"type":"LINE","ticket":12,"id":"a1b2c3d4e5f6071a"}||{"partitionId":"","groupId":0,"layerId":1,"locked":false,"zIndex":-1,"netName":"P1","width":10,"startX":300,"startY":120,"endX":500,"endY":120}|
```

注意 `FILL.path` 是**复杂多边形**（外层数组，每项一个单多边形，子路径之间是并列/布尔而非“外框+孔”）；
`POLY.path` 是**单多边形**（一层数组）。两者不要写混。

> 实测：API 在 layer 11 上建的板框 `POLY`，落盘 `polyType` 是 **`NORMAL`** 而不是 `BOARD_OUTLINE`，
> 但编辑器仍按板框处理（`zoomToBoardOutline` 可用，Gerber 里生成了 `Gerber_BoardOutlineLayer.GKO`）。
> 不要为了凑 `BOARD_OUTLINE` 去手改记录。

## 4. 三条落地路径

### 路径 A：Python 出几何 JSON → `invoke` JS 落图（推荐做 v1）

```
指标 → Python 综合/算版图 → layout.json (mm, 多边形+网络名+板框)
      → 毫米转 mil、坐标校准
      → lceda-pro invoke --code-file render_layout.js --args '{...}'
      → Fill/Polyline 落图 → save → 截图/DRC/Gerber
```

- 不依赖 `.epcb2` 内部模板记录，几何精确可控；
- 适合滤波器：铜皮就是多边形，`Fill` 一次一片；
- 大数据走文件而不是 `--args`（Windows 命令行约 32 KB 上限）：
  Python 把 `layout.json` 写进工程目录（CLI 只允许写 `APP_PROJECT_DIR` 内），
  JS 用 `eda.sys_FileSystem.readFileFromFileSystem(uri)` 读回（`File.text()`）。

JS 骨架（按安装版 `doc api` 校准参数）：

```js
// render_layout.js —— 由 Python 生成 layout.json 后调用
const p = await eda.dmt_Project.getCurrentProjectInfo();
// createProject 会自动带一个默认 Board（含 Schematic + PCB），直接用 data[0]
const pcbUuid = p.data[0].pcb.uuid;
const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId);

const f = await eda.sys_FileSystem.readFileFromFileSystem(__CLI__.args.jsonPath);
const layout = JSON.parse(await f.text());

// layout: { outline:[[x,y]...], nets:[{name, polygons:[[[x,y]...]]}] } 单位已转 mil
const outlinePoly = eda.pcb_MathPolygon.createPolygon(
  [layout.outline[0][0], layout.outline[0][1], 'L',
   ...layout.outline.slice(1).flat()]
);
await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, 10, false);

for (const net of layout.nets) {
  for (const ring of net.polygons) {
    const poly = eda.pcb_MathPolygon.createComplexPolygon([
      [ring[0][0], ring[0][1], 'L', ...ring.slice(1).flat()]
    ]);
    await eda.pcb_PrimitiveFill.create(1, poly, net.name, 0, 10, false);
  }
}

await eda.pcb_Document.save();
await eda.pcb_Document.zoomToBoardOutline();
const img = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
await eda.sys_FileSystem.saveFileToFileSystem(
  __CLI__.args.pngPath, img, undefined
);
return { board: p.data[0].pcb.name, nets: layout.nets.length };
```

Python 侧命令行（bash；PowerShell 不捕获该程序 stdout）：

```bash
lceda-pro doctor                 # 期望 connected:true，否则先开客户端 / lceda-pro open
S=$(lceda-pro open --path "C:/.../MyFilter.eprj3" | python -c "import sys,json;print(json.load(sys.stdin)['value']['sessionId'])")
lceda-pro invoke --session "$S" --code-file render_layout.js \
  --args '{"jsonPath":"C:/.../MyFilter/layout.json","pngPath":"C:/.../MyFilter/pcb.png"}' \
  --timeout 300000
```

工程骨架不必手写索引：`dmt_Project.createProject()` **会自动建好默认 Board + Schematic + PCB**，
`getCurrentProjectInfo().data[0].pcb.uuid` 就是可直接画的 PCB；只有需要多块板时才再调
`createSchematic` / `createPcb` / `createBoard`（实测会多出第二块 Board）。
截图写盘要求目标目录**已存在**（`saveFileToFileSystem` 不会替你建目录，失败只返回 `false`），
URI 以 `/` 结尾时把文件名作为第三个参数传进去。

### 路径 B：Python 直接生成 `.epcb2`（文件优先 / Git 友好）

```
建一次模板工程（API 或 GUI）→ 从真实 .epcb2 抄 DOCHEAD + 板层模板记录
→ Python 追加 NET/POLY/FILL/LINE 业务记录（LF + 行尾 |）
→ format validate → 写入工程 pcb/（编辑器开着时不要并发写，先写 build/ 再替换）
→ 编辑器自动重载 → 截图/DRC/Gerber
```

优点：一份纯文本“版图文件”，可 diff、可归档、不依赖 GUI 会话；
缺点：模板记录、`ticket`/`id`、引用关系都容易错，必须先有导出样本 + 校验。
**不建议让 Python 从零手搓整个 `.epcb2`**，官方明确推荐从编辑器导出收集库/模板记录。

另外 `SYS_FileManager.setDocumentSource(source)`（BETA）可以把整段文档源码写回当前打开的文档，
可当作“不落盘直接替换”的备选，但同样要求源码格式完全合法。

### 路径 C：DXF（不作为自动方案）

GUI 能导入 DXF，但：

- 只能手动菜单操作，CLI/扩展 API 没有对应接口；
- 导入的是折线/线条，要手工再转成板框/挖槽/禁止区，**不能直接变铜皮**；
- 对滤波器图形，还得逐段描成多边形，不如路径 A 直接。

## 5. 建议给本项目的中间格式

Python 只产出与 EDA 无关的 `layout.json`（单位 mm，右手坐标），适配层负责：

1. `mm → mil`（×39.37007874）；
2. 原点与轴向：**数据坐标原点在板子左下，Y 向上**（已实测，与常规笛卡尔一致，无需翻转）；
3. 每段微带按“网络名 → 多边形环”组织，`GND` 单独一层/一块；
4. 板框单独字段；端口单独标记（后续可生成焊盘或测试点）。

示意：

```json
{
  "unit": "mm",
  "outline": [[0,0],[50,0],[50,30],[0,30]],
  "ports": [{"name":"P1","at":[2,15],"width":1.9},{"name":"P2","at":[48,15],"width":1.9}],
  "nets": [
    {"name":"P1","layer":"top","polygons":[[[0,14.05],[6,14.05],[6,15.95],[0,15.95]]]},
    {"name":"P2","layer":"top","polygons":[[[44,14.05],[50,14.05],[50,15.95],[44,15.95]]]},
    {"name":"GND","layer":"bottom","polygons":[[[0,0],[50,0],[50,30],[0,30]]]}
  ]
}
```

> 无源滤波器没有器件，DRC 的“原理图网表 vs PCB 网表”比较会没有对象；
> 若需要 DRC 通过，可建一个两端口的最小原理图（两个连接器/焊盘）与 PCB 对应，
> 或只把网名当标注、跳过网表比较，最终以 Gerber 为准。

## 6. 怎么查看、怎么验证

| 方式 | 做法 | 用途 |
| --- | --- | --- |
| 客户端 GUI | 打开 `.eprj3`，进 PCB 页 | 日常编辑/目检 |
| CLI 无头截图 | `open --path` → `openDocument(pcbUuid)` → `zoomToBoardOutline` → `getCurrentRenderedAreaImage(tabId)` | 自动化回归、给用户看结果 |
| easyeda-viewer | 单文件 HTML / 桌面 exe，直接拖 `.epcb2`/`.eprj3`；支持 headless `export.mjs` 出 PNG/SVG | 离线预览、CI 出图，不需要客户端 |
| 格式校验 | `lceda-pro format validate --file x.epcb2` | 写盘前查结构/字段/引用 |
| 制造验证 | `pcb_ManufactureData.getGerberFile(...)` 导出 Gerber | 最终以 Gerber/DRC 为准 |

## 7. 坑与约束（写代码前先记住）

1. `.eprj3` 是**双向同步**：编辑器开着时并发写盘会打架；先写 `build/` 再替换，或改用 API 落图。
2. CLI 写文件只允许 `APP_PROJECT_DIR` 及其子目录；路径用正斜杠。
3. `invoke` 的 `ok:true` 只代表 JS 跑完，业务结果要看 `value`；超时不会中断代码。
4. `--code` 受 Windows 命令行 ~32 KB 限制，几何数据走文件/`--code-file`。
5. `Fill`/`Pour`/`Region`/`importProjectByProjectFile` 均为 BETA，签名以 `doc api` 为准。
6. 大批量图元按 20–25 个一批 invoke，`--timeout` 留余量。
7. 不要用 `--args` 传大数组；用工程目录内的 JSON 文件。
8. 单位：PCB 一律 mil；原理图是 10 mil 网格、A4=1170×825。
9. PowerShell 捕获不到该程序 stdout，脚本用 bash 或 `| Out-String`。
10. `.epcb2` 的 `ticket` 必须小于其属性记录；`FILL` 的 `path` 是复杂多边形、`POLY` 的是单多边形。
11. 圆角/斜接不要指望 `Line` 自动生成：要么用 `FILL` 多边形，要么显式给折点。

## 8. 本机实测记录（客户端 4.1.128，2026-12-11）

跑的闭环：`open --headless` → `invoke createProject/openProject` → 画板框 + 顶层两片铜 + 底层地
→ `save` → `zoomToBoardOutline` → 截图 → 导 Gerber → `session close --destroy`。

结果：

| 项 | 结果 |
| --- | --- |
| CLI 位置 | `D:\LC_EDA\lceda-pro\lceda-pro.exe`，版本 `4.1.128.eafc08c8`，**不在 PATH**（要用全路径） |
| 数据目录 | `C:\Users\Ryan\Documents\LCEDA-Pro`；工程落在 `projects/<friendly name>/` |
| `PCB_PrimitiveFill.create` | 签名一致；`fillMode` 枚举 `SOLID=0` `MESH=1` `INNER_ELECTRICAL_LAYER=2`；`visibility: beta` |
| `PCB_MathPolygon.createComplexPolygon` | 可用；源数组 `[x,y,'L',...]`、`['R',...]`、`['CIRCLE',...]` |
| 坐标 | 单位 mil；**原点左下、Y 向上**；50×30 mm 板框 = 1968.5×1181.1 mil |
| 板框 | layer 11 + `Polyline.create` 即可；落盘 `POLY.polyType` 实际是 `NORMAL`，Gerber 仍生成 `Gerber_BoardOutlineLayer.GKO` |
| 铜皮 | 顶层 `FILL` 渲染红色、底层 `FILL` 渲染蓝色，形状与坐标一致 |
| 网络 | 给 `Fill` 传 `netName` 后，编辑器自动追加 `NET` 记录（`id` 形如 `["NET","P1"]`） |
| 落盘 | 生成的 `.epcb2` 里 `FILL` 还带 `preNet`、`refs:[null]`、`isBridgingCopper:false`、`networkList:[]` |
| Fill 线宽 | 传 `lineWidth=10`，落盘 `width:0.2`；SOLID 填充的描边宽按层默认，别依赖该参数 |
| 项目骨架 | `createProject` 已自动建默认 Board + Schematic + PCB；再显式建会多出第二块板 |
| 截图 | `getCurrentRenderedAreaImage` 可用；保存目录必须已存在，否则返回 `false` |
| Gerber | `getGerberFile` 返回 ZIP（PK 头），含 `.GTL/.GBL/.GKO/.GTS/.GBS...`；能正常导出 |

尚未实测（后续做工具时再补）：

- 同一 `netName` 多片 `Fill` 的合并/渲染行为（本次是多网络各一片）；
- 无原理图器件时 `PCB_Drc.check()` 的判定（本次只有网络没有焊盘，未跑 DRC）；
- 纯手写 `.epcb2` 的最小模板集（本次模板来自编辑器导出，154 行中大部分是板层/规则）；
- `setDocumentSource` 替换整份 PCB 源码的稳定性。

## 9. 参考

- CLI（中文）：https://prodocs.easyeda.com/cn/api/guide/cli.html
- CLI for AI（裸 Markdown）：https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md
- 格式文档：https://prodocs.easyeda.com/cn/format/index/
- 格式 skill 仓库（类型定义/示例/Schema）：https://github.com/easyeda/easyeda-format-skill
- 工程文件夹格式：https://github.com/easyeda/easyeda-eprj3-format
- 离线查看器：https://github.com/easyeda/easyeda-viewer
- 完整案例：https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai
- 导入 DXF（GUI）：https://prodocs.lceda.cn/cn/pcb/file-import-dxf
- 扩展 API 参考：https://prodocs.lceda.cn/cn/api/reference/pro-api.html
