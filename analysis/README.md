# 分析端（Analysis）

分析端独立订阅 Broker，将有效和缺失观测存入 SQLite，支持离线读取已有数据库。
默认数据库 `runtime/observations.db`（相对于客户端工作目录）。

| 文件 | 职责 |
|---|---|
| `gui.py` | 界面：历史查询、统计、相关性、单步与多步预测、导出 |
| `cli.py` | MQTT 接收及持久化 |
| `v07_data.py` | 只读快照、日期筛选、完整案例、小时均值 |
| `v07_cli.py` | 从数据库重现实验 |
| `v07_export.py` | CSV、PNG、Markdown 导出 |

```cmd
python -m analysis.gui
```

```cmd
python -m analysis.v07_cli --db runtime/observations.db
```

GUI 导出目录为 `results/analysis_v08/`；离线 CLI 默认 `results/analysis_v07/`。
数据库保留首次观测，缺失值存 NULL。预测需充分历史数据及合法时间分界，
合成演示样例不能支持完整预测实验。不要用已有库作为新回放完整性的唯一证据。

现行模型与实验设计见 [总体设计](../docs/architecture.md)。历史独立诊断包和旧
分析界面已按仓库瘦身记录移除；当前 `analysis.gui`、`analysis.v07_cli` 与
`models.forecast_v07` 是唯一维护入口。
