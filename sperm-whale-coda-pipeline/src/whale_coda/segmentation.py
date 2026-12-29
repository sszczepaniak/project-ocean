import numpy as np


def segments(times, cfg):
    """Preserve rejected trains for audit instead of splitting them arbitrarily."""
    times = np.asarray(times, dtype=float)
    if not len(times):
        return
    if not np.all(np.isfinite(times)) or np.any(np.diff(times) <= 0):
        raise ValueError("Expected strictly increasing timestamps")
    ici = np.diff(times)
    boundaries = ici >= cfg.gap_s - 1e-12
    if cfg.split_bursts:
        # Keep a dense burst separate from slower clicks that bridge the main gap.
        for i in np.flatnonzero((ici > 0.2) & ~boundaries):
            for side in (ici[max(0, i - 6) : i], ici[i + 1 : i + 7]):
                if (
                    len(side) == 6
                    and side.max() < 0.2
                    and ici[i] > 2.5 * np.median(side)
                ):
                    boundaries[i] = True
    for group in np.split(times, np.flatnonzero(boundaries) + 1):
        if len(group) < cfg.min_clicks:
            status = "too_short"
        elif len(group) > cfg.max_clicks or group[-1] - group[0] > cfg.max_duration_s:
            status = "long_train"
        else:
            status = "candidate"
        yield group, status
