# 维护与仓库瘦身记录

本文件取代旧的 `maintenance_v102.md`，集中记录历史维护、2026-12-19 仓库瘦身、
现行入口映射和有效验证。早期 v1.0.2 的协议、数据库、预测算法和界面没有在本轮重写。

## 1. 2026-12-19 瘦身目标

- 当前交付只保留仍被源码、测试、启动器或发布构建使用的文件。
- 删除没有现行调用方的旧版本界面、协议试验、诊断实验和样例。
- 将仍有价值的历史说明合并进现行文档，避免同一事实维护多份。
- 精简依赖安装体积，同时把删除清单、替代入口和验证边界写清楚。
- 何轩越的 `docs/assets/publisher_acceptance_v102/` 原始截图保留；梁皓诚、何轩越
  原分报告的有效内容与新增李佳桐、王耀增章节最终合并进 `docs/final_acceptance_report.md`。

Git 历史仍保留旧文件以便追溯；瘦身减少当前工作树、后续检出和交付包的冗余。
本轮前后对比：受控路径约 135 → 94 个（净减 41 个，30%），其中 `docs/*.md`
20 → 8 个；Python 源码约 7,713 → 5,273 行（减少 2,440 行，32%），
Markdown 约 2,294 → 1,623 行（减少 671 行，29%）。统计包含新增的维护记录、
更名后的读取器测试以及原有 B 报告与截图。

## 2. 删除与合并映射

### 2.1 现行功能保持不变

下列唯一现行入口继续保留并由回归测试覆盖：

| 领域 | 现行入口 |
|---|---|
| 发布、实时订阅、分析 GUI | `publisher.gui`、`subscriber.gui`、`analysis.gui` |
| 命令行联调 | `publisher.cli`、`subscriber.cli`、`analysis.cli` |
| MQTT 公共协议与存储 | `common.protocol_v02`、`common.storage`、`common.data_reader` |
| 历史统计、相关性、预测与导出 | `analysis.v07_data`、`models.forecast_v07`、`analysis.v07_export` |
| 离线预测实验 | `analysis.v07_cli` |
| 本机/局域网 Broker 与联调 | `release_v10.processes`、`scripts.lan_v09`、`scripts.lan_probe_v09` |
| 构建、真实数据核验 | `scripts.build_release_v10`、`scripts.verify_lan_replay_v09`、`scripts.verify_storage` |

消息主题、四字段 JSON、SQLite 模式、去重语义、GUI 操作、预测公式和输出文件名均未改变。

### 2.2 删除的旧实现

| 已删除内容 | 删除原因 / 替代 |
|---|---|
| `analysis/gui_v073.py`、`analysis/v07_charts.py`、`common/gui_v04.py` | v0.7.3 老分析界面和旧绘图兼容层无现行调用；使用 `analysis.gui`，界面图表已由现行 QPainter 包实现 |
| `common/protocol.py` | 早期时间戳映射试验协议与现行 `protocol_v02` 冲突且不在发送/接收链路；只保留 v0.2 |
| `models/forecast.py`、`evaluation.py`、`visualization.py` | 旧版单文件实验脚本；现行 `forecast_v07.py` 已包含单步对照、评价与导出 |
| `models/forecast_v05/`、`models/forecast_v06/` | 独立历史残差/ACF 报告包，不属于现行 GUI/CLI；滚动单步基线仍由 `one_step_experiment` 复现 |
| `scripts/diagnose_gui_v07.py`、`smoke_analysis_v07.py` | 仅诊断已删除的旧界面；现行窗口专项为 `scripts.smoke_gui_v08` |
| `tests/test_protocol.py`、`test_diagnostics.py`、`test_forecast_v06.py` | 仅覆盖已删除旧模块；对应现行测试为 v0.2、`test_analysis_v07.py` 等 |
| `data/sample/mqtt_v03/`、`data/sample/*.json`、`v02_temperature.txt`、`data/processed/` | 历史接口/旧样例和空输出目录无调用；统一使用 `data/sample/release_v10/` |

删除旧诊断后，SciPy 在现行源码中不再被导入，因此从 `requirements.txt` 移除。
`tests/test_maintenance_v102.py` 仍测试当前读取器，已更名为 `tests/test_data_reader.py`。

### 2.3 文档合并

现行只保留一个技术文档入口集合：

| 旧文档 | 处理 |
|---|---|
| `analysis_v07.md`、`gui_v08.md`、`mqtt-protocol.md`、`mqtt_deployment.md`、`data_audit_v02.md` | 有效现行内容合并进 `architecture.md`、`interface_v02.md`、README 数据/预测章节或本文件；旧版本叙述删除 |
| `forecast_v05.md`、`forecast_v06.md` | 随对应独立代码包删除；可复现的滚动单步基线和现行预测口径保留在 README 与总体设计 |
| `gui_v04.md`、`gui_v041.md`、`UPDATE_v02.md`、`team_tasks_v02.md`、`contributing.md` | 已完成的历史阶段记录或重复协作说明，无现行操作依赖；关键变更记在本文件 |
| `maintenance_v102.md` | 由本文件取代，保留 v1.0.1 构建验收事实、v1.0.2 维护结果、安装器/文件清理和 A 范围实测摘要 |
| `requirements-v07.txt`、`config/config.example.json` | 更早已删除的无调用兼容别名/模板，不再恢复 |

现行文档为：根 README、`requirements.md`、`architecture.md`、`interface_v02.md`、
`environment_v102.md`、`lan_deployment_v09.md`、`release_v10.md`、本文件、
`final_acceptance_report.md`，以及两套界面截图目录。原梁皓诚、何轩越单角色 Markdown
报告已合并到总报告，不再单独维护；其原始提交仍在 Git 历史中。

## 3. 依赖与安装瘦身

`requirements.txt` 现在只声明：

| 包 | 用途 |
|---|---|
| paho-mqtt | MQTT 3.1.1 客户端 |
| PySide6-Essentials | 官方 Qt 精简分发，提供 QtCore/QtGui/QtWidgets |
| NumPy、pandas | 数值分析、预测与数据表 |
| Matplotlib | 历史/预测 CSV、PNG、Markdown 导出 |
| PyInstaller | Windows onedir 发布构建 |

此前安装完整 `PySide6` 元包会连带下载数百 MB 的 Addons、WebEngine、Pdf，
项目没有导入这些模块；改为 `PySide6-Essentials` 后导入语句仍为 `PySide6`，
业务代码与构建入口无需改写。SciPy、pyqtgraph、statsmodels、scikit-learn
均不再声明或安装。`setup.ps1`、`setup.sh` 的导入自检同步改为当前实际依赖。

2026-12-19 在同一镜像与版本下实测：旧清单下载的 PySide6 元包及 Addons、
WebEngine、Pdf、Essentials 约 257 MB，新清单只下载 Essentials 约 82 MB，
Qt 相关下载减少约 176 MB；再加上移除的 SciPy wheel 约 37 MB，大体积 wheel
下载合计减少约 212 MB。重建后的完整 `.venv` 在本机约 429 MB（含 pip、
setuptools、PyInstaller 及其他依赖），且 `pip list` 中没有完整 PySide6 元包、
Addons、WebEngine、Pdf 或 SciPy。版本更新的体积会随发行版变化，此数为本轮实测。

一键安装规则保持不变：已有可运行 `.venv` 直接复用且不调用 pip；已有系统包
可运行时创建不含 pip 的轻量 `.venv` 复用；只有缺少包时才在项目环境安装。
脚本从不下载或安装 Python，Mosquitto 仍需单独准备。

## 4. 安装、A 范围与发布维护

- 新增根 `install.bat`；重写 `scripts/setup.ps1` 与 `scripts/setup.sh`，
  支持现有 Python 3.10+、可选镜像、重建和 pip/导入自检。
- 删除旧配置模板、旧依赖别名及三个历史批处理包装；根目录只保留
  `install.bat`、`run_launcher_v10.bat`、`build_release_v10.bat`。
- `scripts/lan_v09.py start` 默认不再强制 Mosquitto `-v`，包级日志仅在
  显式 `--verbose` 时开启；真实认证、ACL 负向测试和日志注意事项记录在 LAN 指南。
- v1.0.1 的 Windows x64 / Python 3.11.6 / PyInstaller 6.22.3 构建与四 EXE
  启动/退出既有记录仍有效；新版 v1.0.2 EXE 仍需在最终机器重新构建和复测。

## 5. 本轮验证

- 清理后按 `requirements.txt` 重建干净的隔离虚拟环境，只安装
  PySide6-Essentials，无 Addons/WebEngine/Pdf/SciPy；`pip check` 无冲突，
  桌面/分析/发布构建导入自检通过。
- 离线回归：**75 项，74 通过、1 项在线 Broker 测试正常跳过、0 失败**。
  删除的 12 项均属于已移除旧模块的专属测试，现行测试未删减断言。
- Publisher、Subscriber、Analysis 三端真实 Qt 专项全部 PASS；
  Launcher、Publisher、Subscriber、Analysis 四个源码发布入口冒烟全部 PASS。
- 发布前置检查通过；构建暂存/私有文件隔离测试继续通过，打包白名单不再包含已删除文档。
- 授权 `data/raw` 三份文件读取为 8,222 个时间戳、24,666 条记录
  （有效 24,617、缺失 49）；现行协议编解码及 SQLite 入库逐条数量一致。
- A 范围实测使用官方 Mosquitto 2.1.4：认证探针 10/10、ACL 矩阵 14/14、
  启动器回环 Broker 6/6、真实数据有界 CLI 入库 100/100。测试密码、临时配置、
  下载包和测试 Broker 已清理，不在仓库或系统保留明文凭证。

真实课程多步预测指标、物理两主机/防火墙、完整 GUI 跨主机回放、无 Python 环境
下的新版 EXE 业务验收仍按 `requirements.md` 的未决项执行；离线或单机结果不替代
这些证据。公开仓库不包含课程原始数据、运行数据库、真实密码、EXE 或私人材料。
