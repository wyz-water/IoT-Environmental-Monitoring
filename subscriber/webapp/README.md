# 订阅端 Web 仪表盘（成员 C）

零第三方依赖的实时监测页面，作为现有 PySide6 桌面订阅端的可选补充：

- 独立订阅 `iot/environment/#`，QoS 1；
- 实时卡片、温度/湿度/气压动态曲线、消息流、接收统计；
- 断线自动重连、重连后自动恢复订阅；
- 严格解析 `docs/interface_v02.md` 的四字段报文，缺失值显示为“缺失”；
- 仅使用 Python 标准库和原生 HTML/CSS/JS，不需要安装 PySide6、paho-mqtt。

![Web 仪表盘](../../docs/screenshots/subscriber-web.png)

## 启动

所有命令在仓库根目录执行。

### 演示模式（无需 Mosquitto）

```cmd
python -m subscriber.webapp --demo
```

程序会启动仅用于本机演示的内置 Broker（默认 `127.0.0.1:18883`）和合成数据发布器，并打开
<http://127.0.0.1:8788>。页面顶部会明确标注“模拟数据”。

### 回放合成样例

```cmd
python -m subscriber.webapp --demo --sim replay --speed 900
```

`--data-dir` 可指向本地课程数据目录（包含 `temperature.txt`、`humidity.txt`、`pressure.txt`）。
原始课程数据只应放在本地，不得提交到公开仓库。

### 连接 Mosquitto

```cmd
python -m subscriber.webapp --broker 127.0.0.1 --broker-port 1883 --topic iot/environment/+
```

局域网演示时可加 `--http-host 0.0.0.0`，默认只监听回环地址。

常用参数见 `python -m subscriber.webapp --help`；`--config` 支持 JSON 配置文件，字段示例见
[`config.example.json`](config.example.json)。页面默认端口为 `8788`。

## 界面能力

| 区域 | 内容 |
| --- | --- |
| 顶部 | 演示/真实模式、连接状态、暂停刷新、导出 CSV、清空 |
| 指标卡 | 最新值、环比、最小值/平均值/最大值、迷你趋势 |
| 实时趋势 | 指标切换、5/15/60 分钟/全部、悬浮十字线与数值提示 |
| 消息流 | 最近报文的时间、主题、数值、QoS、字节数、解析状态 |
| 订阅管理 | 新增/退订主题过滤器，校验 `+` 与 `#` 规则 |
| 连接设置 | Broker 地址、端口、重连；演示模式下地址由程序固定 |
| 模拟数据 | 合成数据或历史回放，可调倍速与发布间隔 |
| 接收统计 | 消息数、采样点、缺失数、解析错误、速率、流量 |

缺失值报文示例：

```json
{"metric": "humidity", "observed_at": "2026-12-09T19:45:22", "value": null, "quality_flag": "missing"}
```

![缺失值显示](../../docs/screenshots/subscriber-web-missing.png)

## HTTP 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/snapshot` | 当前序列、最新值、日志和统计 |
| GET | `/api/stream` | SSE：`snapshot`、`points`、`missing`、`log`、`stats` |
| GET | `/api/stats` | 仅接收统计 |
| GET | `/api/health` | 健康检查 |
| GET | `/api/export.csv` | 导出当前缓存数据（UTF-8 BOM） |
| POST | `/api/connect` | 修改 Broker 地址/端口/订阅并重连 |
| POST | `/api/subscribe` | 新增订阅 |
| POST | `/api/unsubscribe` | 退订 |
| POST | `/api/simulator` | 启停模拟数据（`synthetic` / `replay` / `off`） |
| POST | `/api/clear` | 清空缓存与统计 |

接口仅监听本机时默认不对外暴露；局域网演示需自行评估网络环境。

## 测试

```cmd
python -m unittest discover -s tests -p "test_subscriber_webapp_*.py" -v
```

测试覆盖 MQTT 编解码、v0.2 报文解析、缺失值、数据仓、内置 Broker 和端到端上下文，不依赖
paho-mqtt 或 PySide6。

## 目录

```text
subscriber/webapp/
├── __main__.py       # python -m subscriber.webapp
├── context.py        # 装配 Broker/客户端/数据仓/模拟器
├── server.py         # HTTP + SSE
├── mqtt_client.py    # MQTT 3.1.1 客户端
├── mqtt_codec.py     # 报文编解码
├── mini_broker.py    # 演示用内置 Broker（非课程 Broker 交付物）
├── protocol.py       # v0.2 与课程样例报文解析
├── store.py          # 内存数据仓与 CSV
├── simulator.py      # 合成数据 / 历史回放
├── hub.py            # SSE 事件总线
├── paths.py          # 仓库路径
└── web/              # 原生前端
```

## 边界

- 内置 Broker 只用于本机演示和自动化测试，答辩环境应使用 Mosquitto。
- 数据保存在内存中，刷新页面不丢失，但重启进程会清空；历史分析由分析端负责。
- 页面没有登录鉴权，不应直接暴露到公网。
