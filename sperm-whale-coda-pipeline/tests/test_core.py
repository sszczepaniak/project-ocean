from pathlib import Path

import numpy as np
import pytest
import yaml
from sklearn.metrics import adjusted_rand_score

from whale_coda.clustering import classify, cluster, project
from whale_coda.detector import detect, tkeo
from whale_coda.dsp import Config, bandpass
from whale_coda.evaluation import match, simulate
from whale_coda.features import features, normalize
from whale_coda.segmentation import segments

ROOT = Path(__file__).resolve().parents[1]
C = Config()


def test_config_defaults():
    assert Config(**yaml.safe_load((ROOT / "config.yaml").read_text())) == C


@pytest.mark.parametrize(
    "bad",
    [
        {"order": 0},
        {"low_hz": 16000},
        {"gap_s": 0.01},
        {"min_clicks": 1},
        {"smooth_ms": -1},
        {"k": 1},
        {"split_bursts": "false"},
        {"seed": 2.2},
        {"min_entropy": 1.5},
    ],
)
def test_bad_configuration(bad):
    with pytest.raises(ValueError):
        Config(**bad)


def test_operator():
    np.testing.assert_array_equal(
        tkeo(np.array([2, 4, 8, -2], dtype="int16")), [0, 0, 72, 0]
    )


@pytest.mark.parametrize("sr", [22050, 44100, 96000])
def test_filter(sr):
    t = np.arange(sr) / sr
    target = np.sin(2 * np.pi * 6000 * t)
    y, upper = bandpass(target + 2 * np.sin(2 * np.pi * 300 * t), sr, C)
    assert upper < sr / 2
    assert np.std((y - target)[200:-200]) < 0.01


def test_rates_and_silence():
    with pytest.raises(ValueError, match="too low"):
        bandpass(np.zeros(500), 4000, C)
    assert not detect(np.zeros(44100), 44100, C).indices.size


@pytest.mark.parametrize("sr", [44100, 96000])
@pytest.mark.parametrize("echo", [True, False])
def test_echo_timing_and_segmentation(sr, echo):
    x, t = simulate(-5, 42, sr, echo)
    found = detect(bandpass(x, sr, C)[0], sr, C).indices / sr
    np.testing.assert_allclose(found, t, atol=0.002)
    assert [len(g) for g, _ in segments(found, C)] == [5, 5]


def test_tempo_invariance():
    f = features(np.array([2, 2.2, 2.4, 2.5, 2.6]))
    np.testing.assert_allclose(f["relative_ici"], normalize([4, 4, 2, 2]))
    with pytest.raises(ValueError):
        normalize([0, 2])


def test_train_status():
    times = np.r_[0, 0.1, 0.2, 0.8, 1.5 + np.arange(20) * 0.1]
    assert [s for _, s in segments(times, C)] == [
        "candidate",
        "too_short",
        "long_train",
    ]
    with pytest.raises(ValueError):
        list(segments([0, 0], C))
    assert not list(segments([], C))


def test_dense_sequence_near_slow_click():
    t = np.r_[0, 0.4 + np.arange(8) * 0.08]
    assert [len(g) for g, _ in segments(t, C)] == [1, 8]
    assert [len(g) for g, _ in segments(t, Config(split_bursts=False))] == [9]


def test_one_to_one_matching():
    assert len(match([0.1, 0.11], [0.1])) == 1
    assert len(match([0.1, 0.12], [0.085, 0.11])) == 2
    assert not match([0.1], [])
    assert not match([], [])


def test_models():
    x = np.array([[0.25] * 4, [0.34, 0.33, 0.17, 0.16]])
    rng = np.random.default_rng(42)
    a = normalize(np.repeat(x, 30, axis=0) + rng.normal(size=(60, 4)) * 0.004)
    labels = cluster(a, C)
    for partition in labels.values():
        assert adjusted_rand_score(np.repeat([0, 1], 30), partition) > 0.95
    assert project(a, "pca", 42).shape == (60, 2)
    assert all((partition == -2).all() for partition in cluster(x, C).values())


def test_reference_and_abstention():
    assert classify([0.25] * 4)[0] == "5R"
    assert classify([0.34, 0.33, 0.17, 0.16])[0] == "1+1+3"
    assert classify([0.08, 0.32, 0.3, 0.3])[0] == "2+3"
    assert classify([0.96, 0.02, 0.01, 0.01])[0] == "unknown"
    assert classify([0.5, 0.5]) == ("unsupported", None)
