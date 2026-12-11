← 返回 [AGENT.md](../AGENT.md)

# `layout.json` 格式（schema version 1）

> 状态：阶段二输入契约。所有尺寸和坐标均使用 **mm**；本文不定义滤波器综合算法，也不直接生成 `.epcb2`。
> 机器可读定义：[`src/lc_filter/eda/layout.schema.json`](../src/lc_filter/eda/layout.schema.json)。

## 1. 基本约定

- 文件必须是 UTF-8 JSON 对象，`schema_version` 固定为整数 `1`，`units` 固定为字符串 `"mm"`；非 UTF-8 输入返回 JSON 读取错误。
- 输入文件最大 **5 MiB**。
- 坐标系为 **X 向右、Y 向上**。Python 只做 mm → mil 数值转换，不翻转 Y。
- 本机 JLCEDA Pro 4.1.128 实测：多边形源数组也必须保持正 Y 向上，不做在线文档所述的 SVG Y 取反。对 Fill 取反会产生异常 phantom 对象，并在 `getState_PrimitiveId` 报 `primitiveId undefined`；这是本地运行时临时差异记录，不表示官方文档整体错误，详见 [阶段二实现说明](dev/stage2-implementation.md)。
- 所有数值必须是有限实数；布尔值不算数值。JSON 中的 `NaN`、`Infinity` 等非标准数值必须拒绝。
- version 1 实现还限制：坐标（包括多边形顶点）在 `-10000 ~ 10000 mm`；正尺寸在 `[0.001, 10000] mm`；文本旋转角在 `-360 ~ 360°`。
- 数量限制：`copper` 最多 100 项，`vias` 最多 10000 项，`texts` 最多 1000 项，`nets` 最多 10000 项。
- 单个多边形最多 **1000** 个顶点，所有多边形顶点总数最多 **10000**。
- mm → mil 转换后不得因舍入而坍缩或变成零尺寸；通孔钻孔直径必须严格小于外径。
- 根对象 `name` 为 1～128 个字符，必须以字母或数字开头，仅允许字母、数字、下划线和连字符（`[A-Za-z0-9][A-Za-z0-9_-]*`），用于防止路径穿越。
- `nets` 中的网络名仍为 1～128 个字符且至少包含一个非空白字符，允许内部含空格，不套用根对象 `name` 的安全字符限制。
- 文本为 1～256 个字符。
- 本文列出的字段是**唯一允许字段**。根对象及每个嵌套对象都禁止额外字段，不能用扩展字段传递端口、器件或盲埋孔信息。
- 多边形按顶点数组顺序表达，**隐式闭合**：末点连接首点，因此不要重复书写首点。复杂 Fill 所需的显式首点闭合由转译层构造，不要求输入 JSON 重复首点。
- 铜皮只支持实心简单多边形，不支持多边形孔洞、圆弧或复合铜皮。

## 2. 根对象

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `schema_version` | integer | 是 | 只能为 `1` |
| `units` | string | 是 | 只能为 `"mm"` |
| `name` | string | 是 | 安全工程/目录名：1～128 字符，字母或数字开头，仅含字母、数字、下划线、连字符 |
| `board` | object | 是 | 板框，见第 3 节 |
| `copper` | array | 是 | 实心铜皮数组，可以为空，最多 100 项 |
| `vias` | array | 是 | 通孔数组，可以为空，最多 10000 项 |
| `texts` | array | 是 | 丝印文本数组，可以为空，最多 1000 项 |
| `nets` | array&lt;string&gt; | 是 | 网络名称声明，可以为空，最多 10000 项；每个名称为 1～128 字符且至少含一个非空白字符，内部可含空格，且不重复 |

`copper[].net` 和 `vias[].net` 必须出现在 `nets` 中。`nets` 是网络白名单，不允许通过图元隐式创建未声明网络。

## 3. `board`：板框

```json
{
  "outline_mm": [[0, 0], [30, 0], [30, 20], [0, 20]]
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `outline_mm` | array&lt;array&lt;number&gt;&gt; | 是 | 3～1000 个顶点，每个顶点为 `[x_mm, y_mm]` |

板框规则：

1. 每个顶点恰好包含两个有限数值。
2. 顶点按顺序构成简单多边形，不自交，非相邻边不得相交或接触。
3. 不允许连续重复顶点、零长度边或零面积多边形。
4. 首点不重复；最后一点到第一点的闭合边由格式隐含。
5. 顶点顺序可顺时针或逆时针，不强制方向。
6. 板框固定转译到 `outline = 11` 层，不使用 `layer` 字段。

## 4. `copper[]`：实心铜皮

```json
{
  "layer": "top",
  "net": "RF_IN",
  "polygon_mm": [[2, 9], [15, 9], [15, 11], [2, 11]]
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `layer` | string | 是 | 只能为 `"top"` 或 `"bottom"` |
| `net` | string | 是 | 非空，且已在根对象 `nets` 中声明 |
| `polygon_mm` | array&lt;array&lt;number&gt;&gt; | 是 | 实心简单多边形，3～1000 个顶点，其余规则与板框相同 |

铜皮固定使用实心 Fill 图元，不支持只描述轮廓的线宽铜皮。层名到 EDA 层号的映射见第 7 节。

## 5. `vias[]`：通孔

```json
{
  "x_mm": 10.0,
  "y_mm": 10.0,
  "hole_diameter_mm": 0.6,
  "diameter_mm": 1.2,
  "net": "RF_IN",
  "type": "through"
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `x_mm` | number | 是 | 通孔中心 X 坐标，有限数值 |
| `y_mm` | number | 是 | 通孔中心 Y 坐标，有限数值 |
| `hole_diameter_mm` | number | 是 | 钻孔直径，必须大于 0 |
| `diameter_mm` | number | 是 | 孔环外径，必须大于 0，且大于钻孔直径 |
| `net` | string | 是 | 非空，且已在根对象 `nets` 中声明 |
| `type` | string | 是 | 只能为 `"through"` |

通孔中心必须位于板框内部或边界上。通孔必须转译为独立的 **`PCB_PrimitiveVia`**，不能为了复用焊盘逻辑而转成 `PCB_PrimitivePad`。本 Schema 不支持盲孔、埋孔、微孔或孔环偏移。

## 6. `texts[]`：丝印文本

```json
{
  "layer": "top_silkscreen",
  "text": "LC FILTER",
  "x_mm": 3.0,
  "y_mm": 16.0,
  "font_size_mm": 1.5,
  "line_width_mm": 0.15,
  "rotation": 0
}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `layer` | string | 是 | 只能为 `"top_silkscreen"` 或 `"bottom_silkscreen"` |
| `text` | string | 是 | 非空文本 |
| `x_mm` | number | 是 | 文本锚点 X 坐标，有限数值 |
| `y_mm` | number | 是 | 文本锚点 Y 坐标，有限数值 |
| `font_size_mm` | number | 是 | 字号，必须大于 0 |
| `line_width_mm` | number | 是 | 线宽，必须大于 0 |
| `rotation` | number | 否 | 旋转角度，单位为度，有限数值；省略时按 `0` 处理 |

## 7. EDA 层映射与单位转换

| JSON 层名 | EDA 层号 | 图元 |
| --- | --- | --- |
| `top` | `1` | `PCB_PrimitiveFill` |
| `bottom` | `2` | `PCB_PrimitiveFill` |
| `top_silkscreen` | `3` | `PCB_PrimitiveString` |
| `bottom_silkscreen` | `4` | `PCB_PrimitiveString` |
| 板框（无 `layer` 字段） | `11` | `PCB_PrimitivePolyline` |

转换关系：

```text
value_mil = value_mm × 1000 / 25.4
```

公开 JSON、Python 转译计划和本机 4.1.128 的多边形源数组均保持 X 右、Y 上，转换只改变单位，不改变顶点顺序或坐标方向。EDA 保存时的量化精度另行处理，不能为了迎合量化精度而修改输入 Schema。

## 8. 完整示例

```json
{
  "schema_version": 1,
  "units": "mm",
  "name": "lc-stage2-example",
  "board": {
    "outline_mm": [[0, 0], [30, 0], [30, 20], [0, 20]]
  },
  "copper": [
    {
      "layer": "top",
      "net": "RF_IN",
      "polygon_mm": [[2, 9], [15, 9], [15, 11], [2, 11]]
    }
  ],
  "vias": [
    {
      "x_mm": 20,
      "y_mm": 10,
      "hole_diameter_mm": 0.6,
      "diameter_mm": 1.2,
      "net": "RF_IN",
      "type": "through"
    }
  ],
  "texts": [
    {
      "layer": "top_silkscreen",
      "text": "LC FILTER",
      "x_mm": 3,
      "y_mm": 16,
      "font_size_mm": 1.5,
      "line_width_mm": 0.15
    }
  ],
  "nets": ["RF_IN"]
}
```

## 9. 不在本 Schema 支持范围内

出现以下字段或语义时，校验器必须明确报错，不得静默忽略：

- `ports`、端口焊盘、无端口焊盘或任何 `PCB_PrimitivePad` 输入；
- 器件、封装、元件位号及器件参数；
- `layers`、数字层号等绕过层名枚举的字段；
- 盲孔、埋孔、微孔及非 `through` 类型；
- 铜皮孔洞、圆弧、额外多边形属性；
- 根对象或嵌套对象的任何未定义字段。
