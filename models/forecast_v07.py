"""Chronological validation, fixed-origin 24-hour forecasts and empirical intervals."""
from dataclasses import dataclass
import math

import numpy as np
import pandas as pd

HORIZON = 24
LAGS = (1, 2, 24, 48)
BASELINES = ("Persistence", "SeasonalNaive_24h")
CANDIDATES = ("LinearAR", "RidgeAR", "RidgeARClock")
DEFAULT_SPLITS = ("2014-05-03", "2014-05-17", "2014-05-24", "2014-06-09")
MODEL_LABELS = {
    "Persistence": "Persistence", "SeasonalNaive_24h": "Seasonal naive",
    "LinearAR": "Linear AR", "RidgeAR": "Ridge AR", "RidgeARClock": "Ridge AR + clock",
}


@dataclass(frozen=True)
class Fitted:
    name: str
    center: np.ndarray
    scale: np.ndarray
    coefficients: np.ndarray
    n: int


def prepare(series):
    if not isinstance(series.index, pd.DatetimeIndex) or series.index.tz is not None:
        raise ValueError("需要无时区的 DatetimeIndex 小时序列")
    if series.empty or series.index.has_duplicates:
        raise ValueError("小时序列为空或存在重复时间")
    series = series.sort_index().astype(float)
    if not (series.index == series.index.floor("h")).all():
        raise ValueError("小时索引必须整点对齐")
    if not np.isfinite(series.dropna().to_numpy()).all():
        raise ValueError("小时序列含非有限数值")
    return series.asfreq("h")


def features(series, clock=False):
    data = pd.DataFrame({f"lag_{lag}": series.shift(lag) for lag in LAGS})
    data["mean_24"] = series.shift(1).rolling(24, min_periods=24).mean()
    if clock:
        angle = 2 * np.pi * series.index.hour / 24.0
        data["sin_hour"] = np.sin(angle)
        data["cos_hour"] = np.cos(angle)
    return data


def fit(series, name, cutoff):
    """Fit only rows whose target hour is strictly before cutoff."""
    if name not in CANDIDATES:
        raise ValueError(f"未知模型：{name}")
    past = series.loc[series.index < cutoff]
    x = features(past, name == "RidgeARClock")
    train = x.assign(actual=past).dropna()
    if len(train) < 100:
        raise ValueError(f"{name} 训练样本不足：{len(train)}（至少 100）")
    y = train.pop("actual").to_numpy()
    x = train.to_numpy()
    center = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale == 0] = 1.0
    z = np.column_stack((np.ones(len(x)), (x - center) / scale))
    if name == "LinearAR":
        coef = np.linalg.lstsq(z, y, rcond=None)[0]
    else:
        # Fixed, predeclared ridge strength on standardized features; intercept unpenalized.
        penalty = np.eye(z.shape[1]) * 10.0
        penalty[0, 0] = 0.0
        coef = np.linalg.solve(z.T @ z + penalty, z.T @ y)
    return Fitted(name, center, scale, coef, len(y))


def recursive(seed, origin, model, horizon=HORIZON):
    """The only temperature input is the 48-hour seed preceding origin."""
    history = list(np.asarray(seed, dtype=float))
    if len(history) != 48 or not np.isfinite(history).all():
        raise ValueError("预测起点之前必须有连续 48 个有效小时")
    out = []
    for i in range(horizon):
        ts = origin + pd.Timedelta(hours=i)
        x = [history[-lag] for lag in LAGS] + [float(np.mean(history[-24:]))]
        if model.name == "RidgeARClock":
            angle = 2 * np.pi * ts.hour / 24.0
            x += [np.sin(angle), np.cos(angle)]
        z = np.r_[1.0, (np.array(x) - model.center) / model.scale]
        prediction = float(z @ model.coefficients)
        if not np.isfinite(prediction):
            raise ValueError(f"{model.name} 递归预测出现非有限值")
        history.append(prediction)
        out.append(prediction)
    return np.asarray(out)


def seed_at(series, origin):
    times = pd.date_range(origin - pd.Timedelta(hours=48), periods=48, freq="h")
    seed = series.reindex(times).to_numpy(dtype=float)
    return seed if np.isfinite(seed).all() else None


def block_predictions(seed, origin, fitted):
    preds = {
        BASELINES[0]: np.repeat(seed[-1], HORIZON),
        BASELINES[1]: seed[-24:].copy(),
    }
    for name, model in fitted.items():
        preds[name] = recursive(seed, origin, model)
    return preds


def daily_blocks(series, start, stop, fitted):
    """One forecast at midnight per day; no same-day actuals enter any forecast."""
    origins = pd.date_range(start, stop, freq="D", inclusive="left")
    frames = []
    for origin in origins:
        seed = seed_at(series, origin)
        if seed is None:
            continue
        times = pd.date_range(origin, periods=HORIZON, freq="h")
        frame = pd.DataFrame({"origin": origin, "observed_at": times,
                              "horizon": np.arange(1, HORIZON + 1),
                              "actual": series.reindex(times).to_numpy()})
        for name, prediction in block_predictions(seed, origin, fitted).items():
            frame[name] = prediction
        frames.append(frame)
    if not frames:
        raise ValueError(f"{start.date()} 至 {stop.date()} 无可用的 48 小时预测起点")
    return pd.concat(frames, ignore_index=True), len(origins)


def scores(frame, names):
    """All models are scored on exactly the same finite actual/prediction pairs."""
    columns = ["actual"] + list(names)
    keep = np.isfinite(frame[columns].to_numpy(dtype=float)).all(axis=1)
    valid = frame.loc[keep]
    if valid.empty:
        raise ValueError("没有共同有效评价样本")
    rows = []
    for name in names:
        error = valid[name] - valid["actual"]
        rows.append({
            "Model": name, "N": len(valid), "Days": valid["origin"].nunique(),
            "MAE": float(error.abs().mean()), "RMSE": float(np.sqrt((error**2).mean())),
            "Bias": float(error.mean()),
        })
    return pd.DataFrame(rows)


def check_splits(splits, series):
    stamps = [pd.to_datetime(s, format="%Y-%m-%d", errors="raise") for s in splits]
    if any(t.tzinfo is not None or t != t.normalize() for t in stamps):
        raise ValueError("分界日期必须为 YYYY-MM-DD")
    v, c, t, e = stamps
    if not series.index.min() < v < c < t < e:
        raise ValueError("需满足数据起点 < 验证起点 < 校准起点 < 测试起点 < 测试结束")
    if e - pd.Timedelta(hours=1) > series.index.max():
        raise ValueError("测试结束为不含该日的右端点，数据库必须覆盖至前一日 23:00")
    return stamps


def empirical_radius(errors, alpha):
    """Descriptive empirical absolute-error order statistic; no exchangeability claim."""
    x = np.sort(np.asarray(errors, dtype=float))
    x = x[np.isfinite(x)]
    if len(x) < 24:
        raise ValueError("校准有效误差不足 24 个")
    rank = math.ceil((len(x) + 1) * (1 - alpha))
    if rank > len(x):
        raise ValueError("校准样本不足以估计所选名义覆盖率的有限分位数")
    return float(x[rank - 1]), len(x)


def experiment(series, splits=DEFAULT_SPLITS, alpha=0.1):
    """Select using validation only; freeze the refitted model before calibration.

    The final test period is a retrospective benchmark, not a newly unseen dataset.
    """
    if not 0 < alpha < 1:
        raise ValueError("alpha 必须在 0 和 1 之间")
    series = prepare(series)
    val_start, cal_start, test_start, test_stop = check_splits(splits, series)

    candidates = {name: fit(series, name, val_start) for name in CANDIDATES}
    val, val_days = daily_blocks(series, val_start, cal_start, candidates)
    validation = scores(val, BASELINES + CANDIDATES)
    ranked = validation[validation["Model"].isin(CANDIDATES)].sort_values(
        ["MAE", "RMSE", "Model"]
    )
    selected = str(ranked.iloc[0]["Model"])

    frozen = fit(series, selected, cal_start)
    cal, cal_days = daily_blocks(series, cal_start, test_start, {selected: frozen})
    radius, cal_n = empirical_radius((cal[selected] - cal["actual"]).abs(), alpha)
    test, test_days = daily_blocks(series, test_start, test_stop, {selected: frozen})
    test_scores = scores(test, BASELINES + (selected,))
    test["lower"] = test[selected] - radius
    test["upper"] = test[selected] + radius
    eval_mask = test["actual"].notna()
    covered = test.loc[eval_mask, "actual"].between(test.loc[eval_mask, "lower"],
                                                   test.loc[eval_mask, "upper"])
    if covered.empty:
        raise ValueError("测试区间没有实际观测值")

    # Produce a horizon-by-horizon breakdown on the same test points.
    horizon_rows = []
    for h, group in test.groupby("horizon"):
        if group["actual"].notna().any():
            s = scores(group, BASELINES + (selected,))
            s.insert(0, "Horizon", h)
            horizon_rows.append(s)
    horizon_scores = pd.concat(horizon_rows, ignore_index=True)

    origin = series.index.max() + pd.Timedelta(hours=1)
    seed = seed_at(series, origin)
    future = pd.DataFrame(columns=["observed_at", "horizon", *BASELINES, selected, "lower", "upper"])
    if seed is not None:
        predictions = block_predictions(seed, origin, {selected: frozen})
        future = pd.DataFrame({
            "observed_at": pd.date_range(origin, periods=HORIZON, freq="h"),
            "horizon": np.arange(1, HORIZON + 1), **predictions,
        })
        future["lower"] = future[selected] - radius
        future["upper"] = future[selected] + radius

    interval = {
        "nominal": 1 - alpha, "radius": radius, "calibration_n": cal_n,
        "evaluation_n": int(covered.size), "coverage": float(covered.mean()),
        "width": 2 * radius,
        "calibration_days": int(cal.loc[cal["actual"].notna(), "origin"].nunique()),
    }
    meta = {
        "selected": selected, "fit_n": frozen.n,
        "validation_start": str(val_start), "calibration_start": str(cal_start),
        "test_start": str(test_start), "test_stop_exclusive": str(test_stop),
        "validation_origins": f"{val.origin.nunique()}/{val_days}",
        "calibration_origins": f"{cal.origin.nunique()}/{cal_days}",
        "test_origins": f"{test.origin.nunique()}/{test_days}",
        "future_origin": str(origin), "future_available": not future.empty,
        "observation_start": str(series.index.min()), "observation_end_hour": str(series.index.max()),
        "validation_candidate_training_n": {name: m.n for name, m in candidates.items()},
    }
    return {"validation": validation, "test_metrics": test_scores, "test": test,
            "calibration": cal, "validation_predictions": val, "future": future,
            "horizon_metrics": horizon_scores, "interval": interval, "meta": meta}


def one_step_experiment(series, splits=DEFAULT_SPLITS):
    """Reproduce the original v0.5 rolling one-hour experiment from SQLite.

    This is intentionally separate from the 24-hour fixed-origin evaluation.
    """
    series = prepare(series)
    _, _, cutoff, stop = check_splits(splits, series)
    fitted = fit(series, "LinearAR", cutoff)
    x = features(series)
    valid = x.notna().all(axis=1)
    predictions = pd.Series(np.nan, index=series.index)
    z = np.column_stack((np.ones(int(valid.sum())),
                         (x.loc[valid].to_numpy() - fitted.center) / fitted.scale))
    predictions.loc[valid] = z @ fitted.coefficients
    out = pd.DataFrame({"actual": series, "Persistence": series.shift(1),
                        "SeasonalNaive_24h": series.shift(24), "LinearAR": predictions})
    out = out.loc[(out.index >= cutoff) & (out.index < stop)].copy()
    out.insert(0, "origin", out.index.normalize())
    out.insert(1, "observed_at", out.index)
    out = out.reset_index(drop=True)
    return {"predictions": out, "metrics": scores(out, BASELINES + ("LinearAR",)),
            "fit_n": fitted.n}
