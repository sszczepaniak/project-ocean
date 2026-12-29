"""Robust local thresholds on short-time Teager energy."""

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import find_peaks


@dataclass
class Detection:
    indices: np.ndarray
    energy_db: np.ndarray
    threshold_db: np.ndarray


def tkeo(x):
    x = np.asarray(x, dtype=float)
    out = np.zeros_like(x)
    out[1:-1] = x[1:-1] ** 2 - x[:-2] * x[2:]
    return out


def detect(x, sr, cfg):
    energy = uniform_filter1d(
        np.maximum(tkeo(x), 0), max(1, round(sr * cfg.smooth_ms / 1000))
    )
    level = 10 * np.log10(np.maximum(energy, 1e-16))
    # Sample the envelope at ~1 ms for robust background statistics.
    step = max(1, sr // 1000)
    centers = np.arange(0, len(x), max(1, sr // 4))
    thresholds = []
    for i in centers:
        a = level[max(0, i - sr) : i + sr : step]
        med = np.median(a)
        mad = 1.4826 * np.median(abs(a - med))
        local_peak = level[max(0, i - sr) : i + sr].max()
        thresholds.append(
            max(
                med + max(cfg.threshold_db, cfg.mad_scale * mad),
                local_peak - cfg.peak_range_db,
            )
        )
    threshold = np.interp(np.arange(len(x)), centers, thresholds)
    peaks, _ = find_peaks(
        level,
        height=threshold,
        distance=max(1, round(sr * cfg.refractory_ms / 1000)),
        prominence=5,
    )
    # Reject sustained or tonal events using a short spectrum and local contrast.
    half = max(2, round(0.0015 * sr))
    surrounding = round(0.012 * sr)
    keep = []
    for i in peaks:
        pulse = x[max(0, i - half) : i + half]
        power = np.abs(np.fft.rfft(pulse * np.hanning(len(pulse)))) ** 2
        # Do not let extra ultrasonic bins penalize a 96 kHz recording.
        bins = max(2, 1 + round(max(22050, cfg.high_hz) * len(pulse) / sr))
        power = power[:bins]
        prob = power / max(power.sum(), 1e-30)
        entropy = -np.sum(prob * np.log(prob + 1e-16)) / np.log(len(power))
        contrast = level[i] - np.median(
            level[max(0, i - surrounding) : i + surrounding]
        )
        if entropy >= cfg.min_entropy and contrast >= cfg.min_contrast_db:
            keep.append(i)
    return Detection(np.array(keep, dtype=int), level, threshold)
