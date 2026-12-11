# LC Filter

基于嘉立创 EDA 专业版 CLI 的微带滤波器版图工具。

当前进度：**阶段一（手工 JSON 最小工程验证）已完成**。实测客户端版本为
JLCEDA Pro 4.1.128，验证记录见 [docs/dev/stage1-verification.md](docs/dev/stage1-verification.md)。

## 运行阶段一

1. 启动嘉立创 EDA 专业版客户端。
2. 在项目根目录运行：

   ```bash
   uv run python scripts/run_stage1.py
   ```

默认输出到 `build/stage1/`，包含可重新打开的 `.eprj3` 工程、`preview.png`、
`gerber.zip`、运行报告和每步 CLI JSON 日志。重复运行前请指定新的输出目录，
脚本不会覆盖已有工程。

CLI 默认位于 `D:\LC_EDA\lceda-pro\lceda-pro.exe`；其他安装位置可传 `--cli`。
输入样例见 [examples/layout.json](examples/layout.json)。

阶段二（正式 JSON 校验与转译层）和滤波器综合尚未实现。
