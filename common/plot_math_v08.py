"""Pure numerical helpers for the Qt chart. Tested without a GUI."""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Trace:
    name: str
    x: np.ndarray
    y: np.ndarray
    color: str
    kind: str = "line"
    upper: np.ndarray | None = None

def trace(name, x, y, color, kind="line", upper=None):
    x, y = np.asarray(x, dtype=float).copy(), np.asarray(y, dtype=float).copy()
    if x.ndim != 1 or y.ndim != 1 or x.shape != y.shape:
        raise ValueError("trace requires matching 1-D arrays")
    hi = None if upper is None else np.asarray(upper, dtype=float).copy()
    if hi is not None and hi.shape != y.shape:
        raise ValueError("invalid interval")
    if kind not in ("line", "scatter", "band") or (kind == "band") != (hi is not None):
        raise ValueError("invalid trace kind")
    if kind != "scatter":
        order = np.argsort(x, kind="stable")
        x, y = x[order], y[order]
        if hi is not None:
            hi = hi[order]
    return Trace(name, x, y, color, kind, hi)

def finite_runs(mask):
    indices = np.flatnonzero(np.diff(np.r_[False, np.asarray(mask, dtype=bool), False]))
    return list(zip(indices[::2], indices[1::2]))

def padded_range(values, pad=.06, fallback=(0., 1.)):
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if not v.size:
        return fallback
    low, high = float(v.min()), float(v.max())
    if high == low:
        width = max(.5, abs(low)*.015)
        return low-width, high+width
    extra = (high-low)*pad
    return low-extra, high+extra

def data_xrange(traces):
    xs = [t.x[np.isfinite(t.x)] for t in traces]
    return padded_range(np.concatenate(xs) if xs else [], pad=0)

def data_yrange(traces, view):
    ys = []
    for t in traces:
        mask = (t.x >= view[0]) & (t.x <= view[1])
        if t.kind != "scatter" and len(t.x):
            # Include neighboring samples for segments entering the viewport.
            start = max(0, int(np.searchsorted(t.x, view[0], side="left"))-1)
            stop = min(len(t.x), int(np.searchsorted(t.x, view[1], side="right"))+1)
            mask[start:stop] = True
        ys.append(t.y[mask])
        if t.upper is not None:
            ys.append(t.upper[mask])
    values = np.concatenate(ys) if ys else np.array([])
    if not np.isfinite(values).any():
        full = [t.y for t in traces] + [t.upper for t in traces if t.upper is not None]
        values = np.concatenate(full) if full else np.array([])
    return padded_range(values)

def clamp_view(view, domain):
    low, high = domain
    width = min(max(view[1]-view[0], (high-low)/1000), high-low)
    start = min(max(view[0], low), high-width)
    return float(start), float(start+width)

def zoom_view(view, domain, factor, anchor):
    fraction = min(max(float(anchor), 0.), 1.)
    width = view[1]-view[0]
    new_width = min(max(width*factor, (domain[1]-domain[0])/1000), domain[1]-domain[0])
    at = view[0] + fraction*width
    return clamp_view((at-fraction*new_width, at+(1-fraction)*new_width), domain)

def nearest_point(traces, x, y, xspan, yspan, view):
    best = None
    for t in traces:
        if t.kind == "band":
            continue
        good = np.isfinite(t.x) & np.isfinite(t.y) & (t.x >= view[0]) & (t.x <= view[1])
        ix = np.flatnonzero(good)
        if not len(ix):
            continue
        dist = ((t.x[ix]-x)/xspan)**2 + ((t.y[ix]-y)/yspan)**2
        k = int(np.argmin(dist))
        i = ix[k]
        cand = (float(dist[k]), t.name, float(t.x[i]), float(t.y[i]), t.color)
        if best is None or cand[0] < best[0]:
            best = cand
    return best
