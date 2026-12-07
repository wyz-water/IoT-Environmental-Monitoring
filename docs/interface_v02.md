# 公共接口规范 v0.2（现行应用层协议）

适用源码版本 v1.0.2。应用层字段与 v0.2.0 以来保持一致。
旧映射消息方案见 [历史 v0.1 协议](mqtt-protocol.md)，不得与当前线上消息混用。

## 1. 原始文件接口

`common/data_reader.py` 提供 `read_observations(path, metric)` 与 `read_dataset(directory)`。
每个非空文本行是非空 JSON 对象，一个或多个原始时间戳对应一个数值，例如：

```json
{"2014-02-13T00:00:00":"2.0","2014-02-13T00:10:00":""}
```

允许 UTF-8 BOM、空行、有限数字和数值字符串；空白字符串和 null 转为缺失。
时间戳解析为无时区 `YYYY-MM-DDTHH:MM:SS`；同参数重复时间戳、布尔值、
空 JSON 对象、非对象及非有限值拒绝，解析异常含文件路径与行号。
全空文件仍返回空记录列表，不补造数据。目录读取三份指定 TXT 文件，
按 `(observed_at, metric)` 排序。输入映射是文件格式，不是 MQTT 载荷。

## 2. MQTT 传输接口

MQTT 3.1.1；本机默认 TCP 1883，可信局域网认证实例默认1884；
发布 QoS 1、retain=false；订阅 `iot/environment/#`，QoS 1。
两个读者使用独立客户端 ID。每个 PUBLISH 传输一条四字段 UTF-8 JSON 对象。

| metric | topic | unit |
|---|---|---|
| temperature | `iot/environment/temperature` | °C |
| humidity | `iot/environment/humidity` | % RH |
| pressure | `iot/environment/pressure` | hPa |

有效观测：

```json
{"metric":"temperature","observed_at":"2014-02-13T00:00:00","value":2.0,"quality_flag":"valid"}
```

缺失观测：

```json
{"metric":"humidity","observed_at":"2014-02-13T00:00:00","value":null,"quality_flag":"missing"}
```

| Field | Type | Validation |
|---|---|---|
| metric | string | 三个已定义参数之一，与 Topic 后缀完全一致 |
| observed_at | string | 规范无时区时间戳，精确到秒 |
| value | number or null | 有限数值（不含布尔值），缺失为 null |
| quality_flag | string | valid 与非空值对应，missing 与 null 对应 |

`common/protocol_v02.py` 的 `encode(record)` 返回 `(topic, payload)`；
`decode(topic, payload)` 检验字段集合、主题、时间戳及质量标记。
当前仅支持单记录对象，不支持批量数组或旧时间戳映射。

## 3. 存储与运行约定

`common/storage.py` 的 `initialize(conn)` 建表，`store(conn, record)` 返回是否实际插入。
连接由调用者在所属线程创建与关闭。`received_at` 按分析端 UTC 处理时间生成；
唯一键 `(metric, observed_at)`，冲突保留首次值。SQLite NULL 对应 missing，
不转换为零。详见 [总体设计](architecture.md)。

回放采用配置的固定消息间隔，PUBACK 只证明 Broker 确认；断线期间未保证补齐。
GUI 不在 MQTT 回调中操作控件。局域网使用认证与 ACL，客户端不保存密码，
当前无 TLS，仅可信测试局域网适用。

参考：OASIS MQTT Version 3.1.1 (2014-10-29)：
https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html
