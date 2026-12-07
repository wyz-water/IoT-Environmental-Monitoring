# IoT Environmental Monitoring

**基于 MQTT 的区域环境监测与时间序列预测系统**

> 2026—2027 学年第一学期《物联网应用概论》课程项目  
> 课程题目：某区域温度/湿度/气压数据发布订阅及分析处理系统  
> 当前开发阶段：v0.8 三端交互界面与稳定性优化（待 Windows 集成验收）。v0.7.3 历史分析与预测功能已集成至 develop，分析端实机启动及历史统计已验证。

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![MQTT](https://img.shields.io/badge/MQTT-3.1.1-660066)
![Qt](https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white)
![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57?logo=sqlite&logoColor=white)

[架构](#系统架构) · [运行](#快速开始) · [实验](#数据分析与预测) · [测试](#测试与验收) · [协作](#团队协作)

## 项目概述

以课程历史环境数据模拟传感器发布过程，构建发布端、MQTT Broker、实时订阅端、
历史分析端四个独立逻辑终端。系统提供温度、相对湿度和气压监测、SQLite 持久化、
描述性统计、参数相关性及温度时间序列预测。

| 模块 | 功能 |
|---|---|
| Publisher | 数据文件解析、预览、回放控制、QoS 1 确认 |
| Mosquitto Broker | MQTT 消息代理、主题订阅及转发 |
| Subscriber | 独立订阅、最新观测值、实时曲线、日志 |
| Analysis | 独立订阅、本地数据库、历史查询、统计、相关性、预测 |
| Forecast | 训练/验证/校准/测试、单步及24小时预测、残差与区间评价 |

v0.8 增加统一三端布局、数据概览、日期日历、曲线缩放/平移/悬停及后台任务管理。
新增界面及运行机制需在目标机完成回归验收。原 v0.7.3 分析界面可独立回退运行。

## 系统架构

```mermaid
flowchart LR
    D["Historical observations"] --> P["Publisher GUI"]
    P -->|"MQTT QoS 1"| B["Mosquitto Broker"]
    B --> S["Subscriber GUI"]
    B --> A["Analysis GUI"]
    A --> DB[("SQLite")]
    DB --> H["Historical queries & correlation"]
    DB --> F["Temperature forecast"]
    H --> O["Tables / charts / exports"]
    F --> O
```

两个订阅客户端相互独立，不通过实时监测端转发。分析端离线可读取已有数据库。

| Topic | 单位 |
|---|---|
| `iot/environment/temperature` | °C |
| `iot/environment/humidity` | % RH |
| `iot/environment/pressure` | hPa |

使用 MQTT 3.1.1、QoS 1、`retain=false`，订阅过滤器 `iot/environment/#`。
UTF-8 JSON 消息示例（合成数据）：

```json
{"metric":"temperature","observed_at":"2014-01-01T00:00:00","value":2.0,"quality_flag":"valid"}
```

缺失值使用 `null` 和 `missing`，不填零。源观测时间时区未知；接收时间以 UTC 记录。
数据库唯一约束为 `(metric, observed_at)`，保留首次写入。Broker 的 PUBACK
不等同于数据库写入确认；断线期间不保证补齐全部历史消息。

## 技术栈与目录

Python 3.11、Mosquitto、Paho MQTT、PySide6、SQLite、NumPy、Pandas、
Matplotlib、SciPy。v0.8 界面图表采用 Qt QWidget/QPainter；Matplotlib
用于导出，保留 PyQtGraph 与旧版运行兼容。依赖见 `requirements.txt`。

```text
broker/       # MQTT 服务配置
publisher/    # 发布 CLI / GUI
subscriber/   # 实时监测 CLI / GUI
analysis/     # SQLite、历史分析 CLI / GUI
common/       # 协议、数据解析、存储、公共 GUI 和运行层
models/       # v0.5–v0.7 预测算法与诊断
data/sample/  # 合成测试数据
docs/         # 需求、设计、实验、部署与开发文档
tests/        # 自动回归测试
scripts/      # 部署、数据核验、GUI 诊断
runtime/      # 本地数据库与日志（不公开）
results/      # 实验输出（不公开）
```

## 快速开始

以下为 Windows CMD 示例。先安装 Python 3.11、Git、Mosquitto。

```cmd
git clone https://github.com/wyz-water/IoT-Environmental-Monitoring.git
cd IoT-Environmental-Monitoring
git switch develop
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m pip check
```

运行 v0.8 候选版需在包含 v0.8 源码的分支；合并前使用该功能分支。
已有虚拟环境无需重建。课程授权数据放入 `data/raw/`，包含
`temperature.txt`、`humidity.txt`、`pressure.txt`。

在四个独立终端中运行下列命令；三个 Python 终端需激活虚拟环境。

```cmd
mosquitto -c broker/mosquitto.local.conf -v
```

若未加入 PATH，使用实际安装路径，例如 `"D:\Mosquitto\mosquitto.exe"`。
本机配置使用 `127.0.0.1:1883`。已有 Broker 服务占用端口时，勿重复启动。
局域网部署使用相应认证、监听及防火墙配置，不将匿名 Broker 暴露到公网。

```cmd
python -m subscriber.gui
```

```cmd
python -m analysis.gui
```

```cmd
python -m publisher.gui
```

先连接两个订阅端、确认订阅就绪，再连接发布端并选择数据目录回放。
离线历史分析无需启动 Broker 或重复回放。旧版分析回退：

```cmd
python -m analysis.gui_v073
```

## 数据分析与预测

课程数据既有审计范围：2014-02-13 00:00 至 2014-06-08 23:50，
共 8,222 个不同时间戳、24,666 条参数记录。

| Parameter | Records | Valid | Missing | Mean |
|---|---:|---:|---:|---:|
| Temperature (°C) | 8222 | 8207 | 15 | 9.0612 |
| Humidity (% RH) | 8222 | 8207 | 15 | 71.1579 |
| Pressure (hPa) | 8222 | 8203 | 19 | 1013.6381 |

完整案例 Pearson 相关性（N=8203）：温度—湿度 -0.5328，
温度—气压 0.0854，湿度—气压 -0.2748。未控制日周期与季节性，不推断因果。

v0.5 已完成的滚动单步实验（2014-05-24 至 2014-06-08，N=384）：

| Model | MAE (°C) | RMSE (°C) |
|---|---:|---:|
| Persistence | 0.8047 | 1.0422 |
| SeasonalNaive_24h | 2.1966 | 2.7209 |
| LinearAR | 0.5175 | 0.6558 |

v0.7 增加固定起点24小时递归预测、独立验证与校准期、OLS/Ridge/日内周期候选模型，
与滚动单步结果分开评价。测试期此前已被观察，因此属于回顾性评价。
真实数据的24小时结果以实际运行报告为准，不预先宣称模型胜过基准。

```cmd
python -m scripts.audit_v02
python -m analysis.v07_cli
```

预测任务使用 SQLite 小时均值，默认分界日期：
验证 2014-05-03，校准 2014-05-17，测试 2014-05-24，测试结束（不含）2014-06-09。
模型选型仅用验证期；区间以校准期误差估计，不能保证长期覆盖。
未来预测指数据库最后观测小时后的24小时，不是当前天气预报。
v0.8 GUI 导出位于 `results/analysis_v08/`，旧 CLI 结果仍在 `results/analysis_v07/`。
详见 [v0.7 分析设计](docs/analysis_v07.md)。

## 测试与验收

```cmd
python -m unittest discover -s tests -p test_analysis_v07.py -v
python -m unittest discover -s tests -p test_gui_v08_core.py -v
python -X faulthandler -u -m scripts.smoke_gui_v08
```

GUI 专项测试使用临时合成数据，各客户端进程独立运行，不接触课程数据库。
需要核验三个窗口正常显示、交互、后台任务及退出，报告保存在 `runtime/gui_smoke_v08.txt`。
正式数据库核验：

```cmd
python -m scripts.verify_storage --expect 24666
```

| 阶段 | 当前证据 |
|---|---|
| v0.3 基础链路 | 本机完整发布确认与数据库24,666条核验 |
| v0.4.1 三端 GUI | 本机完整回放、实时曲线、基础历史统计 |
| v0.5–v0.6 预测诊断 | 本地实验输出已生成 |
| v0.7.3 分析集成 | 14项开发测试通过，Windows 启动及历史统计验证 |
| v0.8 三端升级 | 候选开发版本；目标机完整 GUI、在线链路及退出待验收 |
| v0.9 跨主机部署 | 待验收 |
| v1.0 打包与交付 | 待完成 |

## 团队协作

| 角色 | 分支 | 职责 |
|---|---|---|
| A 组长 | `feature/broker` | Broker、认证、局域网、公共接口、集成 |
| B 发布端 | `feature/publisher` | 文件解析、回放、发布控制 |
| C 订阅端 | `feature/subscriber` | 独立订阅、实时曲线、重连 |
| D 分析端 | `feature/analysis` | 存储、查询、相关性、预测与评价 |

日常功能分支通过 PR 进入 `develop`，稳定验收后发布到 `main`。
跨模块 v0.8 候选版使用协调后的 `feature/gui-v08` 集成分支。
开发前同步 `develop`；避免强推共享分支、提交未授权数据或覆盖组员未合并工作。

## 技术文档

- [课程需求](docs/requirements.md) · [总体架构](docs/architecture.md)
- [MQTT 协议](docs/mqtt-protocol.md) · [公共接口](docs/interface_v02.md) · [部署](docs/mqtt_deployment.md)
- [数据审计](docs/data_audit_v02.md) · [预测诊断 v0.6](docs/forecast_v06.md)
- [分析集成 v0.7](docs/analysis_v07.md) · [三端界面 v0.8](docs/gui_v08.md)
- [四人任务书](docs/team_tasks_v02.md) · [协作规范](docs/contributing.md)

本仓库公开可见，不等同于授予第三方再分发许可。课程原始数据、数据库、实验明细、
密码、学号与个人考核材料不得未经授权公开。正式课程交付材料另行整理。

---
IoT Environmental Monitoring · Course Project · 2026–2027
