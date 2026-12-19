# 温度预测与评价

现行分析端只使用 `forecast_v07.py`。它同时提供滚动单小时对照与每日固定起点
24 小时预测，各评价口径保持独立。

| 入口 | 用途 |
|---|---|
| `forecast_v07.one_step_experiment` | 滚动单小时复现，使用此前已取得的真实观测 |
| `forecast_v07.experiment` | 验证选型、独立校准、固定起点 24 小时递归预测与测试 |
| `analysis.v07_cli` | 从现有 SQLite 快照运行并导出完整实验结果 |

```cmd
python -m analysis.v07_cli --db runtime/observations.db
```

v0.7 候选为 LinearAR、RidgeAR、RidgeARClock，比较 Persistence 与
SeasonalNaive_24h；验证 MAE 优先选型，校准期估计误差区间，测试模型冻结。
单小时与24小时预测的可用信息不同，不直接比较误差。未来输出从最后观测小时的下一小时开始，
不是当前天气预测。真实多步结果应从实际实验报告提取。

算法、默认分界和经验区间的现行说明集中在 [总体设计](../docs/architecture.md)。
早期根目录预测脚本、v0.5 残差报告包和 v0.6 独立诊断包已从当前源码树移除，
其依赖 SciPy 也随之下线；滚动单小时指标仍可由上述现行入口复现。
