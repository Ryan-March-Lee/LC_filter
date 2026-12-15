# LC_EDA 项目文档索引

本项目基于**嘉立创EDA专业版（EasyEDA Pro）**桌面客户端内置的 CLI 做二次开发，
用 Python 编写工具与脚本。

本文件是**项目级索引**：只登记文档目录和阅读时机，**不写任何细节**。
需要具体内容时，按下方链接跳转到对应文档。

## 项目概况

- 技术栈：Python 3.12 + uv（`.venv` 在项目根目录，运行统一用 `uv run ...`）
- 代码目录：`src/lc_filter/`
- 文档目录：`docs/`

## 文档目录

| 文档 | 内容 | 何时读 |
| --- | --- | --- |
| [`docs/eda-resources.md`](docs/eda-resources.md) | 立创EDA 官方格式文档、GitHub 仓库、CLI 文档、客户端下载入口，以及少量速记要点 | 查格式规范、调 CLI、找参考实现之前 |
| [`docs/cli-layout-research.md`](docs/cli-layout-research.md) | 微带滤波器版图经 Python + CLI 生成的路线调研、文件格式、绘图 API、查看验收与实机验证清单 | 设计自动版图工具架构、确定输入输出格式、开始 EDA 适配开发之前 |
| [`docs/cli-layout-pipeline.md`](docs/cli-layout-pipeline.md) | CLI 版图落地调研：可输入/不可输入的格式、`.epcb2` 记录、滤波器图元 API、三条落地路径、查看与验证方式、坑与待实测项 | 设计 Python→CLI 落图链路、选版图文件形态之前 |
| [`docs/implementation-plan.md`](docs/implementation-plan.md) | 实施顺序：最小绘图验证、JSON 转译层、保存验收、滤波器计算、界面及各阶段验收标准 | 开始开发、确定当前阶段和完成标准之前 |
| [`docs/layout-json.md`](docs/layout-json.md) | `layout.json` version 1 字段、严格校验规则、EDA 层映射、单位与支持范围 | 编写或校验版图 JSON、排查输入格式之前 |
| [`docs/dev/stage2-implementation.md`](docs/dev/stage2-implementation.md) | 阶段二实现说明：校验/转译模块、Python CLI、dry-run、56 项测试、打包与实机验收结果 | 使用或维护阶段二转译层、复盘实机差异或开始阶段三之前 |
| [`docs/dev/stage3-implementation.md`](docs/dev/stage3-implementation.md) | 阶段三实现说明：重开验收、DRC 语义、PNG/Gerber 内容检查、失败阶段、headless 实机结果与 71 项测试 | 使用或维护完整 render 链路、排查 DRC/导出失败或开始阶段四之前 |
| [`docs/dev/stage4-implementation.md`](docs/dev/stage4-implementation.md) | 阶段四实现说明（历史记录）：微带单线模型、Chebyshev 原型、阶跃阻抗低通、Hammerstad–Jensen 耦合线全模型（Jansen 铜厚 + K–J 色散）、Cohn 平行耦合带通、v2 端口焊盘、232 项测试与已知限制；带通已于阶段五移除，当前只支持低通，见第 0 节 | 使用或维护滤波器计算模块、增加新拓扑或修改 layout schema 之前 |
| [`docs/dev/stage5-remove-bandpass-refactor-plan.md`](docs/dev/stage5-remove-bandpass-refactor-plan.md) | 阶段五重构计划：分阶段移除平行耦合带通，仅保留阶梯阻抗低通；含小步骤执行策略、技术决定、验收与回退 | 执行带通移除、审查重构范围或同步文档之前 |
| [`docs/dev/stage4-ads-precision-assessment.md`](docs/dev/stage4-ads-precision-assessment.md) | 阶段四 ADS Momentum 精度评估：几何保真度、理想/分布/全波三层对比、网格收敛与低通/带通指标偏差 | 判断综合结果射频精度、规划全波调谐或复盘版图误差来源时 |
| [`docs/dev/stage4-ads-500mhz-assessment.md`](docs/dev/stage4-ads-500mhz-assessment.md) | 500 MHz / 50 MHz 带通对比：复用既有 ADS Momentum 流程验证绝对频率影响、网格收敛与理论/全波差异 | 判断偏差是否由频率过高造成、复现低频对比实验时 |
| [`docs/dev/stage4-stepped-lowpass-500mhz-assessment.md`](docs/dev/stage4-stepped-lowpass-500mhz-assessment.md) | 500 MHz 高低阻抗阶跃低通对比：理论/全波误差、与平行耦合带通的拓扑差异及 2 GHz 频率对照 | 定位耦合结构偏差来源、评估单线微带模型可靠性时 |
| [`docs/dev/stage4-ml-correction-phase1-guide.md`](docs/dev/stage4-ml-correction-phase1-guide.md) | 机器学习残差修正第一阶段执行指南：固定工艺与样本预算、局部结构修正、完整设计采样、基线模型、分组验证与验收门限 | 开始一阶段数据采集、训练残差模型或决定是否扩展工艺范围时 |
| [`docs/dev/stage1-verification.md`](docs/dev/stage1-verification.md) | 阶段一实机验证记录：客户端版本、API 签名、产物、复现方法及文档差异 | 复现阶段一、排查 CLI/API 行为或开始阶段二之前 |
| [`docs/api-doc-discrepancies.md`](docs/api-doc-discrepancies.md) | 4.1.128 文档与运行时差异：现象、复现、可行替代方案、原因确认状态及后续影响 | 调用立创 API 前、排查版本差异、升级客户端或开始阶段二任意多边形绘图时 |
| [`docs/dev/stage5-phase0-baseline.md`](docs/dev/stage5-phase0-baseline.md) | 阶段五阶段 0 执行记录：冻结范围与工作区边界、旧带通实验复现基点 `04cb7b6`、公开 API 删除/保留清单及 Python/Node 基线测试结果 | 审计带通移除范围、确认保留共享能力或复现旧带通实验之前 |
| [`docs/dev/stage5-release-notes.md`](docs/dev/stage5-release-notes.md) | 阶段五 `0.2.0` 发布说明：破坏性删除的 CLI/API 与扩展能力、保留的低通与共享模型、旧带通实验复现提交及旧版图渲染边界、构建与端到端验证结果 | 升级到 `0.2.0`、确认破坏性变更或复现旧带通实验之前 |
| [`docs/filter-spec-entry-需求说明书.md`](docs/filter-spec-entry-需求说明书.md) | 需求说明书：只以中心频点、带宽为必填输入的目标，当前两个入口的参数现状，待查问题与未决影响 | 讨论滤波器指标入口、判断调查范围之前 |
| [`docs/filter-spec-entry-需求与裁决.md`](docs/filter-spec-entry-需求与裁决.md) | 需求与裁决记录：原始原话、范围依据与尚未回答的裁决问题 | 回查需求授权依据、确认未决项状态之前 |

<!-- 新增文档时在上表追加一行；细节写进子文档，本文件保持简短。 -->

## 约定

1. 本文件只做目录，不放代码、命令和参数细节。
2. 新增任何文档 → 在「文档目录」登记一行；文档内首行放回链 `← 返回 [AGENT.md](../AGENT.md)`（根目录文档写 `AGENT.md`）。
3. 文档按主题分目录：EDA 相关资料在 `docs/`，代码说明与设计记录后续另建 `docs/dev/`。
