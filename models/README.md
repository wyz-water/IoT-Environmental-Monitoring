# 温度预测与评价

现行分析端使用 `forecast_v07.py`。保留早期实验代码，以便复现历史结果而非混合不同评价口径。

| 模块 | 实验用途 |
|---|---|
| `forecast.py`、`evaluation.py`、`visualization.py` | 原始小时序列预测、误差评价及绘图 |
| `forecast_v05/` | 滚动单小时模型与残差诊断报告 |
| `forecast_v06/` | ACF、Ljung–Box、分布诊断及经验区间 |
| `forecast_v07.py` | 单小时复现；验证选型、固定起点 24 小时递归预测、独立校准与测试 |

```cmd
python -m analysis.v07_cli --db runtime/observations.db
```

v0.7 候选为 LinearAR、RidgeAR、RidgeARClock，比较 Persistence 与
SeasonalNaive_24h；验证 MAE 优先选型，校准期估计误差区间，测试模型冻结。
单小时与24小时预测的可用信息不同，不直接比较误差。未来输出从最后观测小时的下一小时开始，
不是当前天气预测。真实多步结果应从实际实验报告提取。

历史实验见 [v0.5](../docs/forecast_v05.md)、[v0.6](../docs/forecast_v06.md)，
现行算法见 [v0.7](../docs/analysis_v07.md)。
