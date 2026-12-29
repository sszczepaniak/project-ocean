import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from whale_coda.cli import main
from whale_coda.evaluation import simulate
from whale_coda.pipeline import analyze

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"


def invoke(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["whale-coda", *map(str, args)])
    main()


def test_batch(tmp_path, monkeypatch):
    x, _ = simulate(-5)
    sf.write(tmp_path / "a.WAV", np.c_[np.zeros_like(x), x], 44100)
    sf.write(tmp_path / "b.wav", np.c_[np.zeros_like(x), x], 44100)
    out = tmp_path / "out"
    invoke(
        monkeypatch,
        "batch",
        tmp_path,
        "--output",
        out,
        "--channel",
        1,
        "--no-plots",
        "--start",
        0.2,
        "--duration",
        1.4,
    )
    summary = json.loads((out / "summary.json").read_text())
    assert summary["counts"]["codas"] == 2
    with (out / "codas.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert abs(float(rows[0]["start_s"]) - 0.4) < 0.002
    assert len(json.loads(rows[0]["relative_ici"])) == 4
    with pytest.raises(ValueError):
        analyze(tmp_path / "b.wav", channel=2)


def test_silent_wav(tmp_path, monkeypatch):
    source = tmp_path / "empty.wav"
    sf.write(source, np.zeros(22050), 22050)
    out = tmp_path / "out"
    invoke(monkeypatch, "analyze", source, "-o", out)
    assert len((out / "codas.csv").read_text().splitlines()) == 1
    assert (out / "spectrogram_comparison.png").stat().st_size > 10000
    assert sf.info(out / "filtered_audio.wav").frames == 22050


def test_no_input(tmp_path, monkeypatch):
    with pytest.raises(SystemExit) as exc:
        invoke(monkeypatch, "batch", tmp_path, "-o", tmp_path / "out")
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "path",
    sorted((RAW / "watkins").glob("*.wav")) + sorted((RAW / "dswp").glob("*.wav")),
    ids=lambda p: p.name if isinstance(p, Path) else "missing",
)
def test_real_recording(path):
    m, clicks, groups, codas = analyze(path, duration=30)
    assert 1 <= m["duration_s"] <= 30
    assert len(clicks) == sum(s["n_clicks"] for s in groups)
    assert all(0 <= c["time_s"] < m["duration_s"] for c in clicks)
    for r in codas:
        assert sum(r["relative_ici"]) == pytest.approx(1)
        assert len(r["ici_s"]) == r["n_clicks"] - 1
    if path.name == "9420100L.wav":
        assert [r["n_clicks"] for r in codas] == [4, 4, 4]
        np.testing.assert_allclose(
            [r["start_s"] for r in codas], [1.30, 7.67, 13.89], atol=0.02
        )
    if path.name == "8.wav":
        assert codas[0]["family_hint"] == "1+1+3"
        np.testing.assert_allclose(
            [c["time_s"] for c in clicks], [0.50, 0.86, 1.20, 1.35, 1.51], atol=0.02
        )
