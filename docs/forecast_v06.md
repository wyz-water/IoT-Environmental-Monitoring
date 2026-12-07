# Forecast v0.6：高级预测诊断与经验预测区间

> 历史独立诊断流程，当前仍保留用于复现实验。其校准方式与现行 v0.7 的独立校准期不同，见 [分析设计](analysis_v07.md)，不得混用两阶段指标。

## 1. 阶段目标

v0.6 承接 v0.5 残差诊断结果，新增残差时间依赖检验、分布诊断和经验预测区间评估。
本阶段不重新训练模型，不修改既有模型参数和数据集划分。

## 2. 方法

### 2.1 残差与 ACF

残差定义为：

`e_t = y_hat_t - y_t`

ACF 使用去均值残差计算样本自相关。图中虚线为近似参考界限 `±1.96/sqrt(N)`，
仅用于快速观察，不替代正式推断。

### 2.2 Ljung–Box 检验

对每个模型计算指定最大滞后阶数内的 Ljung–Box Q 统计量。
原假设为这些滞后阶数的自相关系数联合为零。程序默认使用 `lags=24`；
可通过命令行改为 48。p 值依赖 SciPy；未安装 SciPy 时仍输出 Q 统计量，但 p 值为 NA。

### 2.3 分布诊断

报告残差样本量、均值、标准差、偏度、超额峰度，以及 Jarque–Bera 统计量和 p 值。
Q-Q 图用于观察尾部偏离、偏斜及异常点。正态性检验不能单独决定预测模型优劣。

### 2.4 经验预测区间

默认名义覆盖率为 90%（`alpha=0.10`）。对每个模型分别执行：
1. 按观测时间排序；
2. 将有效预测-真实值配对的前 50% 作为校准集；
3. 计算校准集绝对残差的有限样本分位数；
4. 将后 50% 作为评估集，构造 `prediction ± q` 区间；
5. 统计评估集经验覆盖率、平均区间宽度和样本数。

该方法是时间顺序留出评估下的经验区间。由于时间序列误差可能相关或随时间变化，
不能将一次留出覆盖率视为长期、无条件的覆盖保证。

## 3. 运行

```cmd
python -m models.forecast_v06.report
```

```cmd
python -m models.forecast_v06.report --input results/forecast_temperature.csv --output-dir results/forecast_v06 --lags 48 --alpha 0.10 --calibration-fraction 0.5
```

参数：
- `--input`：v0.5 或原预测流程输出的 CSV。
- `--output-dir`：结果目录。
- `--lags`：ACF 和 Ljung–Box 最大滞后，必须小于有效样本数。
- `--alpha`：区间显著性水平；0.10 对应名义 90% 区间。
- `--calibration-fraction`：时间序列前段用于校准的比例，范围为 (0, 1)。

## 4. 输出文件

| 文件 | 内容 |
|---|---|
| `standardised_predictions.csv` | 标准化输入 |
| `forecast_residuals.csv` | 三个模型的残差 |
| `residual_acf.csv` | 各模型 ACF |
| `residual_tests.csv` | Ljung–Box 与分布统计 |
| `prediction_intervals.csv` | 评估段预测值、区间上下界及覆盖标记 |
| `interval_metrics.csv` | 名义覆盖率、经验覆盖率、平均宽度 |
| `residual_acf.png` | 残差自相关图 |
| `residual_qq.png` | 残差 Q-Q 图 |
| `prediction_intervals.png` | 评估段预测区间图 |
| `forecast_v06_report.md` | 自动生成的综合报告 |

## 5. 解释与报告规范

- p 值小于预设显著性水平表示数据与相应检验原假设不一致；不表示模型因果机制已被识别。
- ACF 超出参考界限是提示性证据，需结合 Ljung–Box 结果与时间序列背景解释。
- 区间越宽通常意味着不确定性越大；覆盖率与宽度应同时报告。
- 不应只凭 Jarque–Bera 检验或 Q-Q 图判定模型优劣。
- 模型比较应保持同一预测样本和评价口径；v0.6 不会自动挑选并覆盖生产模型。
