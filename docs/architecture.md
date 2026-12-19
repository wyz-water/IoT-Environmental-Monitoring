# 系统总体设计

适用源码：v1.0.2 维护线。本说明只描述当前源码树仍保留、仍在维护的入口；
历史文件删除与依赖精简记录见 [维护与瘦身记录](maintenance.md)。

## 1. 设计范围与逻辑架构

系统以单区域、单历史数据源为前提，将文件中的温度、湿度、气压观测按时间顺序回放。
四个独立逻辑终端通过 MQTT 3.1.1 解耦。统一启动器是进程管理界面，不承担代理转发。

```mermaid
flowchart LR
    Raw["Three TXT files"] --> Pub["Publisher process"]
    Pub -->|"QoS 1"| Broker["Mosquitto Broker"]
    Broker --> Sub["Subscriber process"]
    Broker --> Ana["Analysis process"]
    Sub --> Cache["Bounded in-memory cache"]
    Ana --> DB[("SQLite observations")]
    DB --> Query["History & statistics"]
    DB --> Corr["Complete-case Pearson"]
    DB --> Pred["Temperature forecast"]
    Query --> Out["Charts / CSV / PNG / Markdown"]
    Corr --> Out
    Pred --> Out
```

| 模块 | 现行入口及核心依赖 | 职责 |
|---|---|---|
| Publisher | `publisher.gui`、`publisher.cli`；`common.data_reader`、`common.protocol_v02` | 解析、预览、顺序发布、QoS 1 确认 |
| Broker | `broker/mosquitto.local.conf`、`scripts.lan_v09` | 消息路由、订阅、局域网账户与 ACL |
| Subscriber | `subscriber.gui`、`subscriber.cli`；`common.runtime_v08` | 独立接收、有限缓存、实时显示 |
| Analysis | `analysis.gui`、`analysis.cli`；`common.storage`、`analysis.v07_data` | 独立接收、持久化、查询、统计与分析 |
| Forecast | `models.forecast_v07`、`analysis.v07_cli` | 滚动单步、固定起点多步、评价与区间 |
| Launcher | `release_v10.entry`、`launcher`、`settings`、`processes` | 配置、环境检查、独立进程、日志 |
| Build / tests | `scripts.build_release_v10`、`tests/` | Windows 构建、复制发布及验收 |

## 2. 数据流与协议

输入文件每个非空行是一个时间戳到数值的 JSON 对象，可有多个映射项。
读取层拒绝重复时间戳、非有限数值、布尔值和空 JSON 对象，
空字符串或 null 保留为缺失；不补造不存在的时间点。
三文件合并按 `(observed_at, metric)` 排序；同一时刻按参数名称排序。
固定回放间隔可配置，不模拟原始不等距采样的实际时间差。

发布层将每条观测编码为四字段 UTF-8 JSON，主题与 metric 一致。
订阅端与分析端各自拥有独立 MQTT 客户端 ID，订阅 `iot/environment/#`。
源时间为无时区观测时间，接收时刻单独以 UTC 存储。
参见 [公共接口规范](interface_v02.md)。

```mermaid
sequenceDiagram
    participant P as Publisher
    participant B as Broker
    participant S as Subscriber
    participant A as Analysis
    participant D as SQLite
    S->>B: SUBSCRIBE iot/environment/#
    B-->>S: SUBACK
    A->>B: SUBSCRIBE iot/environment/#
    B-->>A: SUBACK
    P->>B: PUBLISH (QoS 1)
    B-->>P: PUBACK
    B->>S: Observation
    B->>A: Observation
    A->>D: Decode + INSERT ON CONFLICT DO NOTHING
```

图中 Broker 确认和两条转发路径仅表示逻辑关系，不规定三者的严格先后时序。
QoS 1 可能重复投递；PUBACK 不构成应用层持久化确认。
断开连接期间的消息不保证自动补齐，重连后可重新回放并由数据库去重。
若需多传感器、持久会话、端到端交付确认或断点续传，应另行设计。

## 3. 数据库设计

`common/storage.py` 定义 `observations` 表，默认位于工作目录
`runtime/observations.db`。

| 字段 | SQLite 类型 | 约束与语义 |
|---|---|---|
| id | INTEGER | PRIMARY KEY |
| metric | TEXT | 非空，temperature / humidity / pressure |
| observed_at | TEXT | 非空，源时间戳 |
| value | REAL | 允许 NULL |
| received_at | TEXT | 非空，分析端接收处理时的 UTC 时间 |
| quality_flag | TEXT | 非空，valid / missing |

唯一约束 `UNIQUE(metric, observed_at)`；质量标记与 NULL 状态必须相符。
入库使用参数化 SQL、事务与 `ON CONFLICT ... DO NOTHING`，保留首次写入的记录。
连接由调用者管理；MQTT 写入和分析查询使用各自线程的连接。
历史查询从只读 SQLite 快照读取，支持含首尾自然日的日期筛选。
图表的缩放或平移不改变用于计算的数据集。

## 4. 运行层与界面

`common/gui_v08.py` 统一连接控件、状态卡、定时轮询和后台任务调度。
`common/runtime_v08.py` 处理 Paho 回调、锁保护状态、回放控制和订阅缓存。
网络回调不直接操作 Qt 控件；分析查询、模型计算与导出在后台任务中执行。
窗口关闭请求先处理后台工作，再关闭 MQTT 及线程资源。

订阅缓存每参数最多保留最近接收的 2000 个不同时间点；显示可选 200/500/1000/2000 点，
按源时间排序。缓存内去重仅对尚未淘汰的时间戳有效；全量持久化由分析端负责。
订阅端与分析端图表由 QWidget/QPainter 绘制，支持横轴缩放、拖动、悬停读数和
缺失断点；分析端另可导出 Matplotlib Agg PNG。图形界面只使用
`PySide6-Essentials` 的 QtCore/QtGui/QtWidgets，不依赖 Qt WebEngine、Pdf 或 Addons。
旧版 `analysis.gui_v073`、`common.gui_v04` 与 Agg 界面图表已不再保留。

## 5. 数据分析与预测

- 描述统计按参数计算有效数、缺失数、均值、样本标准差、最小值、最大值、中位数；
  小时均值在原始时间对齐后计算，不填补缺失小时。
- 相关性使用三个参数同一原始时间点的完整案例，计算 Pearson 矩阵；
  相关性不表示因果关系。
- 单小时滚动实验允许使用预测时刻以前已经观测到的温度，模型仅拟合截止日前的样本。
- 24 小时固定起点实验按每日零点预测，以前 48 个连续有效小时为种子，递归输入自身预测。
  候选使用 lag1/2/24/48 与过去24小时均值；RidgeARClock 增加小时正余弦特征，
  Ridge 惩罚强度固定为 10（标准化特征，截距不惩罚）。
- 默认分界：验证起点 2014-05-03、校准起点 2014-05-17、测试起点 2014-05-24、
  测试结束（不含）2014-06-09；GUI/CLI 可显式传入其他合法日期。
- 验证期仅按 MAE（RMSE、名称用于平局）选型；随后用测试前全部训练与验证数据重拟合，
  在校准期以绝对误差阶统计量 `ceil((n+1)*(1-alpha))` 估计经验区间半宽，测试期冻结。
  默认名义覆盖率 90%，共同有效点报告 MAE、RMSE、Bias，并给出分步长指标。
  缺少种子的日期整体跳过，缺少实际目标的点不评分。
- 未来24小时从数据库最后观测小时的下一小时开始；种子不足时不输出。
  历史测试属于回顾性评价；经验区间不保证未来覆盖率。

分析端 `analysis.v07_cli` 从只读数据库快照导出历史、相关性和预测三组本地文件；
GUI 导出到 `results/analysis_v08/`，CLI 默认写入 `results/analysis_v07/`。
早期 v0.5 残差报告、v0.6 独立诊断和旧预测脚本已删除；滚动单小时指标仍由
`forecast_v07.one_step_experiment` 提供，不与 24 小时固定起点结果混用。

## 6. 部署、配置与发布

| 模式 | 连接 | 适用范围 |
|---|---|---|
| 本机 | `127.0.0.1:1883`，匿名回环 | 课程开发与单机演示 |
| 认证局域网 | 指定 RFC1918 IPv4:1884，三个角色账号 | 可信、隔离的跨主机测试 |

局域网 ACL 区分发布与读取权限，另设合成探测命名空间。
当前客户端未启用 TLS；不得向互联网开放。2026-12-19 已在本机隔离接口完成
Mosquitto 2.1.4 的真实认证、越权发布丢弃、读取隔离和诊断命名空间测试；
两台物理主机、Private 防火墙与完整跨主机 GUI 回放仍待验收，详见
[部署指南](lan_deployment_v09.md)。

启动器配置保存在应用根 `runtime/app_v10.json`，不保存密码。
工作目录决定客户端数据库和结果输出位置。`data_dir` 相对应用根解析；
`config/app_v10.example.json` 是参考模板，不自动读取。
启动器只管理自己创建的进程，不能接管外部 Broker 或客户端。

Windows x64 使用 PyInstaller onedir，四个命名 EXE 共享 `_internal`，按入口文件名分派角色。
v1.0.1 已实现持久化暂存及复制发布；v1.0.2 维护后须重新构建。
详细 [发布流程](release_v10.md)。原始数据、密码、数据库、构建物与个人材料不进入公开 Git。
