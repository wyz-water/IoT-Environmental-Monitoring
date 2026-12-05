# IoT Environmental Monitoring

**基于 MQTT 的区域环境监测与时间序列预测系统**

> 2026—2027 学年第一学期《物联网应用概论》课程项目  
> 课程题目：某区域温度/湿度/气压数据发布订阅及分析处理系统  
> 开发进度：v0.4.1 基础系统已完成本机联调；v0.5–v0.6 预测与诊断模块已完成本地实验，正在集成。尚未发布正式稳定版本。

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![MQTT](https://img.shields.io/badge/MQTT-3.1.1-660066)
![Qt](https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white)
![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57?logo=sqlite&logoColor=white)
![Status](https://img.shields.io/badge/Status-In%20Development-E0A329)

[系统架构](#2-系统架构) · [快速开始](#5-快速开始) · [数据分析与预测](#6-数据分析与预测) · [团队协作](#8-团队分工与协作) · [开发进度](#9-开发进度)

## 1. 项目简介

本项目以课程提供的历史环境观测数据为输入，模拟传感器数据发布过程，通过 MQTT 构建发布、代理、订阅及分析四个逻辑终端，实现区域温度、相对湿度和气压的动态监测、历史数据持久化及统计分析。在此基础上，开展参数相关性研究和温度时间序列预测实验。

系统采用模块化设计。发布端、订阅端和分析端提供独立的图形界面，并保留命令行入口，以便分别部署、测试和联合演示。当前已验证单机环境中的基础数据链路，局域网跨主机部署及最终系统验收将在后续阶段完成。

### 主要功能

| 模块 | 已实现的功能 |
| --- | --- |
| Publisher · 数据发布端 | TXT/JSON 观测数据读取、数据预览、按时间排序回放、间隔设置、暂停与恢复、停止、发布进度与 Broker 确认 |
| Broker · MQTT 代理 | Mosquitto 本地服务、三类主题转发、QoS 1 消息传输 |
| Subscriber · 实时监测端 | 独立订阅、最新观测值、三参数实时曲线、缺失值显示、接收日志 |
| Analysis · 历史分析端 | 独立订阅、SQLite 持久化、重复记录约束、描述性统计、最近历史记录查询 |
| Forecast · 预测实验模块 | 小时级重采样、基准模型与线性自回归比较、独立测试期评价、预测曲线、残差诊断与经验预测区间 |

相关性分析目前已有可重复运行的数据审计脚本；预测实验通过独立命令行模块执行，二者尚待完整集成至历史分析 GUI。

## 2. 系统架构

```mermaid
flowchart LR
    RAW["Historical observations<br/>Temperature / Humidity / Pressure"]
    PUB["Publisher<br/>File reader & replay GUI"]
    MQ["Mosquitto Broker<br/>MQTT 3.1.1"]
    SUB["Subscriber<br/>Live monitoring GUI"]
    ANA["Analysis<br/>Independent MQTT client"]
    DB[("SQLite<br/>Observations")]
    STAT["Historical statistics"]
    MODEL["Forecast module<br/>Model evaluation"]
    OUT["CSV / Figures / Reports"]

    RAW --> PUB
    PUB -->|"Publish · QoS 1"| MQ
    MQ -->|"Subscribe"| SUB
    MQ -->|"Subscribe"| ANA
    ANA --> DB
    DB --> STAT
    RAW -->|"Offline experiment"| MODEL
    MODEL --> OUT
```

实时监测端与分析端分别订阅 Broker，而非由实时监测端转发给分析端。现有离线预测模块直接读取历史源文件；后续将接入分析端的数据查询和可视化流程。

### 2.1 通信接口

| 项目 | 约定 |
| --- | --- |
| MQTT 版本 | 3.1.1 |
| 本机开发地址 | `127.0.0.1:1883` |
| 发布服务质量 | QoS 1 |
| 保留消息 | `retain=false` |
| 消息编码 | UTF-8 JSON |
| 订阅过滤器 | `iot/environment/#` |

| Topic | 数据类型 | 单位 |
| --- | --- | --- |
| `iot/environment/temperature` | 温度 | °C |
| `iot/environment/humidity` | 相对湿度 | % RH |
| `iot/environment/pressure` | 气压 | hPa |

示例消息（合成示例，不属于课程原始观测数据）：

```json
{
  "metric": "temperature",
  "observed_at": "2014-01-01T00:00:00",
  "value": 2.0,
  "quality_flag": "valid"
}
```

缺失观测使用 `value: null` 和 `quality_flag: "missing"`，不以零值替代。原始观测时间的时区未知，接收时间另以 UTC 记录。数据库通过 `(metric, observed_at)` 唯一约束实现去重，保留首次写入的记录。

QoS 1 的发布确认表示 Broker 已确认接收消息，不等同于分析端完成数据库写入。当前版本不提供端到端无损交付或断点续传保证。

## 3. 技术栈

| 层次 | 技术 |
| --- | --- |
| 开发语言 | Python 3.11 |
| 消息代理 | Eclipse Mosquitto |
| MQTT 客户端 | Paho MQTT 2.x |
| 桌面界面 | PySide6 / Qt |
| 动态图表 | PyQtGraph |
| 本地数据库 | SQLite |
| 数据处理与模型 | Pandas、NumPy |
| 实验图表 | Matplotlib |
| 统计检验 | SciPy（用于高级诊断的 p 值计算） |
| 测试与版本管理 | unittest、Git、GitHub |

项目的依赖范围见 [`requirements.txt`](requirements.txt)。现阶段尚未锁定所有依赖的精确版本。

## 4. 工程目录

以下目录为 v0.6 集成目标结构；尚未合并的预测文件位于 `feature/forecast-v05`。运行生成的目录不随公开仓库分发。

```text
IoT-Environmental-Monitoring/
├── broker/                 # Mosquitto 配置
├── publisher/              # 发布端 CLI 与 GUI
├── subscriber/             # 订阅端 CLI 与 GUI
├── analysis/               # 独立存储、查询及分析 GUI
├── common/                 # 数据解析、通信协议、存储及共享组件
├── config/                 # 配置模板
├── data/
│   ├── raw/                # 课程原始数据（本地提供）
│   ├── processed/          # 本地处理结果
│   └── sample/             # 可公开的合成测试数据
├── models/
│   ├── forecast.py         # 小时级温度预测
│   ├── evaluation.py       # 预测指标
│   ├── visualization.py    # 预测对比与误差图
│   ├── forecast_v05/       # 残差诊断
│   └── forecast_v06/       # 高级诊断与预测区间
├── assets/                 # 界面资源
├── docs/                   # 需求、设计、协议、实验与部署文档
├── scripts/                # 环境辅助、数据审计及存储核验
├── tests/                  # 单元测试与集成测试
├── runtime/                # 本地运行数据库（运行生成）
├── results/                # 实验输出（运行生成）
├── .gitignore
├── requirements.txt
└── README.md
```

## 5. 快速开始

以下以 Windows CMD 为例，所有 Python 命令均在仓库根目录运行。其他系统的 Python 模块入口一致，虚拟环境激活和 Mosquitto 路径需相应调整。

### 5.1 获取代码与安装依赖

预先安装 Python 3.11、Git 和 Mosquitto。Mosquitto 为独立的 MQTT Broker，不通过 Python 依赖文件安装。

```cmd
git clone https://github.com/wyz-water/IoT-Environmental-Monitoring.git
cd IoT-Environmental-Monitoring
git switch develop
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m pip check
```

如已创建 `.venv`，直接激活即可。高级预测诊断如缺少 SciPy，可执行：

```cmd
python -m pip install scipy
```

Windows PowerShell 使用 `.\.venv\Scripts\Activate.ps1`；macOS/Linux 使用 `source .venv/bin/activate`。

> 分支说明：截至本 README 对应的开发检查点，完整预测源码已推送到 `feature/forecast-v05`，仍需确认其 PR 合并至 `develop`。在合并之前，若仅需复现预测实验，可在干净工作区切换到该功能分支；预测命令需在相关源码存在的分支运行。

### 5.2 准备数据

仓库不包含课程原始数据。获得授权的数据文件后，放入：

```text
data/raw/
├── temperature.txt
├── humidity.txt
└── pressure.txt
```

文件采用 JSON 时间戳—观测值映射；解析程序将记录转换为统一的消息格式。无需真实传感器即可运行历史数据回放。

首次测试 MQTT 链路也可使用 `data/sample/mqtt_v03/` 中的合成样例，无需真实课程数据。

### 5.3 启动四个逻辑终端

**终端 1：启动 Broker**

```cmd
mosquitto -c broker/mosquitto.local.conf -v
```

如果 Mosquitto 未加入 PATH，请用实际安装路径。例如安装在 `D:\Mosquitto` 时：

```cmd
"D:\Mosquitto\mosquitto.exe" -c broker/mosquitto.local.conf -v
```

本地配置仅监听回环地址。若端口 1883 已被 Windows 中运行的 Mosquitto 服务占用，应先确认该服务并选择使用现有服务或停止它后启动上述实例，不要同时启动两个占用同一端口的 Broker。

**终端 2：启动实时监测端**

```cmd
python -m subscriber.gui
```

**终端 3：启动数据发布端**

```cmd
python -m publisher.gui
```

**终端 4：启动历史分析端**

```cmd
python -m analysis.gui
```

三个 Python 终端均需激活 `.venv`。先连接订阅端和分析端，确认订阅就绪，再连接发布端。选择数据目录，设定回放间隔并开始发布。

本机联调使用 `127.0.0.1`、端口 `1883`，用户名和密码可留空。局域网部署时应重新配置监听、认证和访问限制，不应直接将匿名 Broker 暴露至公网。

### 5.4 验证数据链路

如需单独验证合成样例，可关闭占用相同测试资源的客户端，并在独立终端启动：

```cmd
python -m subscriber.cli
```

```cmd
python -m analysis.cli --db runtime/smoke_readme.db
```

待两个订阅进程就绪，再从另一个终端运行：

```cmd
python -m publisher.cli --data data/sample/mqtt_v03 --limit 0
python -m scripts.verify_storage --db runtime/smoke_readme.db --expect 6
```

首次合成样例验收应使用未曾写入其他数据的测试数据库。正式数据和合成数据不应混用同一个数据库。

对于已完成课程数据完整回放的正式数据库，核验命令为：

```cmd
python -m scripts.verify_storage --expect 24666
```

## 6. 数据分析与预测

### 6.1 数据审计

运行：

```cmd
python -m scripts.audit_v02
```

根据已完成的真实数据审计，观测时间范围为 2014-02-13 00:00:00 至 2014-06-08 23:50:00，共 8,222 个不同时间戳、24,666 条参数记录。

| 参数 | 总记录 | 有效值 | 缺失值 | 均值 | 最小值 | 最大值 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Temperature (°C) | 8,222 | 8,207 | 15 | 9.061 | -3 | 25 |
| Humidity (% RH) | 8,222 | 8,207 | 15 | 71.158 | 12 | 100 |
| Pressure (hPa) | 8,222 | 8,203 | 19 | 1013.638 | 986 | 1038 |
| 合计 | 24,666 | 24,617 | 49 | — | — | — |

原始采样间隔不完全规则，因此预测实验先计算小时均值，并保留无有效观测的小时为缺失值。

完整案例 Pearson 相关性分析（8,203 个三参数均有效的时间点）：

| 参数 | Temperature | Humidity | Pressure |
| --- | ---: | ---: | ---: |
| Temperature | 1.0000 | -0.5328 | 0.0854 |
| Humidity | -0.5328 | 1.0000 | -0.2748 |
| Pressure | 0.0854 | -0.2748 | 1.0000 |

相关系数描述本数据集内的线性关联，尚未控制日周期和季节性因素，不据此推断因果关系。

### 6.2 温度预测实验

当前采用滚动单步预测，并以 2014-05-24 00:00:00 作为训练期与测试期的分界。LinearAR 在分界前的有效样本上拟合，不使用测试期未来观测值构造当前时点的预测特征。

| 模型 | 预测方法 |
| --- | --- |
| Persistence | 前一小时观测值 |
| Seasonal Naive (24 h) | 前一天相同时刻的观测值 |
| LinearAR | 滞后 1、2、24、48 小时及前 24 小时均值的线性回归 |

**已取得的本地实验结果**（温度；2014-05-24 至 2014-06-08；每个模型 384 个有效评价点；LinearAR 有效拟合样本 2,128 个）：

| Model | N | MAE (°C) ↓ | RMSE (°C) ↓ | Bias (°C) |
| --- | ---: | ---: | ---: | ---: |
| Persistence | 384 | 0.8047 | 1.0422 | -0.0087 |
| Seasonal Naive (24 h) | 384 | 2.1966 | 2.7209 | -0.0838 |
| **LinearAR** | **384** | **0.5175** | **0.6558** | **-0.0200** |

在该测试期内，LinearAR 的 MAE 与 RMSE 较 Persistence 分别降低约 35.7% 和 37.1%。

上述结果为滚动单步预测评价，允许在新的预测时点使用此前已获得的观测值，不能等同于固定起点一次性预测未来 24 小时的表现。后续候选模型选型需使用时间顺序验证集，独立多步预测性能仍待评估。

### 6.3 复现实验与生成图表

预测模块集成后，在项目根目录依次执行：

```cmd
python -m models.forecast
python -m models.visualization
python -m models.forecast_v05.report
python -m models.forecast_v06.report
```

| 输出位置 | 内容 |
| --- | --- |
| `results/forecast_temperature.csv` | 测试期真实值及三个模型预测值 |
| `results/forecast_figures/` | 预测对比图、绝对误差图 |
| `results/forecast_diagnostics/` | 残差统计、残差时间序列与分布、散点图、滚动 MAE、报告 |
| `results/forecast_v06/` | ACF、Ljung–Box、Q-Q 图、Jarque–Bera、经验预测区间及覆盖率报告 |

v0.6 默认在已有预测序列前半段校准绝对误差分位数，再在后半段评价名义 90% 预测区间的覆盖情况与平均宽度。受时间相关性及潜在分布变化影响，此覆盖率仅表示本次留出评估表现，不构成长期覆盖保证。

## 7. 测试与验收

运行仓库的单元测试：

```cmd
python -m unittest discover -s tests -v
```

预测诊断专项测试（在相关源码已集成的分支运行）：

```cmd
python -m unittest discover -s tests -p test_diagnostics.py -v
python -m unittest discover -s tests -p test_forecast_v06.py -v
```

MQTT 专项测试需要运行中的本地 Broker，启用方式与前置条件见 [基础通信部署](docs/mqtt_deployment.md)。

| 验收内容 | 当前证据 |
| --- | --- |
| 本机 Broker 与三个客户端 | 三个 GUI 已完成实际启动及联动 |
| 完整课程数据回放 | Broker 已确认 24,666 / 24,666 条消息 |
| 数据库完整性及记录规模 | 完整性检查为 `ok`；记录数 24,666，缺失值 49 |
| 数据发布控制 | v0.4.0 已验证暂停、恢复、停止；v0.4.1 完整回放通过 |
| 实时曲线与计量单位 | 三类参数动态显示；气压显示统一为 hPa |
| 温度预测 | 三模型的滚动单步评价已运行 |
| 预测图与诊断模块 | v0.5、v0.6 已生成实验输出 |
| 断线重连、重复消息专项测试、跨主机通信 | 尚需补齐完整回归验收记录 |
| 24 小时多步预测、GUI 内预测与相关性展示 | 待开发及集成 |
| 可执行程序与最终交付 | 待完成 |

## 8. 团队分工与协作

### 8.1 职责划分

| 角色 | 功能分支 | 主要职责 |
| --- | --- | --- |
| A · 组长 | `feature/broker` | Broker 配置、认证、局域网部署、公共接口、系统集成与跨主机验收 |
| B · 发布端 | `feature/publisher` | 数据文件处理、GUI、回放控制、发布确认及功能测试 |
| C · 订阅端 | `feature/subscriber` | 独立订阅、实时图表、最新值、日志、重连及消息处理测试 |
| D · 分析端 | `feature/analysis` | SQLite、历史查询、统计与相关性、温度预测及评价、持久化与数据泄漏验证 |

### 8.2 分支策略

```mermaid
flowchart BT
    A["feature/broker"] --> D["develop"]
    B["feature/publisher"] --> D
    C["feature/subscriber"] --> D
    E["feature/analysis"] --> D
    F["feature/forecast-v05<br/>Temporary forecast branch"] -.->|"Integration PR"| D
    D -->|"Tested release PR"| M["main"]
```

- `main`：保存经过集成验收的版本，不作为日常开发分支。
- `develop`：项目集成分支，功能开发通过 Pull Request 汇总。
- `feature/*`：各成员的独立开发分支；开发前同步集成基线，保留各自尚未合并的工作。
- `feature/forecast-v05`：目前的预测专项分支。完整预测成果合并至 `develop` 后，分析端后续开发统一在 `feature/analysis` 开展；确认无遗漏后再清理专项分支。

开发前先获取远程更新：

```cmd
git fetch origin
git status
```

在个人功能分支提交明确范围的代码与测试，并推送该分支，在 GitHub 创建目标为 `develop` 的 PR。通过审查和联调后，再由组长组织稳定版本发布。

不强制推送共享分支，不未经确认删除其他成员分支，不将本地运行文件随源代码一并提交。

## 9. 开发进度

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| v0.1 | 工程初始化与分工 | 已完成 |
| v0.2 | 数据审计、公共协议与数据接口 | 已完成 |
| v0.3 | MQTT 通信与持久化存储 | 本机基础验收通过 |
| v0.4.1 | 发布、订阅、分析 GUI 与单位修正 | 本机联调及完整回放通过 |
| v0.5 | 温度预测、三模型比较及残差诊断 | 本地实验完成，待完整集成 |
| v0.6 | 高级残差诊断及经验预测区间 | 本地结果已生成，待完整集成 |
| v0.7（计划） | 候选模型验证、多步预测、历史筛选、相关性及预测 GUI | 待开发 |
| 后续（计划） | 跨主机部署、稳定性回归、软件打包及课程交付 | 待完成 |

## 10. 技术文档

| 文档 | 内容 |
| --- | --- |
| [需求说明](docs/requirements.md) | 课程任务及系统需求 |
| [总体设计](docs/architecture.md) | 系统结构和模块边界 |
| [MQTT 通信规范](docs/mqtt-protocol.md) | 通信设计 |
| [公共接口 v0.2](docs/interface_v02.md) | 消息格式、时间与数据质量 |
| [原始数据审计](docs/data_audit_v02.md) | 数据特征及预测基准 |
| [基础通信部署](docs/mqtt_deployment.md) | MQTT 链路启动和核验 |
| [GUI v0.4](docs/gui_v04.md) / [v0.4.1](docs/gui_v041.md) | 图形界面及回归验收 |
| [预测诊断 v0.5](docs/forecast_v05.md) | 残差统计及图表 |
| [高级预测诊断 v0.6](docs/forecast_v06.md) | 自相关、分布及预测区间 |
| [团队任务书](docs/team_tasks_v02.md) | 四人分工与建议里程碑 |
| [协作规范](docs/contributing.md) | Git 工作流程 |

预测相关文档在相应功能分支合并后才会同时出现在集成分支及后续稳定版本中。

## 11. 数据安全与课程交付

本仓库为公开仓库，仅用于课程项目开发协作和经授权的成果展示。不得未经授权提交课程原始数据、真实观测明细、运行数据库、实验输出、认证凭据以及学生姓名、学号、个人考核材料等。

应通过 `.gitignore` 排除 `.venv/`、`data/raw/`、`data/processed/`、`runtime/`、`results/` 和本地备份等生成内容，并在提交前检查暂存区。忽略规则不会自动移除已经被 Git 跟踪的文件。

公开仓库不替代课程要求的正式交付材料。需求与设计文档、源代码、部署与操作说明、可执行程序、组内贡献说明和个人考核材料，应按课程要求另行整理。仓库当前未声明开源许可证，公开可见不等同于授予第三方再分发许可。

---

**IoT Environmental Monitoring** · Course Project · 2026–2027
