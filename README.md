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
| [Subscriber](subscriber/README.md) | 独立订阅、最近观测、三参数交互曲线及日志；可选零依赖 Web 仪表盘 |
| [Analysis](analysis/README.md) | 独立订阅、SQLite、日期筛选、统计与相关性、预测和导出 |
| [Forecast](models/README.md) | 单步比较、24 小时递归预测、残差诊断及经验区间 |

统一启动器管理本机 Broker 和三个独立客户端进程，提供非秘密配置、
环境检查及运行日志。客户端仍需分别建立 MQTT 连接。

## 快速开始

### 从源码运行

Windows CMD，在仓库根目录执行。需要 Python 3.11、Git，
Broker 主机另需安装 Eclipse Mosquitto 2.x。已有可用虚拟环境不必重建。

```cmd
git clone https://github.com/wyz-water/IoT-Environmental-Monitoring.git
cd IoT-Environmental-Monitoring
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m pip check
python -m release_v10.entry
```

也可双击 `run_launcher_v10.bat`。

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

### Web 仪表盘（可选）

订阅端另有零第三方依赖的 Web 仪表盘，适合未安装 PySide6 的机器或浏览器投屏演示。
它直接订阅 `iot/environment/#`，可与桌面端同时运行：

```cmd
rem 演示模式：内置 Broker + 合成数据，无需 Mosquitto
python -m subscriber.webapp --demo

rem 连接本机 Mosquitto
python -m subscriber.webapp --broker 127.0.0.1 --broker-port 1883

rem 回放本地历史数据（目录需含 temperature/humidity/pressure.txt）
python -m subscriber.webapp --demo --sim replay --speed 900 --data-dir data\raw
```

默认访问 <http://127.0.0.1:8788>。演示模式会在页面顶部标注模拟数据；真实模式下不会自动启用
模拟发布器。局域网演示可加 `--http-host 0.0.0.0`，但页面没有登录鉴权，不应暴露到公网。

![Web 仪表盘](docs/screenshots/subscriber-web.png)

缺失值按协议显示为“缺失”，不绘制为零：

![缺失值显示](docs/screenshots/subscriber-web-missing.png)

详细参数、HTTP 接口与测试说明见 [`subscriber/webapp/README.md`](subscriber/webapp/README.md)。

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

两个订阅者独立连接 Broker，不通过实时订阅端转发。订阅端除 PySide6 桌面界面外，还提供可选的
零依赖 Web 仪表盘，同样直接订阅 Broker。消息主题和单位：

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

课程数据的既有审计范围：2014-02-13 00:00 至 2014-06-08 23:50，
8,222 个不同时间戳，共 24,666 条参数记录。以下统计来自
[原始数据审计报告](docs/data_audit_v02.md)，不是本次维护重新计算的实测结果。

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

数值引用既有项目实验记录；单小时滚动结果不能视为固定起点 24 小时预测精度。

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
详细方法见 [分析集成设计](docs/analysis_v07.md)。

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

Web 仪表盘测试不依赖 paho-mqtt 与 PySide6：

```cmd
python -m unittest discover -s tests -p "test_subscriber_webapp_*.py" -v
```

| 证据 | 状态 |
|---|---|
| v0.8 源码版三端 GUI、完整本机回放及存储数量 | 已完成 |
| v1.0.1 Windows EXE 构建与启动/退出专项测试 | 已完成 |
| v1.0.2 源码回归 | 见 [维护记录](docs/maintenance_v102.md) |
| 订阅端 Web 仪表盘协议、缺失值与演示链路 | 37 项测试通过；本地演示已验证 |
| v1.0.2 Windows EXE 重新构建及完整业务验收 | 待完成 |
| 无 Python 环境运行、局域网认证与跨主机回放 | 待完成 |

局域网部署使用 [v0.9 认证部署指南](docs/lan_deployment_v09.md)，默认 TCP 1884、
指定 RFC1918 地址、角色 ACL；当前未使用 TLS，只适用于可信测试局域网，
不将匿名或明文认证 Broker 暴露至公网。完整验收追踪见 [需求与验收](docs/requirements.md)。

## 仓库结构与团队协作

```text
broker/       Mosquitto 本机配置
publisher/    发布 CLI / GUI
subscriber/   订阅 CLI / GUI；webapp/ 为可选 Web 仪表盘
analysis/     SQLite 查询、统计、预测、导出
common/       公共协议、存储、数据读取、GUI 与运行层
models/       预测模型及历次实验
release_v10/  启动器、配置与课程交付模板
assets/       软件图标
config/       配置示例及版本说明
data/sample/  合成测试数据
scripts/      部署、构建、诊断与验收
tests/        自动回归测试
docs/         技术与开发文档
```

| 角色 | 长期分支 | 任务 |
|---|---|---|
| A 组长 | `feature/broker` | Broker、部署、认证、集成 |
| B 发布端 | `feature/publisher` | 解析、发布与回放控制 |
| C 订阅端 | `feature/subscriber` | 独立订阅、实时显示、重连；可选 Web 仪表盘 |
| D 分析端 | `feature/analysis` | 存储、统计、相关性、预测 |

`main` 为交付基线，`develop` 为集成分支。阶段性功能分支通过 PR 合并，
保留 Git 提交历史；不强制推送，不覆盖组员未合并工作。课程个人信息及贡献说明
在私有交付材料填写，不上传公开仓库。[协作规范](docs/contributing.md) · [配置文件说明](config/README.md)

## 技术文档

| 文档 | 内容 |
|---|---|
| [需求与验收](docs/requirements.md) | 需求、约束、验收证据及剩余工作 |
| [总体设计](docs/architecture.md) | 四终端架构、消息、数据库、分析与发布 |
| [公共接口](docs/interface_v02.md) | 现行业务协议与数据文件规则 |
| [数据审计](docs/data_audit_v02.md) | 课程数据既有审计统计 |
| [预测诊断](docs/forecast_v06.md) · [分析设计](docs/analysis_v07.md) | 历史实验和现行分析算法 |
| [GUI 设计](docs/gui_v08.md) · [局域网](docs/lan_deployment_v09.md) | 运行机制、部署工具与安全边界 |
| [发布与操作](docs/release_v10.md) | Windows 构建、启动器、恢复、验收 |
| [依赖复现](docs/environment_v102.md) | 记录实际构建环境及依赖快照 |
| [维护记录](docs/maintenance_v102.md) | 本次改动、验证范围及未决事项 |

公开仓库不包含课程原始数据、运行数据库、实验明细、认证凭据或个人提交材料。
软件源代码公开可见不等同于授权任意再分发；课程交付时还应遵守第三方运行依赖许可。
