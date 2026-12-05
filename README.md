# IoT Environmental Monitoring

基于 MQTT 的区域环境监测与时序数据预测系统

> 2026—2027 学年第一学期《物联网应用概论》课程项目  
> 当前阶段：工程初始化（v0.1.0），业务功能尚未实现。

## 项目目标

利用历史温度、湿度、气压数据模拟传感器发布过程，实现 MQTT 发布订阅、实时监测、本地存储、统计分析、参数相关性分析及时间序列预测。

## 系统架构

```mermaid
flowchart LR
    D[Historical data] --> P[Publisher]
    P --> B[Mosquitto Broker]
    B --> S[Subscriber GUI]
    B --> A[Analysis GUI]
    A --> DB[(SQLite)]
    DB --> F[Statistics and Forecast]
```

四个逻辑终端可独立部署。发布端、订阅端和分析端计划提供图形界面。

## 技术方案（初步）

Python 3.11、MQTT 3.1.1、Mosquitto、Paho-MQTT、PySide6、SQLite、Pandas、NumPy、PyQtGraph、Matplotlib、Statsmodels、Scikit-learn。

## 工程目录

| 目录 | 职责 |
|---|---|
| broker | MQTT 服务端配置 |
| publisher | 数据发布 |
| subscriber | 实时订阅 |
| analysis | 存储及分析 |
| common | 公共通信协议 |
| config | 配置模板 |
| data | 数据管理 |
| models | 预测算法 |
| docs | 技术文档 |
| tests | 测试 |
| scripts | 初始化与部署 |
| assets | 界面资源 |

## 开发环境

安装 Python 3.11、Git 和 Mosquitto（独立安装）。在仓库根目录执行：

```bash
python -m venv .venv
```

Windows PowerShell：`.\.venv\Scripts\Activate.ps1`

macOS/Linux：`source .venv/bin/activate`

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

目前测试仅验证公共消息格式，尚无完整应用启动入口。

## 协作规范

从 develop 创建功能分支，通过 Pull Request 合并；main 保存稳定版本。具体参见 [协作规范](docs/contributing.md)。

## 技术文档

- [需求说明](docs/requirements.md)
- [总体设计](docs/architecture.md)
- [MQTT 通信规范](docs/mqtt-protocol.md)
- [协作规范](docs/contributing.md)

## 数据与提交

课程原始数据、成员学号、个人实验总结、密码及本地数据库不得未经授权公开。最终课程提交包另行整理，GitHub 仓库不替代现场答辩与 RAR 提交。

## 项目状态

- [x] 工程框架与初步通信规范
- [ ] 原始数据检查
- [ ] MQTT 联调
- [ ] 发布端
- [ ] 订阅端
- [ ] 数据存储与分析
- [ ] 预测与评价
- [ ] 局域网部署与打包
