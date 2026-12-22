# IoT Environmental Monitoring

**基于 MQTT 的区域环境监测、历史分析与温度预测系统**

2026—2027 学年第一学期《物联网应用概论》课程项目  
课程题目：某区域温度/湿度/气压数据发布订阅及分析处理系统

![Version](https://img.shields.io/badge/source-v1.0.2-167D86)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![MQTT](https://img.shields.io/badge/MQTT-3.1.1-660066)
![Qt](https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white)
![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57?logo=sqlite&logoColor=white)

> **版本状态（2026-12-07）**：v1.0.2 为源码维护版本，以已通过 Windows 构建及四个 EXE
> 启动/退出专项测试的 v1.0.1 为基线。源码版曾完成 24,666 条课程观测的本机回放与存储数量核验。
> v1.0.2 不改变预测算法、消息协议、数据库模式及现行三端界面。
> 新版 EXE 尚待重新构建、完整业务回归、无 Python 环境与局域网跨主机验收。
>
> **仓库瘦身（2026-12-19）**：现行功能、协议、数据库和算法未变；删除无调用方的
> 旧分析界面、旧协议试验、v0.5/v0.6 独立诊断、历史样例与旧文档，并将 Qt 精简为
> PySide6-Essentials。完整删除/合并映射及验证见 [维护与瘦身记录](docs/maintenance.md)。

[快速开始](#快速开始) · [系统架构](#系统架构) · [实验](#数据分析与预测) ·
[打包](#windows-可执行程序) · [验收](#测试与验收) · [文档](#技术文档)

## 项目概述

以课程历史环境观测模拟传感器数据发布，构建四个独立逻辑终端。
支持温度、相对湿度及气压的 MQTT 通信、实时曲线、SQLite 持久化、
历史查询、描述统计、参数相关性分析、温度时间序列预测及结果导出。

| 模块 | 实现功能 |
|---|---|
| [Publisher](publisher/README.md) | 文件读取、预览、QoS 1 发布确认、暂停/恢复/停止 |
| [Broker](broker/README.md) | Mosquitto 消息转发；本机测试配置及局域网认证工具 |
| [Subscriber](subscriber/README.md) | 独立订阅、最近观测、三参数交互曲线及日志 |
| [Analysis](analysis/README.md) | 独立订阅、SQLite、日期筛选、统计与相关性、预测和导出 |
| [Forecast](models/README.md) | 单步比较、24 小时递归预测、残差诊断及经验区间 |

统一启动器管理本机 Broker 和三个独立客户端进程，提供非秘密配置、
环境检查及运行日志。客户端仍需分别建立 MQTT 连接。

## 快速开始

### 一键安装并启动源码版

项目使用电脑上已有的 64 位 Python 3.10 或更新版本；官方 Windows 构建验收环境为
Python 3.11.6，当前整理版本也已在 Python 3.12.8 上通过测试。安装器只使用已有
Python，不会下载、安装、升级或卸载 Python，也不会调用系统安装器、winget，
或修改系统 PATH、注册表和环境变量。Broker 主机另需 Eclipse Mosquitto 2.x；
安装脚本只检测并提示，不自动安装该独立服务。

Windows 首次使用可双击仓库根目录的 `install.bat`，按以下顺序复用环境：

1. 项目已有 `.venv` 且能导入桌面运行所需的 paho-mqtt、PySide6-Essentials、NumPy、pandas、
   Matplotlib 时，直接判定为可运行；不调用 pip，不访问包索引，也不改动任何包。
2. 项目没有 `.venv` 时检查电脑上已有的 Python。只要某个解释器已经带有上述可运行
   依赖，就用它创建轻量的 `.venv`（`--system-site-packages --without-pip`）
   以复用已安装的包，不下载或安装任何包，也不复制一份新的 Python。
3. 没有可运行包时，才从电脑上已有的兼容 Python 中选一个创建项目 `.venv`，
   升级其中的 pip，按 `requirements.txt` 联网安装缺失包，并执行 `pip check`
   和导入自检。电脑上没有兼容 Python 时会明确报错并退出，绝不自动安装 Python。

环境就绪后双击 `run_launcher_v10.bat` 即可启动统一启动器；以后运行不需要重新安装。

也可在 PowerShell 中显式运行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

常用选项：`-Python <已有python.exe>` 指定优先检查的现有解释器；
`-Recreate` 删除并重建项目 `.venv`（只重装 Python 包，仍不会安装 Python）；
`-SkipPipUpgrade` 跳过 pip 自升级；`-IndexUrl <地址>` 在确实需要联网安装时
指定 PyPI 镜像，例如：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1 -IndexUrl https://pypi.tuna.tsinghua.edu.cn/simple
```

Linux/macOS 可在仓库根目录执行 `sh scripts/setup.sh`，采用同样的“已有可运行
环境直接复用、缺少包才安装”策略，并支持 `--recreate`、`--index-url` 和
`--skip-pip-upgrade`。唯一需要联网下载的是第 3 种情况下缺失的第三方 Python 包；
Mosquitto 与无 Python 环境的分发方式分别见下文。

根目录只保留三个批处理入口：`install.bat` 安装/复用环境、
`run_launcher_v10.bat` 启动现行程序、`build_release_v10.bat` 供维护者打包。
旧分析界面、旧协议模块与 v0.5/v0.6 独立诊断已在 2026-12-19 瘦身中删除；
现行预测与分析入口保持为 `analysis.gui`、`analysis.v07_cli`、
`models.forecast_v07`，映射记录见 [维护与瘦身记录](docs/maintenance.md)。

手动安装方式如下，Windows CMD 在仓库根目录执行：

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m pip check
python -m release_v10.entry
```

手动安装可不激活虚拟环境，直接使用 `.venv\Scripts\python.exe` 执行后续命令。

1. 在启动器中保留 `127.0.0.1:1883`，如已有 Broker 则检查 TCP 而不重复启动。
2. 首次测试可将工作目录设为未使用过的 `runtime/demo_v10`（若已存在测试数据库则改用新目录），数据目录设为 `data/sample/release_v10`，保存配置。
3. 启动本机 Broker（若未运行），打开三个客户端。
4. 先连接订阅端和分析端、等待订阅确认，再连接发布端、选择数据文件目录并回放。
5. 回放后查询分析端数据库：合成样例预期 18 条，其中有效 16 条、缺失 2 条。
6. 先正常关闭客户端，再停止由启动器创建的 Broker。

正式课程数据应放在 `data/raw/`（三份 TXT 文件）。使用工作目录 `.` 对应原有
`runtime/observations.db`；测试应选择新的独立工作目录，防止已有记录掩盖本次传输问题。
合成样例不用于课程预测实验。切换目录前关闭已打开的客户端。

### 独立运行

可不使用启动器，在不同 CMD 终端运行：

```cmd
mosquitto -c broker/mosquitto.local.conf -v
```

```cmd
python -m subscriber.gui
```

```cmd
python -m analysis.gui
```

```cmd
python -m publisher.gui
```

Mosquitto 未加入 PATH 时使用实际安装路径。直接运行三个 GUI 不自动加载启动器配置，
需要在界面内填写 Broker 参数。分析端可在离线状态查询已有数据库。
[操作与构建指南](docs/release_v10.md) 提供详细步骤和故障处理。

## 系统架构

```mermaid
flowchart LR
    D["Historical TXT"] --> P["Publisher"]
    P -->|"MQTT / QoS 1"| B["Mosquitto"]
    B --> S["Subscriber"]
    B --> A["Analysis"]
    A --> DB[("SQLite")]
    DB --> H["Statistics / correlation"]
    DB --> F["Temperature forecast"]
    H --> O["Tables / charts / exports"]
    F --> O
    L["Launcher"] -.-> P
    L -.-> S
    L -.-> A
    L -.-> B
```

两个订阅者独立连接 Broker，不通过实时订阅端转发。消息主题和单位：

| Topic | Unit |
|---|---|
| `iot/environment/temperature` | °C |
| `iot/environment/humidity` | % RH |
| `iot/environment/pressure` | hPa |

MQTT 3.1.1，QoS 1，`retain=false`，订阅过滤器 `iot/environment/#`。
现行应用层 JSON（合成示例）：

```json
{"metric":"temperature","observed_at":"2014-02-13T00:00:00","value":2.0,"quality_flag":"valid"}
```

缺失使用 `null` 和 `missing`。观测时间不自行赋予时区，接收时间按 UTC 记录。
SQLite 以 `(metric, observed_at)` 为唯一键，首次写入优先。PUBACK 表示 Broker
确认而非数据库确认；在线 QoS 1 不保证断线期间数据补齐。
详见 [现行公共接口](docs/interface_v02.md) 和 [总体设计](docs/architecture.md)。

## 数据分析与预测

课程数据的审计范围：2014-02-13 00:00 至 2014-06-08 23:50，
8,222 个不同时间戳，共 24,666 条参数记录，其中有效 24,617、缺失 49。
以下统计是项目既有审计基线；原独立审计文档已合并到本节，授权数据核验方法为
`python -m scripts.audit_v02`，真实指标须从授权本地文件重新导出。

| Parameter | Records | Valid | Missing | Mean |
|---|---:|---:|---:|---:|
| Temperature (°C) | 8222 | 8207 | 15 | 9.0612 |
| Humidity (% RH) | 8222 | 8207 | 15 | 71.1579 |
| Pressure (hPa) | 8222 | 8203 | 19 | 1013.64 |

完整案例 Pearson 相关性（N=8203）：温度—湿度 −0.5328，温度—气压 0.0854，
湿度—气压 −0.2748。未控制季节趋势或日周期，相关性不代表因果关系。

### 滚动单小时预测

v0.5 既有回顾性实验，测试期为 2014-05-24 至 2014-06-08，共 384 个有效评价点。

| Model | MAE (°C) | RMSE (°C) |
|---|---:|---:|
| Persistence | 0.8047 | 1.0422 |
| SeasonalNaive_24h | 2.1966 | 2.7209 |
| LinearAR | 0.5175 | 0.6558 |

数值引用既有项目实验记录，可由 `models.forecast_v07.one_step_experiment` 复现；
单小时滚动结果不能视为固定起点 24 小时预测精度，独立 v0.5 诊断包已删除。

### 固定起点 24 小时预测

v0.7 使用温度小时均值。候选模型为 LinearAR、RidgeAR、RidgeARClock；
Persistence 与 SeasonalNaive_24h 为比较基准。验证起点为 2014-05-03，
校准起点为 2014-05-17，测试起点为 2014-05-24，测试结束（不含）为 2014-06-09。
候选模型按验证 MAE 选型，随后用测试前的训练与验证数据重拟合，在校准期估计经验区间，
测试期参数保持冻结。每个每日预测起点使用此前连续 48 个有效小时，
不把当日真实温度输入递归过程。模型在共同有效评价点比较。

真实课程数据的多步评价结果、选中模型及区间覆盖率，以实际导出报告为准。
测试期曾在早期实验中使用，因此属于回顾性评价；经验区间不构成长期覆盖保证。
“未来24小时”指最后观测小时后的24小时，并非当前天气预报。

```cmd
python -m scripts.audit_v02
python -m analysis.v07_cli --db runtime/observations.db
```

GUI 导出 `results/analysis_v08/`，离线 CLI 导出 `results/analysis_v07/`。
模型、默认分界、区间方法及输出边界统一记录在 [总体设计](docs/architecture.md)；
早期独立分析设计与 v0.5/v0.6 诊断文档已合并或随对应代码删除。

## Windows 可执行程序

v1.0.1 已在 Windows x64、Python 3.11.6、PyInstaller 6.22.3 环境成功构建并发布；
四个 EXE 启动/退出专项测试据项目验收反馈均通过。
v1.0.2 修改源码后须重新构建并复测，不能直接将旧 EXE 标记为新版。

```cmd
python -m scripts.build_release_v10 --check
python -m scripts.build_release_v10
python -m scripts.smoke_release_v10
```

构建目录为 `dist/IoT-Environmental-Monitoring-v1.0/`，包含 `Launcher.exe`、
`Publisher.exe`、`Subscriber.exe`、`Analysis.exe` 和共享 `_internal/`。
复制时保留整个目录；已有发布目录会被保护，不会自动覆盖。
如果需重构建，先关闭其中的程序，将旧目录整体另存保留。
构建产物不含真实课程数据、运行数据库或密码。Mosquitto 需独立安装。
构建暂存与故障恢复见 [发布手册](docs/release_v10.md)。

## 测试与验收

默认离线测试不连接 Broker：

```cmd
python -m unittest discover -s tests -v
python -X faulthandler -u -m scripts.smoke_gui_v08
python -m scripts.smoke_release_v10 --source
```

GUI 专项测试使用临时数据；需在 Windows 实机运行。真实回放结束并关闭分析端后，
对**独立测试数据库**执行以下逐条核验（路径按实际工作目录调整）：

```cmd
python -m scripts.verify_lan_replay_v09 --db runtime/demo_v10/runtime/observations.db --data data/sample/release_v10
```

| 证据 | 状态 |
|---|---|
| v0.8 源码版三端 GUI、完整本机回放及存储数量 | 已完成 |
| v1.0.1 Windows EXE 构建与启动/退出专项测试 | 已完成 |
| v1.0.2 源码回归与仓库瘦身 | 见 [维护与瘦身记录](docs/maintenance.md) |
| v1.0.2 Windows EXE 重新构建及完整业务验收 | 待完成 |
| 无 Python 环境运行、物理跨主机/防火墙与完整 GUI 回放 | 待完成 |

局域网部署使用 [v0.9 认证部署指南](docs/lan_deployment_v09.md)，默认 TCP 1884、
指定 RFC1918 地址、角色 ACL；当前未使用 TLS，只适用于可信测试局域网，
不将匿名或明文认证 Broker 暴露至公网。完整验收追踪见 [需求与验收](docs/requirements.md)。

## 仓库结构与团队协作

```text
broker/       Mosquitto 本机配置
publisher/    发布 CLI / GUI
subscriber/   订阅 CLI / GUI
analysis/     SQLite 查询、统计、预测、导出
common/       公共协议、存储、数据读取、GUI 与运行层
models/       现行温度预测模型
release_v10/  启动器、配置与课程交付模板
assets/       软件图标
config/       配置示例及版本说明
data/sample/  合成测试数据
scripts/      安装、部署、构建与验收
tests/        自动回归测试
docs/         现行技术文档、ABCD 合并报告与界面截图
```

| 角色 | 长期分支 | 任务 |
|---|---|---|
| A 组长 | `feature/broker` | Broker、部署、认证、集成 |
| B 发布端 | `feature/publisher` | 解析、发布与回放控制 |
| C 订阅端 | `feature/subscriber` | 独立订阅、实时显示、重连 |
| D 分析端 | `feature/analysis` | 存储、统计、相关性、预测 |

`main` 为交付基线，`develop` 为集成分支。阶段性功能分支通过 PR 合并，
保留 Git 提交历史；不强制推送，不覆盖组员未合并工作。课程个人信息及贡献说明
在私有交付材料填写，不上传公开仓库。配置文件见 [配置说明](config/README.md)，
协作文档已合并到本节的团队约定与维护记录。

## 技术文档

| 文档 | 内容 |
|---|---|
| [需求与验收](docs/requirements.md) | 需求、约束、验收证据及剩余工作 |
| [总体设计](docs/architecture.md) | 四终端架构、消息、数据库、GUI、现行分析与发布 |
| [公共接口](docs/interface_v02.md) | 现行业务协议与数据文件规则 |
| [局域网部署与 A 验收记录](docs/lan_deployment_v09.md) | 账号、ACL、探针、实测边界与联调 |
| [发布与操作](docs/release_v10.md) | Windows 构建、启动器、恢复、验收 |
| [环境与依赖](docs/environment_v102.md) | 一键安装、精简依赖、构建环境复现 |
| [维护与瘦身记录](docs/maintenance.md) | 历史文件删除/合并映射、验证结果及未决事项 |
| [ABCD 验收与个人总结报告](docs/final_acceptance_report.md) | 四角色实现说明、实际验收、个人总结与 21 张截图索引 |

公开仓库不包含课程原始数据、运行数据库、实验明细、认证凭据或个人提交材料。
软件源代码公开可见不等同于授权任意再分发；课程交付时还应遵守第三方运行依赖许可。
