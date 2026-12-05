# 公共接口规范 v0.2.0

- MQTT 3.1.1；默认 TCP 1883；QoS 1；retain=false。
- Topic: `iot/environment/{metric}`；metric 为 temperature、humidity、pressure。
- 订阅端和分析端独立订阅 `iot/environment/#`，使用不同 client ID。
- UTF-8 JSON 单条消息示例（合成数据）：

```json
{"metric":"temperature","observed_at":"2014-01-01T00:00:00","value":2.0,"quality_flag":"valid"}
```

缺失值使用 JSON null，quality_flag 为 missing。单位依次为 ℃、% RH、hPa。
observed_at 为原始时间（时区未知），received_at 为分析端 UTC 接收时间。
公共函数见 common/data_reader.py、common/protocol_v02.py、common/storage.py。
数据库按 metric 与 observed_at 去重，首次记录优先；不覆盖冲突值。
SQLite 连接由调用者创建并在所属线程使用；数据库应放在被忽略的 runtime 目录。
回放按 observed_at 排序，同一时间点的三类记录依次发送；回放间隔可配置。
发布端需等待 QoS 1 确认，GUI 不得阻塞网络线程。分析端需记录解析失败与重复消息。
局域网部署使用认证及防火墙限制，不向公网暴露 1883；凭据不入库。
