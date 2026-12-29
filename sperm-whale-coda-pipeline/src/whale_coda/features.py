import numpy as np


def normalize(ici):
    v = np.asarray(ici, dtype=float)
    if not v.size or not np.all(np.isfinite(v)) or np.any(v <= 0):
        raise ValueError("Expected positive ICIs")
    return v / v.sum(axis=-1, keepdims=True)


def features(t):
    v = np.diff(t)
    return {
        "start_s": float(t[0]),
        "end_s": float(t[-1]),
        "n_clicks": len(t),
        "duration_s": float(v.sum()),
        "ici_s": v.tolist(),
        "relative_ici": normalize(v).tolist(),
        "mean_s": float(v.mean()),
        "std_s": float(v.std()),
        "cv": float(v.std() / v.mean()),
    }
