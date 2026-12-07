# 数据发布端（Publisher）

读取课程授权的三份 TXT 数据（temperature、humidity、pressure），经 MQTT 3.1.1
逐条回放。当前 GUI 为 v0.8 运行层，沿用至 v1.0.2。

- `gui.py`：目录选择、记录及缺失概览、前200条预览、发布间隔、暂停/恢复/停止、
  QoS 1 确认进度。
- `cli.py`：命令行回放，`--limit 0` 表示全部，`--interval` 单位为秒。
- 公共读取与编码：`common/data_reader.py`、`common/protocol_v02.py`。

```cmd
python -m publisher.gui
```

```cmd
python -m publisher.cli --data data/sample/release_v10 --limit 0 --interval 0.1
```

先连接并确认两个订阅者就绪，再发布。PUBACK 是 Broker 确认而非存储确认。
若发布中断，重新连接后可重放；分析数据库按参数与观测时间去重。
详见 [接口](../docs/interface_v02.md)、[发布与操作](../docs/release_v10.md)。
