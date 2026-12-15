# LC Filter

基于嘉立创 EDA 专业版 CLI 的微带滤波器版图工具。

当前进度：**阶段一、阶段二、阶段三已完成实机验证**。实测客户端版本为
JLCEDA Pro 4.1.128。阶段三已接入保存验收、PCB DRC、PNG/Gerber 导出、内容检查和失败阶段报告；
普通与 headless 模式均已实机跑通。阶段四已实现阶梯阻抗低通综合，可从指标综合到
`layout.json`；新增 v2 schema 与 SMD 端口焊盘，单线加入 Hammerstad 铜厚修正与
Kirschning–Jansen 色散。低通实机 DRC **0 违规通过**；全量 187 项 Python 测试与
16 项扩展 Node 测试通过。低通实现细节见
[docs/dev/stage4-implementation.md](docs/dev/stage4-implementation.md)。

阶段二输入格式见 [docs/layout-json.md](docs/layout-json.md)，模块与命令见
[docs/dev/stage2-implementation.md](docs/dev/stage2-implementation.md)，阶段三验收与 DRC 语义见
[docs/dev/stage3-implementation.md](docs/dev/stage3-implementation.md)。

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

## 阶梯阻抗低通综合

只支持阶梯阻抗低通。综合并写出 `layout.json` 与报告：

```bash
uv run python -m lc_filter.synth lowpass \
  --cutoff-hz 2e9 --er 4.4 --height-mm 0.8 \
  --order 3 --ripple-db 0.1 \
  --z-high 100 --z-low 25 \
  --output build/stage4/lpf-layout.json \
  --report build/stage4/lpf-report.json
```

`--thickness-mm 0.035`（1 oz 铜）是默认值；传 `0` 退回零厚度模型。
`python -m lc_filter.synth --help` 只列出 `lowpass` 子命令。
生成的 `layout.json` 可继续走下面的 `lc_filter.eda render` 链路。

## 运行阶段二/三完整链路

启动嘉立创 EDA 专业版客户端后，`render` 会依次完成创建、保存、重开读回、DRC、PNG/Gerber 导出和内容检查：

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage3
```

默认 DRC 违规会完整记录并明确提示，但不阻断工程与产物生成。若要求 DRC 必须通过：

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage3-required --require-drc
```

无人值守可使用 `--headless`；它隐藏本次重开的窗口，但仍要求客户端/bridge 正在运行：

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage3-headless --headless
```

输出包含工程、`preview.png`、`gerber.zip`、`drc.json`、`report.json` 和 `logs/`。输出目录必须为新目录或空目录，不会覆盖同名文件。DRC 通过不代表射频性能达标。

## 阶段二基础命令

项目命令入口 `lc-filter` 已接通。仅校验输入：

```bash
uv run lc-filter validate examples/layout.json
```

阶段二 Python CLI 的统一入口为：

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage2
```

仅校验输入并输出转译计划、不调用客户端：

```bash
uv run python -m lc_filter.eda render examples/layout.json --dry-run --preview-plan build/preview-plan.json
```

自动化测试：

```bash
uv run pytest
```

阶段二输入样例见 [examples/layout.json](examples/layout.json)。格式使用 `schema_version=1`、`units=mm`，
只支持板框、实心铜皮、独立通孔和丝印；不支持端口焊盘、器件或盲埋孔。输入文件最大 5 MiB，
单多边形最多 1000 顶点、总顶点最多 10000，正尺寸最小 0.001 mm，并限制铜皮/通孔/文本/网络数量；
非 UTF-8 输入返回 JSON 错误，mil 转换后的坍缩/零尺寸及孔径不小于外径也会被拒绝。

阶段二当时验证状态：`uv run pytest` **56 项全部通过**；`--dry-run --preview-plan` 已验证可输出转译计划。阶段三最终回归为 **71 项全部通过**，`uv build` 成功且 wheel 包含 Schema 与全部 JS 模板。
实机使用 JLCEDA Pro `4.1.128.eafc08c8` 运行成功，CLI 返回 `ok:true`：

```bash
uv run python -m lc_filter.eda render examples/layout.json --output build/stage2-live7
```

最终成功工程为 `build/stage2-live7/lc-stage2-two-layer/lc-filter-20261211-152342-612589.eprj3`，
报告和日志位于 `build/stage2-live7/report.json` 与 `build/stage2-live7/logs/`。重新打开读回为板框 1、铜皮 3、
独立通孔 2、焊盘 0、丝印 2；层、网络、通孔尺寸、板框线宽及文本字号/线宽/旋转均正确，L 形凹铜皮已实机成功。
实心 Fill 的轮廓线宽读回固定为 0.2 mil 且无图形效果，因此不核对该属性。此前 live5/live6 的转译计划完全一致。
正常 render 的 `--output` 必须是新目录或空目录；失败运行只清理本次创建的工程，验证失败先关 session 再删除，
部分复制失败也会清理部分工程，并保留诊断 logs/report。输入限制与完整结果见
[阶段二实现说明](docs/dev/stage2-implementation.md)。上一节的低通综合命令生成同样格式的
`layout.json`，可直接用本节命令校验与渲染。
