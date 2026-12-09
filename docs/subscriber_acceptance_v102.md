# 订阅端功能验收与实现说明（v1.0.2）

> 角色 C 的模块验收记录，不是课程正式报告。验收日期：2026-12-09。
> 协议基准：`docs/interface_v02.md`；代码基准：`develop@68112db` + `feature/subscriber-web` 的 Web 仪表盘增量。

## 1. 验收范围

- 订阅端独立连接 Broker，订阅 `iot/environment/#`，QoS 1。
- 三参数最新值、实时曲线、源时间排序、缺失值断点。
- 断线自动重连、重连后重新订阅、恢复收数。
- 桌面端（PySide6）与可选 Web 仪表盘两条入口。

## 2. 环境

| 项目 | 值 |
|---|---|
| 系统 | Windows 10/11 x64 |
| Python | 3.14.7（Web 端只用标准库） |
| Web 端启动 | `python -m subscriber.webapp --demo` |
| 桌面端依赖 | `requirements.txt` 中的 PySide6 / paho-mqtt / numpy |
| 桌面端本机状态 | 当前验收机未安装上述依赖，未启动 GUI；完成代码走查与非 Qt 状态层验证 |

桌面端实际 GUI 复测需在已安装 `requirements.txt` 的环境执行：

```cmd
python -m subscriber.gui
```

## 3. 验收记录

### 3.1 自动化测试

```text
python -m unittest discover -s tests -p 'test_subscriber_webapp_*.py'
Ran 37 tests in 3.251s
OK
```

覆盖：MQTT 报文编解码、v0.2 四字段、缺失值、主题/指标一致性、压力 kPa→hPa、数据仓去重与裁剪、QoS 1 收发、retain、通配订阅、演示上下文。

### 3.2 桌面端状态层（不依赖 Qt）

```text
RecentBuffer(capacity=2)
receive(temperature, 00:00:00, 1.0)  -> True
receive(temperature, 00:00:00, 9.9)  -> False（同一 observed_at 保留首值）
receive(humidity,   00:00:00, None)  -> True，missing 计数 +1
snapshot: total=3 duplicates=1 missing=1
```

结论：按源时间去重、缺失值保留、容量上限逻辑符合设计。

### 3.3 Web 端实时曲线（演示模式）

命令：

```cmd
python -m subscriber.webapp --demo --no-browser --http-port 8794 --demo-port 18894
```

观测：`/api/snapshot` 返回 `mode=demo`、`broker.state=connected`、
`topics=[iot/environment/+]`；三指标 KPI 与曲线持续更新，消息流与统计同步增长，
`errors=0`。

![Web 仪表盘](screenshots/subscriber-web.png)

### 3.4 缺失值

停止合成器后发布：

```json
{"metric":"humidity","observed_at":"2026-12-09T19:45:22","value":null,"quality_flag":"missing"}
```

观测：温度/气压保持最后有效值；湿度卡片显示“缺失”，曲线保留断点；
`stats.missing=1`；消息流状态为“缺失”。

![缺失值显示](screenshots/subscriber-web-missing.png)

### 3.5 断线重连（真实模式 + 独立 Broker）

拓扑：Web 订阅端 → 本机测试 Broker `127.0.0.1:18901`；合成发布器每 2 秒发三指标。

1. 正常连接：`state=connected`，订阅 `iot/environment/+`，持续收数。
2. 停止 Broker 约 6 秒：`state=disconnected`，
   `detail="连接断开：[WinError 10061] 由于目标计算机积极拒绝，无法连接。；4 秒后重连"`，
   `reconnects=2`；页面显示“已断开 · 自动重连”。
3. 重新启动同一端口 Broker：约 8 秒内恢复 `state=connected`，`reconnects=4`，
   订阅仍在，新的温度点从 19:54:54 起继续入库；曲线在断线区间留空后继续。

![Broker 中断](screenshots/subscriber-reconnect-outage.png)

![重连恢复](screenshots/subscriber-reconnect-restored.png)

说明：当前使用 MQTT clean session，断线期间 Broker 不补发离线消息，
因此曲线会出现与停机时长对应的空档；重连成功后只接收新消息，这是预期行为。

### 3.6 实时曲线交互（代码走查）

- 指标切换：温度 / 湿度 / 气压。
- 时间范围：5 分钟 / 15 分钟 / 60 分钟 / 全部。
- 悬停读数、暂停刷新、清空、CSV 导出。
- 曲线按 `observed_at` 的源时间轴绘制，不按浏览器接收时间。

## 4. 实现说明

### 4.1 桌面端

| 文件 | 职责 |
|---|---|
| `subscriber/gui.py` | 页面组装；三张 KPI 卡；三个 `PlotPanel`；容量 200/500/1000/2000 点切换；连接按钮触发 `Window.connect_mqtt(True, buffer.receive)` |
| `common/runtime_v08.py` | `BrokerSession` 管理 paho 客户端；`RecentBuffer` 线程安全缓存；`ConnectionState` 不可变状态快照 |
| `common/gui_v08.py` | 150 ms `QTimer` 轮询连接状态并调用 `refresh_view`；MQTT 回调不直接操作 Qt 控件 |
| `common/plot_v08.py` + `plot_math_v08.py` | 曲线绘制、缩放/平移/悬停、缺失值 `NaN` 断点 |

关键流程：

```text
paho loop 线程
  └─ on_message -> protocol_v02.decode -> RecentBuffer.receive(record)
       ├─ 同一 metric + observed_at 已存在：duplicates + 1，保留首值
       ├─ value is None：missing + 1，序列写入 None
       └─ revision + 1
Qt 主线程
  └─ QTimer 150ms -> snapshot(since=last_revision) -> 更新 KPI / 三条曲线 / 日志
```

重连：`reconnect_delay_set(min_delay=1, max_delay=15)`，`connect_async` + `loop_start`；
`on_disconnect` / `on_connect_fail` 将状态置为 `connecting`，paho 自动重试；
`on_connect` 成功后重新 `subscribe("iot/environment/#", qos=1)`。
断开时先解除客户端引用，再 `disconnect` + `loop_stop`，避免回调访问已销毁控件。

### 4.2 Web 仪表盘（可选入口）

| 文件 | 职责 |
|---|---|
| `subscriber/webapp/mqtt_codec.py` | MQTT 3.1.1 报文编解码 |
| `subscriber/webapp/mqtt_client.py` | Socket 线程、心跳、QoS 1、指数退避重连、重连后重订阅 |
| `subscriber/webapp/protocol.py` | v0.2 四字段严格解析；缺失值；课程旧格式兼容；kPa→hPa |
| `subscriber/webapp/store.py` | 每指标时间序列、同时间戳覆盖、缺失统计、抽稀、CSV |
| `subscriber/webapp/server.py` | HTTP API + SSE（snapshot / points / missing / log / stats） |
| `subscriber/webapp/web/app.js` | Canvas 实时曲线、范围过滤、悬停、暂停、消息流 |

Web 端使用 SSE 推送增量点，浏览器按 `observed_at` 二分插入并去重；
断线时页面保留已有曲线，状态条显示重连倒计时，恢复后继续追加。

## 5. 已知边界

- 内置 Broker 仅用于本机演示，不替代 Mosquitto；答辩联调应使用 A 的 Broker。
- Web 端数据只存内存，刷新页面后重新累积；长期存储由 D 的 SQLite 负责。
- clean session 下断线期间消息不补发；如需补发，需 Broker 持久会话或发布端重放。
- 桌面端 GUI 尚未在本验收机实跑，需在安装依赖的环境补一次窗口级复测。
- 公开仓库不提交课程原始数据、数据库、账号和本机路径。

## 6. 结论

订阅端 Web 入口的主题订阅、实时曲线、缺失值、断线重连与恢复收数已在本机实测通过；
桌面端状态层逻辑通过，GUI 窗口级验收待补。两项均不涉及新增功能。
