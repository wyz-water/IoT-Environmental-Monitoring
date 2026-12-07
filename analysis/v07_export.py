"""Local CSV/PNG/Markdown exports. No broker access and no database writes."""
from pathlib import Path
import json

from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
import pandas as pd

from analysis.v07_data import METRICS, UNITS
from models.forecast_v07 import BASELINES


def csv(frame, path, index=False):
    frame.to_csv(path, encoding="utf-8-sig", index=index)


def save(fig, path):
    FigureCanvasAgg(fig)
    fig.savefig(path, dpi=160, bbox_inches="tight")
    fig.clear()


def forecast_plot(frame, names, path, title, interval=False):
    fig = Figure(figsize=(12, 4.6), layout="constrained")
    ax = fig.subplots()
    if not frame.empty:
        # Represent skipped prediction blocks as real gaps.
        chart = frame.set_index("observed_at").asfreq("h")
        if "actual" in chart:
            ax.plot(chart.index, chart.actual, label="Observed", linewidth=1.6)
        for name in names:
            ax.plot(chart.index, chart[name], label=name, linewidth=1.1)
        if interval:
            ax.fill_between(chart.index, chart.lower.to_numpy(dtype=float),
                            chart.upper.to_numpy(dtype=float), alpha=.15,
                            label="Empirical prediction interval")
        ax.legend(loc="best", fontsize=8)
    else:
        ax.text(.5, .5, "No forecast available", ha="center", transform=ax.transAxes)
    ax.set(title=title, xlabel="Observation time (source clock)", ylabel="Temperature (°C)")
    ax.grid(alpha=.22)
    fig.autofmt_xdate()
    save(fig, path)


def markdown_table(frame):
    columns = list(frame.columns)
    lines = ["| " + " | ".join(columns) + " |", "|" + "|".join(["---"] * len(columns)) + "|"]
    for row in frame.itertuples(index=False, name=None):
        cells = [f"{v:.4f}" if isinstance(v, (float, np.floating)) else str(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def export_history(bundle, directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    csv(bundle["rows"], out/"history_rows.csv")
    csv(bundle["stats"], out/"history_statistics.csv")
    csv(bundle["hourly"], out/"history_hourly.csv", index=True)
    fig = Figure(figsize=(11, 7), layout="constrained")
    axes = fig.subplots(3, 1, sharex=True)
    h = bundle["hourly"]
    for ax, metric in zip(axes, METRICS):
        ax.plot(h.index, h[metric], linewidth=1)
        ax.set_ylabel(f"{metric.title()} ({UNITS[metric]})")
        ax.grid(alpha=.2)
    axes[0].set_title("Hourly mean observations")
    axes[-1].set_xlabel("Observation time (source clock)")
    fig.autofmt_xdate()
    save(fig, out/"history_hourly.png")
    return out


def export_correlation(bundle, directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    matrix = bundle["corr"]
    csv(matrix, out/"pearson_matrix.csv", index=True)
    csv(bundle["aligned"], out/"complete_case_observations.csv", index=True)
    fig = Figure(figsize=(5.4, 4.5), layout="constrained")
    ax = fig.subplots()
    im = ax.imshow(np.ma.masked_invalid(matrix.to_numpy(dtype=float)),
                   vmin=-1, vmax=1, cmap="RdBu_r")
    ax.set_xticks(range(3), [m.title() for m in METRICS], rotation=20)
    ax.set_yticks(range(3), [m.title() for m in METRICS])
    for i in range(3):
        for j in range(3):
            v = matrix.iloc[i, j]
            ax.text(j, i, f"{v:.3f}" if np.isfinite(v) else "NA", ha="center", va="center",
                    color="white" if abs(v) > .65 else "#172B4D")
    fig.colorbar(im, ax=ax, label="Pearson r")
    ax.set_title(f"Complete-case Pearson correlation (N={bundle['n']})")
    save(fig, out/"pearson_heatmap.png")
    fig = Figure(figsize=(11, 3.6), layout="constrained")
    for ax, (x, y) in zip(fig.subplots(1, 3), [(METRICS[0], METRICS[1]),
                                                (METRICS[0], METRICS[2]),
                                                (METRICS[1], METRICS[2])]):
        ax.scatter(bundle["aligned"][x], bundle["aligned"][y], s=6, alpha=.25)
        ax.set(xlabel=f"{x.title()} ({UNITS[x]})", ylabel=f"{y.title()} ({UNITS[y]})")
        ax.grid(alpha=.2)
    save(fig, out/"correlation_scatter.png")
    return out


def export_forecast(result, single, directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    selected = result["meta"]["selected"]
    names = BASELINES + (selected,)
    for key, filename in [
        ("validation", "validation_metrics.csv"), ("test_metrics", "test_metrics_24h.csv"),
        ("validation_predictions", "validation_predictions.csv"),
        ("calibration", "calibration_predictions.csv"), ("test", "test_predictions_24h.csv"),
        ("horizon_metrics", "horizon_metrics.csv"), ("future", "future_24h.csv")
    ]:
        csv(result[key], out/filename)
    csv(pd.DataFrame([result["interval"]]), out/"interval_metrics_24h.csv")
    csv(single["metrics"], out/"one_step_metrics.csv")
    csv(single["predictions"], out/"one_step_predictions.csv")
    (out/"experiment_metadata.json").write_text(
        json.dumps(result["meta"], ensure_ascii=False, indent=2), encoding="utf-8")
    forecast_plot(result["test"], names, out/"test_24h.png",
                  "Daily fixed-origin 24-hour forecasts", interval=True)
    forecast_plot(result["future"], names, out/"future_24h.png",
                  "Next 24 hours after the last hourly bin", interval=True)
    forecast_plot(single["predictions"], BASELINES + ("LinearAR",),
                  out/"rolling_one_step.png", "Rolling one-hour forecasts")
    fig = Figure(figsize=(8, 4), layout="constrained")
    ax = fig.subplots()
    for name in names:
        h = result["horizon_metrics"].query("Model == @name")
        ax.plot(h.Horizon, h.MAE, marker=".", label=name)
    ax.set(xlabel="Forecast horizon (hours)", ylabel="MAE (°C)",
           title="Test MAE by forecast horizon")
    ax.legend()
    ax.grid(alpha=.2)
    save(fig, out/"mae_by_horizon.png")
    i = result["interval"]
    lines = [
        "# v0.7 温度预测实验", "",
        f"- 选定模型：{selected}（仅以验证期 MAE 选型，RMSE 与名称用于平局）",
        f"- 验证起点：{result['meta']['validation_start']}",
        f"- 校准起点：{result['meta']['calibration_start']}",
        f"- 测试期：[ {result['meta']['test_start']}, {result['meta']['test_stop_exclusive']} )",
        f"- 选定模型最终拟合样本数：{result['meta']['fit_n']}",
        f"- 可用起点 / 计划起点：验证 {result['meta']['validation_origins']}，"
        f"校准 {result['meta']['calibration_origins']}，测试 {result['meta']['test_origins']}",
        "", "## 1. 验证期模型比较（固定起点 24 小时）", "",
        markdown_table(result["validation"]), "",
        "## 2. 测试期模型比较（固定起点 24 小时）", "",
        markdown_table(result["test_metrics"]), "",
        "## 3. 经验预测区间", "",
        f"名义覆盖率 {i['nominal']:.1%}；校准样本 {i['calibration_n']} 个小时，"
        f"来自 {i['calibration_days']} 天；测试样本 {i['evaluation_n']} 个小时；"
        f"经验覆盖率 {i['coverage']:.1%}，平均区间宽度 {i['width']:.4f} °C。",
        "", "## 4. v0.5 滚动单步实验复现（对照，不与 24 小时指标混为一谈）", "",
        markdown_table(single["metrics"]), "",
        f"单步模型拟合样本数：{single['fit_n']}。", "",
        "## 5. 解释边界", "",
        "- 每日固定起点预测只使用起点之前连续48小时的实际温度；日内递归不使用当日真实值。",
        "- 所有模型使用共同有效评价点；历史不足的起点整日跳过，真实值缺失的小时不参与评分。",
        "- 原测试期已在 v0.5 被观察过；本次仍是回顾性比较，不是全新盲测。",
        "- 预测区间由校准期绝对误差合并估计，存在跨小时相关性，不构成严格覆盖保证。",
        "- 最后一小时均值视为数据快照中已结束的观测小时；下一日预测使用冻结模型，未用测试期重拟合。",
        f"- 未来24小时输出：{'可用' if result['meta']['future_available'] else '不可用（最近48小时存在缺失）'}。",
        "- 所有输出包含课程观测值或衍生数据，只在本地保存。", ""
    ]
    (out/"analysis_report.md").write_text("\n".join(lines), encoding="utf-8")
    return out
