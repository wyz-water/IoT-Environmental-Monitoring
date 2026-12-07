# 原始数据审计报告 v0.2.0

> 既有课程数据审计结果，保留原始统计精度。v1.0.2 源码维护未获得真实课程文件，未重新计算下列数值。复现需使用授权数据与 `python -m scripts.audit_v02`。

数据来源：课程提供的 temperature.txt、humidity.txt、pressure.txt。原始数据不随本包分发。

观测范围：2014-02-13 00:00:00 至 2014-06-08 23:50:00；共 8222 个不同时间戳，完整三参数时间点 8203 个。原始时间戳未提供时区。

## 描述统计

| metric      |   count |      mean |     std |   min |   25% |   50% |   75% |   max |
|:------------|--------:|----------:|--------:|------:|------:|------:|------:|------:|
| humidity    |    8207 |   71.1579 | 16.1323 |    12 |    61 |    75 |    84 |   100 |
| pressure    |    8203 | 1013.64   |  9.5155 |   986 |  1007 |  1014 |  1020 |  1038 |
| temperature |    8207 |    9.0612 |  4.8306 |    -3 |     5 |     8 |    12 |    25 |

## 缺失与采样

每项原始记录数：{'humidity': 8222, 'pressure': 8222, 'temperature': 8222}。
数值缺失：{'humidity': 15, 'pressure': 19, 'temperature': 15}。
相邻时间差计数：{Timedelta('0 days 00:30:00'): 2755, Timedelta('0 days 00:10:00'): 2712, Timedelta('0 days 00:20:00'): 2708, Timedelta('0 days 00:40:00'): 10, Timedelta('0 days 00:50:00'): 5, Timedelta('0 days 01:00:00'): 5, Timedelta('0 days 01:30:00'): 5, Timedelta('0 days 01:50:00'): 4, Timedelta('0 days 01:20:00'): 3, Timedelta('0 days 02:00:00'): 2, Timedelta('0 days 00:19:00'): 2, Timedelta('0 days 03:20:00'): 1, Timedelta('0 days 03:00:00'): 1, Timedelta('0 days 00:05:00'): 1, Timedelta('0 days 00:25:00'): 1, Timedelta('0 days 00:08:00'): 1, Timedelta('0 days 00:02:00'): 1, Timedelta('0 days 01:10:00'): 1, Timedelta('0 days 00:11:00'): 1, Timedelta('0 days 00:01:00'): 1, Timedelta('0 days 04:00:00'): 1}。
小时均值序列共 2784 小时，缺失小时：{'humidity': 16, 'pressure': 16, 'temperature': 16}。
空字符串转为 NULL，不填零；不存在的时间点不伪造原始观测。

## 完整案例 Pearson 相关矩阵

| metric      |   humidity |   pressure |   temperature |
|:------------|-----------:|-----------:|--------------:|
| humidity    |     1      |    -0.2748 |       -0.5328 |
| pressure    |    -0.2748 |     1      |        0.0854 |
| temperature |    -0.5328 |     0.0854 |        1      |

相关性不代表因果关系，未控制日周期及季节趋势。

## 预测基准

温度小时序列 lag-1 / lag-24 自相关：0.9817 / 0.8591。
训练及验证：2014-02-13 至 2014-05-23；测试：2014-05-24 至 2014-06-08。
早期小时预测的 SeasonalNaive_24h 基准使用前一日同小时的观测（lag 24）；仅评价预测和真实值均存在的小时。该结果为历史实验记录，不作为 v0.7 固定起点多模型共同样本的实测结果。
有效评价点 384，MAE 2.1966 ℃，RMSE 2.7209 ℃。
其他模型须使用相同信息截止时间及评价点；禁止利用测试未来值填补训练数据。
