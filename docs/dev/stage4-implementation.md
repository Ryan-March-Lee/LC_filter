← 返回 [AGENT.md](../AGENT.md)

# 阶段四实现说明（历史记录）：阶跃阻抗低通与平行耦合带通

> 日期：2026-12-14
> 状态：本文记录**阶段四当时的实现**，两种拓扑（阶跃阻抗低通、平行耦合带通）
> 均已完成计算与 `layout.json` 生成，并通过阶段二 schema、dry-run 转译和实机 render/验收。
> **阶段五重构已移除平行耦合带通**：带通/耦合模块、CLI 与测试均已删除，当前产品只支持
> 阶梯阻抗低通；需要复现旧带通实验时使用移除前提交 `04cb7b6`。
> 阶段四当时新增 v2 schema 与 SMD 端口焊盘；单线加入 Hammerstad 铜厚修正与
> Kirschning–Jansen 色散，耦合线换成 Hammerstad–Jensen 全模型并加入
> Jansen 铜厚与 Kirschning–Jansen 色散。低通实机 DRC **0 违规通过**；
> 带通 DRC 3 项 `No Connection`，全部是内部浮空谐振器，属拓扑本身特性。
> 阶段四当时全量 232 项测试通过；阶段五移除带通后为 192 项（扩展 Node 16 项）。
> 相关文档：[实施顺序](../implementation-plan.md)、[layout.json 格式](../layout-json.md)、
> [阶段三实现说明](stage3-implementation.md)。

## 0. 阶段五重构后的当前状态

- 当前支持的拓扑只有阶跃阻抗低通；带通综合不再是产品能力。
- `python -m lc_filter.synth` 只提供 `lowpass` 子命令，`bandpass` 参数与命令分派已删除。
- `src/lc_filter/synth/coupled.py`、`bandpass.py` 及扩展侧的 `core/coupled.js`、
  `core/bandpass.js` 已删除；对应 Python/Node 测试与带通 fixture 同步删除。
- `layout.json` v1/v2 schema 未收紧：旧平行耦合带通版图仍可作为通用几何被
  `lc_filter.eda` 校验、转译和渲染。扩展 `renderLayout` 仍只接受 v2（阶段四起
  即如此）；旧 v2 带通版图已固化为 `tests/fixtures/legacy-bandpass-v2.json` 的
  通用 EDA 回归。
- 复现旧带通实验需要真正运行旧代码：外部实验脚本
  （`LC_filter_precision_20261214/reference.py`）把源码路径写死为
  `D:\Python_project\LC_filter\src`，仅在临时 worktree 检出 `04cb7b6` 不会改变导入
  路径；应让该路径指向旧提交（检出 `04cb7b6`），或复制实验脚本并把导入路径改指
  旧检出。
- 当前回归：Python `192 passed`；扩展 Node 测试 16 项通过。

本文第 1–11 节保留阶段四的实现与实机记录；带通相关章节已明确标注为历史内容。

## 1. 范围

阶段四落地两条完整链路：

```text
低通指标 + 板材
  → Chebyshev/Butterworth 原型 g 值
  → 集总 L/C
  → 高低阻抗线 (Z, θ)
  → 线宽 W 与物理长度 L
  → 单条阶梯状顶层铜皮 + 底层地 + 板框
  → layout.json

带通指标 + 板材
  → 原型 g 值 → 导纳倒相器 J
  → 偶/奇模阻抗 Z0e/Z0o
  → 耦合线宽 W 与间距 S
  → λ/4 耦合段 + 对角线阶梯版图
  → layout.json
```

本阶段包含 v2 端口焊盘、单线铜厚修正与 Kirschning–Jansen 色散，以及耦合线的
Hammerstad–Jensen 全模型（Jansen 铜厚修正 + Kirschning–Jansen 色散）；
不包含不连续性补偿或电磁仿真。

带通链路（上面的第二条流程）为阶段四历史内容，已在阶段五整体移除；
当前综合只保留第一条阶梯阻抗低通链路。

## 2. 模块

```text
src/lc_filter/synth/
├── __init__.py      # 对外导出（仅低通与共享模型）
├── __main__.py      # python -m lc_filter.synth lowpass
├── microstrip.py    # 单线分析/综合、电长度、开路端伸长
├── prototype.py     # Chebyshev / Butterworth g 值
├── lowpass.py       # 集总 → 高低阻抗线综合
└── layout.py        # 低通几何 → layout.json
```

阶段四当时还有 `coupled.py`（Hammerstad–Jensen 耦合线分析/综合 + Jansen 铜厚
与 K–J 色散）和 `bandpass.py`（Cohn 倒相器 → 耦合段综合），阶段五已删除。

`microstrip.py` 只依赖 `math`；`lowpass.py` 与 `layout.py` 不依赖 EDA 层。只有
`__main__.py` 在写文件前调用 `lc_filter.eda.translator.validate_layout` 做一次
契约校验，因此计算核心仍可脱离立创独立运行和测试。

## 3. 微带单线模型

采用准静态 Hammerstad–Jensen (1980) 模型，长度以 mm、频率以 Hz 计：

```text
u = W/h
εeff = (εr+1)/2 + (εr-1)/2 · [(1 + 12/u)^(-1/2) + 0.04(1-u)²]   (u ≤ 1)
εeff = (εr+1)/2 + (εr-1)/2 · (1 + 12/u)^(-1/2)                    (u ≥ 1)
Z0   = (η0/2π) · ln(f(u)/u + √(1 + (2/u)²)) / √εeff
f(u) = 6 + (2π-6)·exp(-(30.666/u)^0.7528)
```

综合方向不另写公式，而是在 `characteristic_impedance` 上做**二分反解**，
保证分析与综合永远自洽。电长度换算：

```text
L = θ / (2πf√εeff / c)
```

另含 Hammerstad 开路端伸长 `Δl/h = 0.412(εeff+0.3)(u+0.264) /
[(εeff-0.258)(u+0.8)]`，供后续支节/谐振器布局扣除或留调谐余量。

与 scikit-rf `MLine`（同为 Hammerstad–Jensen、t=0）在 FR4 3 mm/1.6 mm/εr=4.4
处对比：Z0 50.5969 Ω vs 50.6212 Ω（差 0.048%），εeff 3.3255 vs 3.3249
（差 0.018%）。基础公式不是误差预算的主要来源。

### 3.1 铜厚修正（Hammerstad）

有限铜厚把线等效加宽。令 `t_h = t/h`：

```text
Δu₁ = (t_h/π) · ln(1 + 4e·tanh²(√(6.517u)) / t_h)
Δu_r = 0.5 · Δu₁ · (1 + 1/cosh(√(εr−1)))
u_eff = u + Δu_r
```

分析与综合统一使用 `u_eff`。1 oz 铜（0.035 mm）在 FR4 3 mm/1.6 mm 上
使 Z0 降低约 0.9%，同阻抗线宽窄约 1.5%。

### 3.2 色散（Kirschning–Jansen 1984）

```text
f_n = f·h / 1e9              (GHz·mm；f 用 Hz，h 用 mm)
εeff(f) = εr − (εr − εeff(0)) / (1 + P)
Z0(f)   = Z0(0) · (R13/R14)^R17
```

P 与 R1–R17 是闭式系数链，`analyze(..., frequency_hz=f)` 在 f>0 时启用；
`synthesize_width(..., frequency_hz=f)` 直接按色散后的 Z0 反解。
10 GHz、3 mm/1.6 mm/FR4 下与 scikit-rf 对比：Z0 52.775 vs 52.892 Ω，
εeff 3.625 vs 3.608。

**注意（阶段四历史）**：耦合线不使用单线近似。阶段四的 `coupled.py` 实现独立的
Hammerstad–Jensen 偶/奇模全模型、Jansen 铜厚修正与 Kirschning–Jansen 色散，
见第 6.2 节；单线模型只为它提供零厚度参考线和 50 Ω 馈线。该模块已在阶段五删除，
单线模型当前只服务阶梯阻抗低通。

## 4. 低通综合

1. 由 `chebyshev_g_values` / `butterworth_g_values` 得到 `g0..g(n+1)`。
2. 串联电感与并联电容：

```text
L_k = g_k · Z0 / ωc      (k 为奇)
C_k = g_k / (Z0 · ωc)    (k 为偶)
```

3. 用高阻抗线近似串联电感、低阻抗线近似并联电容：

```text
θ_series = atan(ωc L / Z_high)
θ_shunt  = atan(ωc C · Z_low)
```

4. 每段按自身线宽求 εeff，再换算物理长度。

默认参数：3 阶、0.1 dB、fc=2 GHz、FR4 εr=4.4、h=0.8 mm、Z0=50 Ω、
Z_high=100 Ω、Z_low=25 Ω、铜厚 0.035 mm。综合结果：总长约 29.51 mm，
最宽 4.16 mm，最大段电长度 29.84°，各段约 27°–30°。
（零厚度且不启用色散时约 29.54 mm / 4.20 mm；默认 0.035 mm 铜厚 + 2 GHz
色散为 29.51 mm / 4.16 mm。）

## 5. 布局生成

- 顶层电导带写成**单个阶梯状简单多边形**，相邻段共享精确边，避免多个矩形重叠。
- 底层地为一整块内缩矩形，网络 `GND`；顶层网络 `RF`。
- 板框为外扩 `board_margin_mm` 的矩形；丝印写入阶数、fc、Z0。
- 所有坐标保留 6 位小数，坐标与多边形规则沿用阶段二契约。

## 6. 平行耦合带通（阶段四历史，阶段五已移除）

### 6.1 电学设计（Cohn 方程）

N 阶滤波器用 N+1 个 λ/4 耦合段。由低通原型 g 值得到导纳倒相器：

```text
J01/Z0      = sqrt( π·FBW / (2·g0·g1) )
Jj,j+1/Z0   = (π·FBW/2) / sqrt(gj·gj+1)
JN,N+1/Z0   = sqrt( π·FBW / (2·gN·gN+1) )

Z0e = Z0·[1 + JZ0 + (JZ0)²]
Z0o = Z0·[1 − JZ0 + (JZ0)²]
```

每段物理长度 = √(le·lo) − Δl，其中 le、lo 分别是偶模和奇模的四分之一波长：

```text
le = c / (4·f0·√εe)      lo = c / (4·f0·√εo)
```

这与 Kirschning–Jansen 耦合模型的常用做法一致；旧版用单线 `εav` 近似，
在 εe 与 εo 相差较大时会有 1%–3% 的中心频率偏移。

### 6.2 耦合线全模型

静态部分采用 Hammerstad–Jensen (1980) 偶/奇模公式：先由零厚度单线得到
`Z0(u)` 与 `εs`，再用填充因子求：

```text
εe0 = (εr+1)/2 + (εr−1)/2 · (q∞e − Δq_t)
εo0 = [(εr+1)/2 + ao − εs] · (q∞o − Δq_t) + εs
Z0e0 = Z0·√(εs/εe0) / (1 − √εs·Q4·Z0/η0)
Z0o0 = Z0·√(εs/εo0) / (1 − √εs·Q10·Z0/η0)
```

铜厚按 Jansen (1978) 对偶/奇模分别修正等效宽度：

```text
Δu_t = th / (g·εr)
Δu   = (1.25·th/π)·(1 + ln[(2 + (4πu−2)/(1+e^(−100(u−1/2π)))]/th)
Δue  = Δu·[1 − 0.5·exp(−0.69·Δu/Δu_t)]
Δuo  = Δue + Δu_t
```

色散采用 Kirschning–Jansen (1984) 的 P1–P15、Q0–Q29 系数链，分别给出
`εe(f)`、`εo(f)` 与 `Z0e(f)`、`Z0o(f)`。`analyze_coupled(...)` 在 f>0 时启用
色散；`synthesize_coupled(...)` 用阻尼二维 Newton 对全模型反解 W 与 S，
因此综合→分析在目标频率上严格往返。

#### 交叉验证

教科书算例（Steer，Al2O3 εr=10、h=0.5 mm、w=0.5 mm、s=0.25 mm）：

| 量 | 本实现 | 参考 |
| --- | --- | --- |
| Z0e | 59.07 Ω | ≈59 Ω |
| Z0o | 36.93 Ω | ≈37 Ω |
| εe | 7.272 | 7.28 |
| εo | 5.843 | 5.82 |

参考表（RO4003C、h=0.508 mm、t=0）：

| 量 | 本实现 | 参考 | 差异 |
| --- | --- | --- | --- |
| W（端段） | 0.903 mm | 0.902 mm | +0.1% |
| W（内段） | 1.101 mm | 1.097 mm | +0.4% |
| S（端段） | 0.118 mm | 0.119 mm | −0.8% |
| S（内段） | 0.528 mm | 0.539 mm | −2.0% |

旧版 Akhtarzad 的间距偏差为 −16% 与 −26%，全模型已把它压到 −2% 以内。
更弱的耦合（第五阶、S≈0.93 mm）仍有约 −11%，说明模型在宽间距边缘仍会偏紧，
**强耦合/极窄缝和宽间距两端都必须经 EM 仿真确认**。

另外用 Steer 教材的另一种代数形式独立实现 Hammerstad–Jensen 公式，在
`0.2 ≤ u ≤ 4`、`0.1 ≤ g ≤ 2` 的网格上逐点比对：Z0e 差 < 0.3%，Z0o 差 < 2%
（极端窄线 u=0.2、g=0.1 的奇模差约 10%，该几何已超出滤波器常用区）。

### 6.3 版图

- N+1 段沿对角线阶梯排列，每段两条平行线，长度 λ/4。
- 第 i 个连通铜皮 = 第 i−1 段下边线 + 第 i 段上边线，二者在边界处相接，
  合起来是一个 λ/2 谐振器；首尾各接 50 Ω 馈线。
- 相邻连通铜皮之间就是该段的间距 `s_i`。
- 顶层是多个互相独立的 RF 铜皮（耦合线不直流相连），底层整块 GND。

### 6.4 默认设计

3 阶 0.1 dB、f0=2.4 GHz、FBW=10%、FR4 εr=4.4、h=0.8 mm、铜厚 0.035 mm：

```text
J/Z0        = 0.3902 / 0.1444 / 0.1444 / 0.3902
Z0e/Z0o     = 77.1/38.1, 58.3/43.8, 58.3/43.8, 77.1/38.1 Ω
W           = 1.091 / 1.455 / 1.455 / 1.091 mm
S           = 0.153 / 0.722 / 0.722 / 0.153 mm
每段长度    ≈ 17.30 / 16.91 / 16.91 / 17.30 mm
总长 68.43 mm，板框 82.43 × 12.33 mm
```

宽度、间距和段长都由同一套全模型给出：间距已包含铜厚，段长用 εe/εo
几何平均，全部在 f0=2.4 GHz 下取值。最小间距从旧模型的 0.100 mm
提高到 0.153 mm，对普通板厂的 0.1 mm 线距更友好。

### 6.5 端口焊盘（schema v2）

v2 在 v1 基础上新增必填 `pads` 数组，支持无孔 `ELLIPSE` SMD 焊盘。
转译计划新增 `pads`，JS 模板调用：

```text
PCB_PrimitivePad.create(layer, pad_number, x_mil, y_mil, rotation,
  ['ELLIPSE', length_mil, width_mil], net, null, 0, 0, 0, false, 0)
```

生成器在低通/带通的输入、输出端各放一个 RF 焊盘（P1、P2），
并在底层地放一个 GND1 焊盘。焊盘直径取 `max(馈线宽 + 0.4 mm, 1.5 mm)`；
坐标和尺寸量化到 0.1 mil，读回容差 0.101 mil。

实机结果：

- 低通加端口后 DRC **0 违规、`passed: true`**。
- 带通加端口后仍是 3 项 `No Connection`，对应 3 个内部浮空谐振器；
  耦合滤波器本来就不直流相连，这属于拓扑特性，不应靠加焊盘掩盖。

## 7. 命令

```bash
uv run python -m lc_filter.synth lowpass \
  --cutoff-hz 2e9 --er 4.4 --height-mm 0.8 \
  --order 3 --ripple-db 0.1 \
  --z-high 100 --z-low 25 \
  --output build/stage4/lpf-layout.json \
  --report build/stage4/lpf-report.json
```

随后可只校验/转译，不启动客户端：

```bash
uv run python -m lc_filter.eda render build/stage4/lpf-layout.json \
  --dry-run --preview-plan build/stage4/preview-plan.json
```

实机生成工程（需先启动立创 EDA 专业版客户端）：

```bash
uv run python -m lc_filter.eda render build/stage4/lpf-layout.json \
  --output build/stage4/render
```

平行耦合带通（阶段五已移除）：

`python -m lc_filter.synth bandpass` 子命令、`--center-hz`/`--fbw` 参数与命令分派
已在阶段五删除。阶段四当时的带通命令和实机结果保留在第 10 节与提交历史中；
复现旧带通实验请使用移除前提交 `04cb7b6`（见第 0 节）。

`--thickness-mm 0.035`（1 oz 铜）是 lowpass 的默认值；传 `0` 退回零厚度模型。
低通的线宽、段长和报告仍随铜厚/色散变化。

## 8. 校验与测试

- `tests/test_microstrip.py`：76 项，含参考点、综合→分析往返、四分之一波长、开路端伸长、铜厚、色散、非法输入。
- `tests/test_prototype.py`：9 项，Chebyshev/Butterworth 标准表、非法输入。
- `tests/test_lowpass.py`：12 项，段序、阻抗轨、线宽一致、角度与可制造性检查。
- `tests/test_layout.py`：9 项，低通 JSON 通过 `validate_layout`、几何包含、板框尺寸、CLI 落盘。
- `tests/test_pads.py`：10 项，v2 焊盘校验/转译、v1 兼容、重复编号、板外焊盘、未知网络、额外字段、非椭圆外形。
- 阶段四当时的 `tests/test_coupled.py`（22 项）、`tests/test_bandpass.py`（15 项）和
  `tests/test_bandpass_layout.py`（8 项）已在阶段五删除。
- 其余 71 项属于共享 EDA 测试：`test_translator.py` 39 项、`test_renderer.py` 11 项、
  `test_acceptance.py` 9 项、`test_cli.py` 7 项、`test_cli_commands.py` 5 项。
- 当前全量回归：`uv run pytest -q` → **192 passed**（阶段四当时 232 passed）；
  扩展 Node 测试 16 项通过。

## 9. 已知限制

**当前低通适用范围**

1. **无不连续性**：台阶、T 型结、弯折均未建模，阶梯低通段连接处会偏谐。
2. **小角度近似**：低阻抗段同时引入串联电抗，高阻抗段同时引入并联电纳；
   θ≈30° 时误差已不可忽略，需 EM 仿真或数值优化修正。
3. **端口焊盘**：v2 已支持 `ELLIPSE` 无孔 SMD 焊盘；仍不支持矩形焊盘、焊盘孔、
   通孔焊盘、特殊外形、器件或封装。
4. **DRC ≠ 射频达标**：阶段三的 DRC/PNG/Gerber 只证明可制造性，不证明指标。

**阶段四带通历史限制（带通移除后不再适用）**

- **耦合线模型的适用范围**：Hammerstad–Jensen / Kirschning–Jansen 在
  0.1 ≤ u ≤ 10、g > 0.01 内精度最好；极窄缝（强耦合）和很宽的缝两端仍有偏差，
  参考表中最弱的耦合 S 仍偏紧约 11%，**必须 EM 仿真/调谐后才能投产**。
- **耦合线开路端修正仍是单线近似**：段长扣除了单线 `Δl`，耦合端口的边缘场
  与单线并不完全相同，通常在 1%–2% 量级。
- **带通内部谐振器浮空**：平行耦合带通的内部谐振器在直流上互不相连，
  DRC 会保留 3 项 `No Connection`；这是拓扑特性，不是几何错误。

## 10. 实机验证

本节为阶段四实机记录；带通部分保留作历史证据，当前产品只提供低通链路。

### 阶跃阻抗低通（v2，含端口焊盘，默认 0.035 mm 铜厚）

```text
ok: true
reopened: true, verified: true
counts: outline 1, fills 2, vias 0, pads 3, texts 1
DRC: passed true, violations 0
project: build/stage4/lpf-thick-render/lc-stepped-lowpass/lc-filter-20261214-135127-034252.eprj3
```

`preview.png` 目视确认：P1/P2 分别在顶层 RF 线两端，GND1 在底层地内，
阶梯线、板框与丝印均正确。加入焊盘后 DRC 从 2 项 `No Connection` 变为 **0 项通过**。

### 平行耦合带通（历史记录：v2，含端口焊盘，默认 0.035 mm 铜厚）

```text
ok: true
reopened: true, verified: true
counts: outline 1, fills 6, vias 0, pads 3, texts 1
DRC: passed false, violations 3（全部为层 1 的 No Connection）
project: build/stage4/bpf-kj-render/lc-parallel-coupled-bandpass/lc-filter-20261214-140923-966395.eprj3
```

`preview.png` 目视确认：P1 在输入馈线左端、P2 在输出馈线右端、GND1 在底层地内；
5 个顶层 RF 连通块沿对角线阶梯排列。3 项 `No Connection` 对应 3 个内部浮空谐振器——
耦合滤波器本来就不直流相连，属拓扑特性，不是几何或焊盘错误。
全模型把最小间距从 0.100 mm 提高到 0.153 mm，版图重开、读回与导出仍全部通过。

### 早期 v1 记录

不含焊盘的 v1 版图也曾实机通过重开、读回、导出（低通 DRC 2 项、带通 DRC 4 项，
全部为 `No Connection`），证明“无端口 = DRC 不通过”的因果关系。

## 11. 下一步

1. 不连续性模型与数值优化（以 EM 或 ABCD 级联为目标）。
2. 未来可能的其他拓扑（当前不支持带通）：hairpin、SIR、交指/梳状等需要重新引入
   对应综合与版图模块，不能沿用已删除的耦合线实现。
3. 真实连接器封装与端口匹配设计（SMA/边缘馈电）。
4. 阶段四遗留的耦合线全模型校核（强耦合/宽间距两端偏差）需在旧提交 `04cb7b6`
   的代码上完成。
