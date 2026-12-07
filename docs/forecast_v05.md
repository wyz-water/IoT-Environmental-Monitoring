# Forecast v0.5：预测残差诊断阶段

> 历史诊断阶段；当前代码仍可复现该实验，但不等同于现行 GUI 的固定起点 24 小时预测。现行算法及入口见 [分析设计](analysis_v07.md)。

## 阶段定位

本阶段位于温度预测模型比较之后，使用既有预测输出开展残差诊断。
不修改既有数据读取、训练集/测试集划分及模型拟合过程。

## 输入

默认输入文件：

`results/forecast_temperature.csv`

模型列为：

- `Persistence`
- `SeasonalNaive_24h`
- `LinearAR`

时间列和真实值列由程序按常见列名识别；若无法识别，程序会输出可用列名并停止，不会静默填补。

## 诊断内容

1. 残差时间序列：检查误差是否随时间出现持续偏正、偏负或局部聚集。
2. 残差分布：观察分布形态、偏斜和尾部情况。
3. 预测值—实际值散点图：观察预测与理想一致线的偏离。
4. 滚动 MAE：观察模型误差在连续窗口中的变化。
5. 统计表：输出 N、MAE、RMSE、Bias、残差标准差、中位数、5%/95% 分位数及最大绝对误差。

残差统一定义为：

`residual = prediction - actual`

因此正 Bias 表示平均高估，负 Bias 表示平均低估。

## 运行

```cmd
python -m models.forecast_v05.report
```

可指定路径及滚动窗口：

```cmd
python -m models.forecast_v05.report --input results/forecast_temperature.csv --output-dir results/forecast_diagnostics --window 24
```

窗口单位是观测行数。只有在数据为规则小时序列时，24 行才对应 24 小时。

## 结果解释边界

残差均值接近零不代表误差一定较小；应结合 MAE、RMSE、分位数和时间序列图判断。
残差直方图不能单独证明正态性。滚动 MAE 是描述性诊断，不构成模型泛化能力的独立证明。
