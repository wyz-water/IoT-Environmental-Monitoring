# MQTT 应用层通信规范（历史 v0.1）

> 历史设计记录。此处的时间戳映射不是现行 MQTT Payload；v0.2 及后续版本以 [公共接口规范](interface_v02.md) 为准。以下原文仅用于追踪设计演进。

协议版本 MQTT 3.1.1。默认本机地址 127.0.0.1，TCP 1883。

| 数据 | Topic | 单位 |
|---|---|---|
| 温度 | iot/environment/temperature | °C |
| 湿度 | iot/environment/humidity | % RH |
| 气压 | iot/environment/pressure | hPa |

订阅全部数据：`iot/environment/#`。默认 QoS 1，retain=false，各客户端使用不同 Client ID。QoS 1 可能重复投递，存储端应去重。

## Payload

UTF-8 JSON，沿用课程给出的时间戳到数值的映射格式。以下为合成示例：

```json
{"2026-01-01T08:00:00":"23.5"}
```

支持单条或多条映射。发布端默认逐条发送，订阅端应支持批量解析。时间戳表示原始观测时间，不替换为发送时间；接收时间单独记录。原始时区尚未确认，不自行假定 UTC。

原始文件格式、数值精度、采样间隔和异常处理规则须在数据检查后复核。本规范属于小组拟定的应用层约定，不是 MQTT 标准规定的业务数据格式。

参考：OASIS MQTT Version 3.1.1 (2014-10-29).
https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html
