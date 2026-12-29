from dataclasses import dataclass, fields

import numpy as np
from scipy import signal


@dataclass(frozen=True)
class Config:
    low_hz: float = 2000
    high_hz: float = 15000
    order: int = 4
    smooth_ms: float = 1.5
    refractory_ms: float = 40
    threshold_db: float = 14
    peak_range_db: float = 13
    mad_scale: float = 5
    min_entropy: float = 0.36
    min_contrast_db: float = 6
    split_bursts: bool = True
    gap_s: float = 0.6
    min_clicks: int = 3
    max_clicks: int = 14
    max_duration_s: float = 2.5
    min_cluster_size: int = 5
    k: int = 2
    seed: int = 42

    def __post_init__(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if f.type is bool and type(v) is bool:
                continue
            if (
                f.type is bool
                or type(v) not in (int, float)
                or (f.type is int and type(v) is not int)
                or not np.isfinite(v)
                or v < 0
            ):
                raise ValueError(f"Invalid {f.name}")
        if not (
            self.min_entropy <= 1
            and 0 < self.low_hz < self.high_hz
            and 1 <= self.order <= 12
            and 0 < self.smooth_ms < self.refractory_ms < 1000 * self.gap_s
            and 3 <= self.min_clicks <= self.max_clicks
            and self.max_duration_s > 0
            and min(self.k, self.min_cluster_size) >= 2
        ):
            raise ValueError("Invalid filter, segmentation or clustering parameters")


def bandpass(x, sr, cfg):
    upper = min(cfg.high_hz, 0.475 * sr)
    if upper <= cfg.low_hz:
        raise ValueError(f"Sample rate {sr} Hz too low for {cfg.low_hz} Hz high-pass")
    sos = signal.butter(
        cfg.order, [cfg.low_hz, upper], btype="bandpass", fs=sr, output="sos"
    )
    return signal.sosfiltfilt(sos, x), upper


def spectrogram(x, sr):
    n = min(len(x), max(32, round(0.006 * sr)))
    f, t, z = signal.stft(x, fs=sr, nperseg=n, noverlap=n - n // 4)
    return f, t, 20 * np.log10(np.maximum(abs(z), 1e-10))
