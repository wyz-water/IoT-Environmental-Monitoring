"""Qt-independent, noninteractive chart rendering for the history analysis GUI."""
from io import BytesIO

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib import dates as mdates

from analysis.v07_data import METRICS, UNITS

COLORS = {
    "temperature": "#E58A35", "humidity": "#3284D6", "pressure": "#159A8C",
    "actual": "#253954", "Persistence": "#D49129",
    "SeasonalNaive_24h": "#8A79B7", "LinearAR": "#148779",
    "RidgeAR": "#148779", "RidgeARClock": "#148779",
}


def figure(height=3.2):
    return Figure(figsize=(9.2, height), dpi=110, layout="constrained", facecolor="white")


def png(fig):
    """Produce an independent PNG byte string; no GUI backend or pyplot registry."""
    buf = BytesIO()
    canvas = FigureCanvasAgg(fig)
    canvas.print_png(buf)
    out = buf.getvalue()
    fig.clear()
    return out


def style(ax):
    ax.grid(alpha=.2)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=9)


def date_axis(ax):
    locator = mdates.AutoDateLocator(minticks=4, maxticks=8)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
    ax.set_xlabel("Observation time (source clock)")
    style(ax)


def empty(ax, text="No observations in the selected range"):
    ax.text(.5, .5, text, ha="center", va="center", transform=ax.transAxes,
            color="#64748B", fontsize=11)


def history_png(hourly):
    fig = figure(5.8)
    axes = fig.subplots(3, 1, sharex=True)
    for ax, metric in zip(axes, METRICS):
        if not hourly.empty and hourly[metric].notna().any():
            ax.plot(hourly.index, hourly[metric].to_numpy(dtype=float),
                    color=COLORS[metric], linewidth=1.3)
        else:
            empty(ax)
        ax.set_ylabel(f"{metric.title()}\n({UNITS[metric]})")
        style(ax)
    date_axis(axes[-1])
    fig.suptitle("Hourly mean observations")
    return png(fig)


def scatter_png(corr, x, y):
    fig = figure(3.65)
    ax = fig.subplots()
    aligned = corr["aligned"]
    if not aligned.empty:
        ax.scatter(aligned[x], aligned[y], s=8, alpha=.28, color="#3284D6",
                   linewidths=0)
    else:
        empty(ax, "No complete cases")
    r = corr["corr"].loc[x, y]
    text = f"{r:.4f}" if np.isfinite(r) else "NA"
    ax.set(xlabel=f"{x.title()} ({UNITS[x]})", ylabel=f"{y.title()} ({UNITS[y]})",
           title=f"Pearson r = {text} | N = {corr['n']:,}")
    style(ax)
    return png(fig)


def forecast_png(frame, names, title, interval=False):
    fig = figure(3.0)
    ax = fig.subplots()
    if frame.empty:
        empty(ax, "No forecast available")
    else:
        chart = frame.set_index("observed_at").sort_index().asfreq("h")
        if interval:
            ax.fill_between(chart.index, chart.lower.to_numpy(dtype=float),
                            chart.upper.to_numpy(dtype=float), color="#148779",
                            alpha=.14, label="Empirical interval")
        if "actual" in chart:
            ax.plot(chart.index, chart.actual.to_numpy(dtype=float), label="Observed",
                    color=COLORS["actual"], linewidth=1.6)
        for name in names:
            ax.plot(chart.index, chart[name].to_numpy(dtype=float), label=name,
                    color=COLORS.get(name, "#148779"), linewidth=1.2)
        ax.legend(loc="best", fontsize=8, ncol=2)
    ax.set(title=title, ylabel="Temperature (°C)")
    date_axis(ax)
    return png(fig)


def horizon_png(frame, names):
    fig = figure(2.65)
    ax = fig.subplots()
    for name in names:
        part = frame.loc[frame["Model"] == name]
        ax.plot(part.Horizon, part.MAE, label=name, color=COLORS.get(name, "#148779"),
                marker=".", linewidth=1.5)
    ax.legend(loc="best", fontsize=8)
    ax.set(xlabel="Forecast horizon (hours)", ylabel="MAE (°C)", title="MAE by forecast horizon")
    ax.set_xticks([1, 4, 8, 12, 16, 20, 24])
    style(ax)
    return png(fig)
