← 返回 [AGENT.md](../AGENT.md)

# 立创EDA（EasyEDA Pro）资料索引

收录官方文档、格式仓库与工具链入口。链接以官方域名为准；第三方链接均来自官方仓库或其 README。

## 1. 文件格式文档

| 资源 | 地址 | 说明 |
| --- | --- | --- |
| 格式文档（中文） | https://prodocs.easyeda.com/cn/format/index/ | 类型索引 / 文档层 / 图元层 / 示例层 / JSON Schema / 更新日志 |
| 格式文档（英文） | https://prodocs.easyeda.com/en/format/index/ | 同上，英文版 |
| 格式文档（镜像） | https://prodocs.lceda.cn/cn/format/index/ | 国内域名镜像，内容同中文站 |
| 文件类型总表 | https://prodocs.easyeda.com/cn/introduction/introduction/ | 所有 `.e*` 后缀（eprj3 / esch2 / epcb2 / epan2 / ecfg / evar …）的定义 |

说明：格式文档由 GitHub 仓库 `easyeda/easyeda-format-skill` 的 `main` 分支自动同步生成；
栏目统计约 15 个文档领域、263 个图元页、263 个示例页、199 份 JSON Schema。

## 2. 格式相关 GitHub 仓库

| 仓库 | 地址 | 用途 |
| --- | --- | --- |
| easyeda-format-skill | https://github.com/easyeda/easyeda-format-skill | 格式文档与 JSON Schema 的源头；skill 本体与发布包 |
| easyeda-pro-eprj3-format | https://github.com/easyeda/easyeda-pro-eprj3-format | `.eprj3` 文件夹化工程格式说明（中英双语）+ 示例工程 |
| easyeda-eprj3-skill | https://github.com/easyeda/easyeda-eprj3-skill | 用 AI 直接生成 `.eprj3` 工程；含 `scripts/eda.js` 与各类 `add-*.js` 封装 |
| kicad-to-easyeda-eprj3 | https://github.com/easyeda/kicad-to-easyeda-eprj3 | KiCad 工程 → `.eprj3` 批量转换 |
| easyeda-viewer | https://github.com/easyeda/easyeda-viewer | `.eprj3` / `.epro2` / `.esch2` / `.epcb2` / `.elibz2` 预览 |

## 3. CLI 文档与实战案例

| 资源 | 地址 | 说明 |
| --- | --- | --- |
| 命令行客户端（中文） | https://prodocs.easyeda.com/cn/api/guide/cli.html | 命令参考、会话/工程/文档命令、直接生成工程文件 |
| CLI for AI（中文裸 Markdown） | https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md | 专供 AI Agent 阅读的完整工作流 |
| 命令行客户端（英文） | https://prodocs.easyeda.com/en/api/guide/cli.html | 国际版，命令名为 `easyeda-pro` |
| CLI for AI（英文） | https://prodocs.easyeda.com/storage/texts/api/guide/cli-for-ai.md | 同上，英文版 |
| 完整案例仓库 | https://github.com/easyeda/using-easyeda-cli-to-design-pcb-with-ai | 从工程创建到 Gerber/BOM/坐标导出与下单的复现步骤、排错表 |

## 4. API 与下载

| 资源 | 地址 |
| --- | --- |
| 扩展 API 参考（中文） | https://prodocs.easyeda.com/cn/api/reference/pro-api.html |
| `EDMT_ProjectFileFormat` 枚举 | https://prodocs.easyeda.com/cn/api/reference/pro-api.edmt_projectfileformat.html |
| 客户端下载（国内） | https://lceda.cn/page/download |
| 客户端下载（国际） | https://easyeda.com/page/download |

## 5. 本机环境备忘

- CLI 内置于**专业版桌面客户端**，需 4.1.70 及以上；在线版没有 CLI。
- 本机安装：`D:\LC_EDA\lceda-pro\lceda-pro.exe`（版本 **4.1.128.eafc08c8**，非默认目录）。
  - 已加入**用户 PATH**（2026-12-11；新开终端生效，系统 PATH 未改）。
  - 数据目录：`C:\Users\Ryan\Documents\LCEDA-Pro`；`APP_PROJECT_DIR` 为其中的 `projects`、`example-projects`。
- 命令名：中文客户端 `lceda-pro`，国际版 `easyeda-pro`；参数一致。
- 连通性自检：`lceda-pro doctor` → 期望 `connected: true`；失败先开客户端或 `lceda-pro open`。
- 字段查询：`lceda-pro doc format --class-name <T*>`（以已安装客户端输出为准，文档可能滞后）。
- 写盘前校验：`lceda-pro format validate --file <xxx.esch2>`。
- `.eprj3` 与编辑器**双向同步**：编辑器开着时不要并发写盘；工程路径用纯英文、无空格。
- GUI-only 步骤：导入 `.eext`、SPICE 仿真、PCB 3D 光追导出，CLI 不支持。
- PowerShell 不会捕获该程序 stdout：必须 `| Out-String` 或 `Start-Process -Wait -RedirectStandardOutput`。

## 6. 格式速记（详见格式文档，勿当权威）

- 源码文件每行一条记录：`{"type":"...","ticket":n,"id":"..."}||{载荷}|`
- 行尾必须是 `|` + **LF**（不是 CRLF）。
- 记录为**只追加日志**，同一 `id` 多行，由 `ticket` / `client` 判优。
- 单位：PCB 与尺寸为 mil；原理图坐标为 0.01 inch；`CANVAS.unit` 只能小写 `mm` / `mil`。
- 文档类型 20 种：`SCH_PAGE` `SCH` `PCB` `PANEL` `PANEL_LIB` `SYMBOL` `FOOTPRINT` `DEVICE` `BLOB` `INSTANCE` `CONFIG` `BOARD` `FONT` `VARIANT` `COMPONENT_GROUP` `COMPONENT_GROUP_DATA` `SIMULATION` `SIMULATION_SCH` `DOCHEAD` `EDIT_HEAD`
- `.esch2` 内含多段文档：`SYMBOL` → `FOOTPRINT` → `DEVICE` → `BLOB` → `SCH_PAGE`，每段以 `DOCHEAD` 开头。
