"""Event matching, controlled impulse trains and noisy-signal experiments."""

import numpy as np
from scipy.optimize import linear_sum_assignment

from .detector import detect
from .dsp import bandpass


def match(truth, found, tolerance=0.02):
    # Prioritize the number of matches before minimizing absolute jitter.
    delta = np.abs(np.subtract.outer(truth, found))
    cost = np.where(delta <= tolerance, delta, (min(delta.shape) + 1) * tolerance + 1)
    i, j = linear_sum_assignment(cost)
    d = delta[i, j]
    return d[d <= tolerance].tolist()


def metrics(errors, n_true, n_detected):
    n = len(errors)
    return {
        "reference": n_true,
        "detected": n_detected,
        "matched": n,
        "precision": n / max(1, n_detected),
        "recall": n / max(1, n_true),
        "f1": 2 * n / max(1, n_true + n_detected),
        "median_abs_ms": float(np.median(errors) * 1000) if n else None,
    }


def simulate(snr, seed=0, sr=44100, echo=True):
    rng = np.random.default_rng(seed)
    t = np.arange(sr * 4) / sr
    x = np.zeros_like(t)
    times = np.array([0.4, 0.6, 0.8, 1, 1.2, 2.1, 2.44, 2.77, 2.94, 3.10])
    wave_t = np.arange(-round(0.002 * sr), round(0.002 * sr)) / sr
    for a in times:
        pulse = np.exp(-0.5 * (wave_t / 0.00028) ** 2) * np.sin(
            2 * np.pi * rng.uniform(4000, 11000) * wave_t
        )
        ix = round(a * sr) - len(pulse) // 2
        x[ix : ix + len(pulse)] += pulse
        if echo:
            ix += round(0.018 * sr)
            x[ix : ix + len(pulse)] += 0.45 * pulse
    noise = rng.standard_normal(len(x)) + 1.2 * np.sin(2 * np.pi * 340 * t)
    return x + noise * (np.linalg.norm(x) / np.linalg.norm(noise)) * 10 ** (
        -snr / 20
    ), times


def benchmark(cfg, repeats=12):
    rows = []
    for snr in range(-30, 1, 5):
        errors = []
        count = total = 0
        for seed in range(repeats):
            x, t = simulate(snr, seed)
            y, _ = bandpass(x, 44100, cfg)
            pred = detect(y, 44100, cfg).indices / 44100
            errors.extend(match(t, pred, 0.005))
            count += len(pred)
            total += len(t)
        rows.append(dict(snr_db=snr, **metrics(errors, total, count)))
    return rows
