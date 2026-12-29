"""Integrity checks for the public copy served from a GitHub Pages subpath."""

import json
import re
from pathlib import Path

import pytest
import soundfile as sf
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT.parent / "docs/codalab"
API = PAGES / "api"
pytestmark = pytest.mark.skipif(not PAGES.exists(), reason="Standalone source checkout")


def test_pages_entry_points():
    for name in ("index.html", "lab.html"):
        html = (PAGES / name).read_text()
        assert "data-static" in html
        for url in re.findall(r'(?:href|src)="([^"]+)"', html):
            if url.startswith(("https://", "#")):
                continue
            assert url.startswith("./") and (PAGES / url.split("#")[0]).exists(), url
    for name in (
        "app.js",
        "learn.js",
        "talk.js",
        "rhythm.js",
        "style.css",
        "learn.css",
    ):
        assert (PAGES / name).read_bytes() == (ROOT / "web/static" / name).read_bytes()
    for name in ("pca.json", "report.json"):
        assert json.loads((API / name).read_text())


def test_public_audio_and_spectra():
    library = json.loads((API / "library.json").read_text())
    ids = {f"dswp-{i}" for i in range(1, 101)}
    assert len(library) == len(ids)
    assert {row["id"] for row in library} == ids
    assert {f.relative_to(API).as_posix() for f in PAGES.rglob("*.wav")} == {
        f"audio/{key}/{mode}.wav" for key in ids for mode in ("raw", "filtered")
    }
    for row in library:
        key = row["id"]
        d = json.loads((API / "detail" / f"{key}.json").read_text())
        assert len(d["clicks"]) == row["clicks"]
        assert len(row["trains"]) == len(d["codas"])
        for times, coda in zip(row["trains"], d["codas"], strict=True):
            assert times == [
                c["time_s"]
                for c in d["clicks"]
                if c["segment_id"] == coda["segment_id"]
            ]
            assert len(times) == coda["n_clicks"]
            assert times == sorted(set(times))
        with Image.open(API / "thumb" / f"{key}.png") as im:
            im.verify()
        for mode in ("raw", "filtered"):
            info = sf.info(API / "audio" / key / f"{mode}.wav")
            assert info.duration == pytest.approx(row["duration_s"])
            assert info.samplerate == row["sample_rate"]
            with Image.open(API / "spectrum" / key / f"{mode}.png") as im:
                im.verify()
