"""Offline regression checks for local CodaLab data and WAV import."""

import importlib.util
import io
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from whale_coda.evaluation import simulate

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("codalab_server", ROOT / "web/server.py")
viewer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(viewer)


def wav(samples, rate=44100):
    buf = io.BytesIO()
    sf.write(buf, samples, rate, format="WAV", subtype="FLOAT")
    return buf.getvalue()


def test_wav_import():
    x, t = simulate(-5, 42)
    meta = viewer.upload(wav(np.column_stack((x, np.zeros_like(x)))), "demo.wav")
    key = meta["id"]
    details = viewer.detail(key)
    json.dumps(details, allow_nan=False)
    assert meta["clicks"] == len(t)
    assert meta["candidates"] == 2
    assert len(details["waves"]["raw"]) == 1200
    assert all(r["file"] == "demo.wav" for r in details["codas"])
    for mode in ("raw", "filtered"):
        assert viewer.heatmap(key, mode).startswith(b"\x89PNG")
        assert sf.info(io.BytesIO(viewer.audio(key, mode))).frames == len(x)
    assert viewer.thumb(key).startswith(b"\x89PNG")


def test_upload_preconditions():
    for path in ("../bad.wav", "test.mp3"):
        with pytest.raises(ValueError):
            viewer.upload(wav(np.zeros(5000)), path)
    with pytest.raises(ValueError):
        viewer.upload(wav(np.zeros(4000), 4000), "bad.wav")
    with pytest.raises(ValueError):
        viewer.upload(wav(np.zeros(100)), "short.wav")


def test_catalog():
    for key, item in viewer.LIBRARY.items():
        path, meta, clicks, groups, codas = item
        assert path.name == meta["file"]
        assert len(clicks) == meta["clicks"] == sum(g["n_clicks"] for g in groups)
        assert len(codas) == meta["candidates"]
        assert viewer.record(key) == item


@pytest.mark.skipif("dswp-8" not in viewer.LIBRARY, reason="Download demo first")
def test_real_import_matches_precomputed():
    source = viewer.record("dswp-8")
    uploaded = viewer.upload(source[0].read_bytes(), "8.wav")
    item = viewer.detail(uploaded["id"])
    assert item["codas"][0]["family_hint"] == "1+1+3"
    np.testing.assert_allclose(
        item["codas"][0]["ici_s"], source[4][0]["ici_s"], atol=0.002
    )


@pytest.mark.parametrize(
    ("key", "n_peaks", "series"),
    [
        ("dswp-8", 5, 1),
        ("dswp-69", 4, 1),
        ("dswp-87", 5, 1),
        ("dswp-88", 3, 1),
        ("watkins-9420100L", 12, 3),
    ],
)
def test_listening_lessons(key, n_peaks, series):
    if key not in viewer.LIBRARY:
        pytest.skip("Download the audio library first")
    d = viewer.detail(key)
    times = np.array([c["time_s"] for c in d["clicks"]])
    assert len(times) == n_peaks and len(d["codas"]) == series
    assert (np.diff(times) > 0).all()
    for mode in ("raw", "filtered"):
        x, sr = sf.read(io.BytesIO(viewer.audio(key, mode)))
        assert 0 < times.min() < times.max() < len(x) / sr
        for t in times:
            region = x[int((t - 0.005) * sr) : int((t + 0.005) * sr)]
            assert np.max(np.abs(region)) > np.std(x)
    if key == "dswp-8":
        assert d["codas"][0]["family_hint"] == "1+1+3"
        assert np.min(np.diff(times)[:2]) > np.max(np.diff(times)[2:])
    if key == "dswp-87":
        assert d["codas"][0]["family_hint"] == "5R"
        assert np.ptp(np.diff(times)) < 0.03
