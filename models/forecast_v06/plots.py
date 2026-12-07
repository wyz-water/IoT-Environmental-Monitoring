from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .diagnostics import MODEL_ALIASES


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_acf(acf_frame, output_dir):
    fig, axes = plt.subplots(len(MODEL_ALIASES), 1, figsize=(11, 8), sharex=True)
    for ax, model in zip(axes, MODEL_ALIASES):
        part = acf_frame[acf_frame["Model"] == model]
        if part.empty:
            continue
        bound = float(part["Reference_Bound"].iloc[0])
        ax.stem(part["Lag"], part["ACF"], linefmt="C0-", markerfmt="C0o",
                basefmt="k-")
        ax.axhline(0, color="black", linewidth=0.7)
        ax.axhline(bound, color="C3", linestyle="--", linewidth=0.8)
        ax.axhline(-bound, color="C3", linestyle="--", linewidth=0.8)
        ax.set_ylabel(model)
        ax.grid(True, alpha=0.2)
    axes[-1].set_xlabel("Lag (observations)")
    fig.suptitle("Residual autocorrelation functions")
    return _save(fig, Path(output_dir) / "residual_acf.png")


def plot_qq(residuals, output_dir):
    from statistics import NormalDist
    fig, axes = plt.subplots(1, len(MODEL_ALIASES), figsize=(15, 4.8))
    for ax, model in zip(axes, MODEL_ALIASES):
        x = residuals[f"{model}_residual"].dropna().to_numpy(dtype=float)
        x = np.sort(x)
        if len(x) > 2000:
            x = x[np.linspace(0, len(x)-1, 2000).astype(int)]
        probs = (np.arange(1, len(x)+1) - 0.5) / len(x)
        theoretical = np.array([NormalDist().inv_cdf(float(p)) for p in probs])
        ax.scatter(theoretical, x, s=9, alpha=0.55)
        if len(x):
            q1, q3 = np.quantile(x, [0.25, 0.75])
            t1, t3 = NormalDist().inv_cdf(0.25), NormalDist().inv_cdf(0.75)
            slope = (q3-q1)/(t3-t1) if t3 != t1 else 1
            intercept = q1 - slope*t1
            lo, hi = theoretical.min(), theoretical.max()
            ax.plot([lo, hi], [intercept+slope*lo, intercept+slope*hi],
                    color="C3", linestyle="--")
        ax.set_title(model)
        ax.set_xlabel("Theoretical normal quantiles")
        ax.grid(True, alpha=0.2)
    axes[0].set_ylabel("Observed residual quantiles (°C)")
    fig.suptitle("Residual Q-Q plots")
    return _save(fig, Path(output_dir) / "residual_qq.png")


def plot_intervals(intervals, output_dir):
    models = list(MODEL_ALIASES)
    fig, axes = plt.subplots(len(models), 1, figsize=(13, 9), sharex=False)
    for ax, model in zip(axes, models):
        part = intervals[intervals["model"] == model].sort_values("observed_at")
        if part.empty:
            continue
        ax.fill_between(part["observed_at"], part["lower"], part["upper"],
                        alpha=0.22, label="Prediction interval")
        ax.plot(part["observed_at"], part["actual"], linewidth=1.0,
                label="Observed")
        ax.plot(part["observed_at"], part["prediction"], linewidth=0.9,
                label="Predicted")
        ax.set_ylabel("Temperature (°C)")
        ax.set_title(model)
        ax.grid(True, alpha=0.2)
        ax.legend(loc="best")
    axes[-1].set_xlabel("Observation time")
    fig.suptitle("Chronological holdout prediction intervals")
    fig.autofmt_xdate()
    return _save(fig, Path(output_dir) / "prediction_intervals.png")


def generate_figures(acf, residuals, intervals, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    return [
        plot_acf(acf, output_dir),
        plot_qq(residuals, output_dir),
        plot_intervals(intervals, output_dir),
    ]
