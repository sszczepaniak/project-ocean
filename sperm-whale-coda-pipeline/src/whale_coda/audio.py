"""One hydrophone channel at a time. Levels are digital, not calibrated SPL."""

from pathlib import Path

import numpy as np
import soundfile as sf


def db(value):
    return 20 * np.log10(np.maximum(value, 1e-12))


def read(path, channel=0, start=0.0, duration=None):
    if start < 0 or (duration is not None and duration <= 0):
        raise ValueError("Invalid time range")
    with sf.SoundFile(path) as f:
        sr = f.samplerate
        if not 0 <= channel < f.channels or round(start * sr) >= len(f):
            raise ValueError(f"{path}: missing channel or start outside recording")
        f.seek(round(start * sr))
        x = f.read(-1 if duration is None else round(duration * sr), always_2d=True)[
            :, channel
        ]
        if len(x) < 32 or not np.isfinite(x).all():
            raise ValueError(f"{path}: too short or non-finite audio")
        win = min(len(x), round(0.05 * sr))
        frames = x[: len(x) // win * win].reshape(-1, win)
        rms = np.sqrt(np.mean(frames**2, axis=1))
        meta = {
            "file": Path(path).name,
            "sample_rate": sr,
            "channels": f.channels,
            "channel": channel,
            "offset_s": round(start * sr) / sr,
            "duration_s": len(x) / sr,
            "source_duration_s": len(f) / sr,
            "rms_dbfs": float(db(np.sqrt(np.mean(x * x)))),
            "noise_p10_dbfs": float(db(np.percentile(rms, 10))),
            "peak_dbfs": float(db(abs(x).max())),
        }
    return x, sr, meta
