# 实时监测端（Subscriber）

独立订阅 `iot/environment/#`，不依赖分析端，也不向分析端转发消息。

- `gui.py`：最新观测、源时间、三参数实时曲线、交互缩放与平移、
  全图复位、有限缓存、日志及清空显示。
- `cli.py`：命令行显示已解码观测。
- `common/runtime_v08.py`：连接状态、线程安全缓存与回调。
- `webapp/`：可选的零依赖 Web 仪表盘，说明见 [webapp/README.md](webapp/README.md)。

```cmd
python -m subscriber.gui
```

每个参数最多缓存最近接收的 2000 个不同时间点，可选显示 200/500/1000/2000 点。
缺失保留，不转换成零。缓存内重复保持首次值，已淘汰的时间戳不再保证去重。
清空显示不影响分析数据库。自动重连不代表离线消息恢复。
详见 [GUI 设计](../docs/gui_v08.md) 及 [现行操作说明](../docs/release_v10.md)。
