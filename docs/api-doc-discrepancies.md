← 返回 [AGENT.md](../AGENT.md)

# 立创 EDA 文档与本机实测差异

> 实测日期：2026-12-11
> 客户端：JLCEDA Pro **4.1.128.eafc08c8**
> CLI：`D:\LC_EDA\lceda-pro\lceda-pro.exe`
> 实测流程与产物：[阶段一实机验证记录](dev/stage1-verification.md)

## 1. 记录原则

本文记录的是**当前安装版本的文档描述与运行时行为之间的差异**，不是对官方文档整体正确性的结论。

差异可能来自：

- 在线 API 文档滞后于桌面客户端；
- CLI 内置 `doc api` 与运行时 API 模块版本不同；
- 文档示例本身不完整；
- 特定版本的客户端或 API 模块缺陷；
- 调用前置条件（当前工程、激活 PCB、异步加载）未满足。

因此每项分为「已确认现象」和「尚未确认的原因」。**未确认前，不把客户端内部异常直接归因于官方文档错误，也不假设新版本一定存在同样问题。**

后续升级客户端时，应重新运行 `lceda-pro --help`、`lceda-pro doctor`、`lceda-pro doc api` 和阶段一脚本，并以新结果更新本文。

## 2. 已确认差异

### D1. `createProject()` 是否自动创建文档

- **文档描述**：`DMT_Project.createProject` 的备注写明“新建工程不初始化任何文档”，需要显式创建 schematic / PCB / board。
- **本机实测**：调用后工程自动出现默认 Board、Schematic 和 PCB。
- **额外复现**：在已自动创建骨架的工程上再调用 `DMT_Board.createBoard()`，会产生第二块 Board。
- **当前结论**：4.1.128 的实际行为与备注不一致；原因未确认，不据此判断哪一版本开始变化。
- **项目处理**：只调用 `createProject()`，然后使用 `getCurrentProjectInfo().data[]` 中已有的 Board 和 `board.pcb`，不再额外创建 Board。

### D2. `getCurrentProjectInfo()` 的工程树结构

- **常见示例/既有调研假设**：使用 `boards[].pcbs[]` 访问 PCB。
- **本机实测结构**：

  ```text
  info.data[]
    └── Board
        ├── name
        ├── schematic
        └── pcb
            ├── uuid
            └── name
  ```

- **当前结论**：该版本实际返回 `data[]`，Board 下是单个 `pcb` 对象。
- **项目处理**：统一通过 `info.data.find(item => item.itemType === 'Board')?.pcb` 获取 PCB。
- **原因状态**：未确认是在线文档遗漏、类型定义未覆盖，还是版本变更。

### D3. 新工程创建后的激活时序

- **文档描述**：`createProject()` 返回工程 UUID；`openProject()` 用于打开工程；`waitForReady()` 用于等待工程树就绪。
- **本机实测**：
  - `createProject()` 后立即 `openProject(projectUuid)` 返回 `false`；
  - 即使短暂等待，`waitForReady(projectUuid)` 也可能返回 `false`，但磁盘上已经生成 `.eprj3`；
  - 此阶段 `getCurrentProjectInfo()` 可能为空。
- **可靠替代流程**：创建后关闭空会话，使用 CLI `open --path <绝对路径>` 打开生成的 `.eprj3`，再轮询当前工程和 `data[].pcb.uuid`。
- **原因状态**：未确认是异步激活窗口、工作区同步还是接口实现问题。

### D4. CLI `open --path` 的相对路径行为

- **本机实测**：传相对路径时，CLI 返回 `ok:true` 和 session，但随后 API 在等待后仍读不到当前工程；传绝对路径正常。
- **当前结论**：自动化流程只使用绝对路径和正斜杠。
- **原因状态**：未确认相对路径是否属于官方不支持范围；本文不将其定性为文档错误。

### D5. `PCB_PrimitiveFill.create` 需要复杂多边形

- **文档示例**：`PCB_PrimitiveFill.create` 的示例把 `pcb_MathPolygon.createPolygon(...)` 的直接返回值作为 `complexPolygon` 参数。
- **本机实测**：普通多边形直接传入时，在客户端 API 内部报：

  ```text
  Cannot read properties of undefined (reading 'primitiveId')
  ```

- **已验证可用调用**：

  ```js
  const source = ['R', x, y, width, height, 0, 0];
  const polygon = eda.pcb_MathPolygon.createComplexPolygon([source]);
  await eda.pcb_PrimitiveFill.create(1, polygon, 'RF_IN', 0, 10, false);
  ```

- **原因状态**：参数名和类型标注都指向复杂多边形，但在线示例使用普通多边形。究竟是示例问题还是运行时缺陷，尚未确认。

### D6. Fill 复杂多边形中的 `L` 路径

- **文档描述**：`TPCB_PolygonSourceArray` 支持 `[x0,y0,'L',x1,y1,...]` 多边形路径。
- **本机实测**：同样的 `L` 路径用于板框 `PCB_PrimitivePolyline` 正常，但放入 `createComplexPolygon([...])` 后用于 Fill 会触发内部 `primitiveId` 异常。
- **已验证可用调用**：矩形改用 `['R', x, y, w, h, 0, 0]` 后创建成功。
- **影响范围**：阶段一仅使用矩形，因此不受阻碍；任意多边形铜皮在阶段二必须重新验证，不能直接沿用 `L` 路径。
- **原因状态**：未确认是 Fill 对复杂多边形路径解析的问题，还是调用形式仍有遗漏。

### D7. `RECTANGLE` 焊盘创建异常

- **文档描述**：`TPCB_PrimitivePadShape` 包含 `['RECTANGLE', width, height, round]`。
- **本机实测**：
  - `['RECTANGLE', width, height, 0]`：客户端内部 `primitiveId` 异常；
  - `['RECTANGLE', width, height]`：同样异常；
  - `['ELLIPSE', width, height]`：正常创建、保存和读回。
- **项目处理**：阶段一样例使用直径 2 mm 的 `ELLIPSE` SMD 焊盘，不绕过或修改客户端内部数据。
- **原因状态**：未确认矩形焊盘是否在所有尺寸、层号或调用方式下都失败；不能据此宣称矩形焊盘功能整体不可用。

### D8. 坐标和尺寸的保存精度

- **本机实测**：
  - 焊盘坐标、直径量化到 **0.1 mil**；
  - 板框和铜皮坐标保留 **四位小数 mil**。
- **示例**：JSON 中 2 mm 对应 `78.740157... mil`，焊盘读回为 `78.7 mil`。
- **项目处理**：焊盘容差设为 `0.051 mil`；其余几何使用更严格的容差。该差异属于精度行为，不直接判定为文档错误。

### D9. `zoomToBoardOutline()` 所属 API

- **本机内置参考**：该方法列在 `PCB_Document` 下。
- **项目处理**：调用 `eda.pcb_Document.zoomToBoardOutline()`。
- **说明**：这是项目早期脚本按错误命名空间调用导致的修正；内置参考本身一致，不算已确认的官方文档缺陷。

### D10. PCB 坐标 Y 方向

- **既有调研中的待确认项**：曾记录“PCB 数据 Y 方向与直觉相反，需用方块校准”。
- **本机实测**：数据坐标 X 向右、Y 向上；画布渲染 Y 向下。JSON 中 `y=16 mm` 的丝印显示在板框上方。
- **项目处理**：JSON 到 API 不做 Y 翻转。
- **原因状态**：早期调研结论是风险提示，不是官方格式规范；本次实测修正了项目假设。

### D11. `format validate` 的校验范围与生成文件冲突

- **`.eprj3` 索引**：`lceda-pro format validate --file <index.eprj3>` 返回 `UNSUPPORTED_FORMAT`。该工具面向含 DOCHEAD 的文档源码，不用于校验文件夹工程索引。
- **编辑器生成的 `PCB1.epcb2`**：校验返回 4 个错误和 1 个信息：
  - `PREFERENCE` 缺 `preferenceConfig`；
  - 3 个默认 `PRIMITIVE` 记录缺 `display`；
  - `META.board` 引用的是另一文件中的 Board，单文件校验无法核实。
- **重要区别**：这些记录由客户端自动生成，工程可以正常保存和重新打开；不能把校验报错直接等同于工程损坏。
- **项目处理**：阶段一不手工修改编辑器生成的默认记录。后续若直接生成 `.epcb2`，需单独建立校验基线并处理这些版本差异。
- **原因状态**：未确认是 Schema 滞后、可选字段判定问题，还是单文件校验无法覆盖跨文件引用。

## 3. 复现依据

阶段一运行保留了每一步 CLI JSON：

```text
build/stage1/logs/00-doctor.json
build/stage1/logs/01-version.txt
build/stage1/logs/03-create-project.json
build/stage1/logs/03d-setup-pcb.json
build/stage1/logs/04-render.json
build/stage1/logs/07-verify.json
build/stage1/logs/08-export.json
```

独立问题使用临时小脚本验证，未把临时探针保留为项目正式接口。正式可重复流程：

```bash
uv run python scripts/run_stage1.py --output D:/Python_project/LC_filter/build/stage1-recheck
```

## 4. 对后续阶段的影响

1. **阶段二可以继续**：最小绘图链路已经验证，不应再次从零调查基础 API。
2. **任意多边形 Fill 必须重新验证**：`R` 语法只证明矩形可用，不能推断 `L`、ARC、孔洞都可用。
3. **矩形焊盘暂不作为已验证能力**：需要更多尺寸、层号和调用方式测试，或等待客户端修复。
4. **工程骨架以运行时结构为准**：适配层应封装 `data[].pcb`，不要硬编码文档中的旧结构。
5. **升级客户端后回归**：重点重测 D1、D3、D5、D6、D7、D11。
6. **不把文档差异等同于射频或制造问题**：DRC、Gerber 和电磁性能是独立验收维度。

## 5. 官方参考入口

- [扩展 API 参考](https://prodocs.easyeda.com/cn/api/reference/pro-api.html)
- [`DMT_Project.createProject`](https://prodocs.easyeda.com/cn/api/reference/pro-api.dmt_project.createproject.html)
- [`PCB_PrimitiveFill.create`](https://prodocs.easyeda.com/cn/api/reference/pro-api.pcb_primitivefill.create.html)
- [`PCB_PrimitivePad.create`](https://prodocs.easyeda.com/cn/api/reference/pro-api.pcb_primitivepad.create.html)
- [`TPCB_PrimitivePadShape`](https://prodocs.easyeda.com/cn/api/reference/pro-api.tpcb_primitivepadshape.html)
- [CLI 文档](https://prodocs.easyeda.com/cn/api/guide/cli.html)

以上链接用于对照；本机安装版本的 `--help` 和 `doc api` 输出仍是项目开发时的首要依据。
