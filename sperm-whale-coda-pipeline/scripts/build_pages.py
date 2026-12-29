"""Export the public CodaLab edition under the existing Project Ocean Pages site."""

import hashlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web"))

import server  # noqa: E402

DESTINATION = ROOT.parent / "docs" / "codalab"
STATIC = ROOT / "web" / "static"
CREDITS = """# Audio credits

Public playback copies from the [Dominica Sperm Whale Project dataset](https://huggingface.co/datasets/orrp/DSWP)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Orr Paradise, Pranav Muralikrishnan, Liangyuan Chen, Hugo Flores Garcia, Bryan Pardo,
Roee Diamant, David F. Gruber, Shane Gero and Shafi Goldwasser (2025).
[WhAM: Towards a Translative Model of Sperm Whale Vocalization](https://arxiv.org/abs/2512.02206).

Each dswp-N is derived from N.wav. The raw and bandpass-filtered versions
are mono 16-bit PCM, scaled together as needed to avoid clipping. The player
adjusts loudness and playback speed. The conversation exercise is an illustrative edit.
"""


def public_keys():
    manifest = server.rows(ROOT / "data/sources.csv")
    digests = {r["name"]: r["sha256"] for r in manifest if r["collection"] == "dswp"}
    keys = [f"dswp-{i}" for i in range(1, 101)]
    for key in keys:
        if key not in server.LIBRARY:
            raise FileNotFoundError("Run python scripts/download_data.py first")
        path, meta, *_ = server.LIBRARY[key]
        if (
            meta["collection"] != "dswp"
            or hashlib.sha256(path.read_bytes()).hexdigest() != digests[path.name]
        ):
            raise ValueError(f"Unexpected audio for {key}")
    return keys


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(
            json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            + "\n",
            encoding="utf-8",
        )


def export_recording(api, key):
    save(api / "detail" / f"{key}.json", server.detail(key))
    save(api / "thumb" / f"{key}.png", server.thumb(key))
    signals = {m: server.signal(key, m) for m in ("raw", "filtered")}
    peak = max(1.0, *(np.max(np.abs(x)) for x, _ in signals.values()))
    for mode, (x, sr) in signals.items():
        wav = io.BytesIO()
        sf.write(wav, x / peak, sr, format="WAV", subtype="PCM_16")
        save(api / "audio" / key / f"{mode}.wav", wav.getvalue())
        save(api / "spectrum" / key / f"{mode}.png", server.heatmap(key, mode))


def export_site(out):
    keys = public_keys()
    api = out / "api"
    save(api / "library.json", [server.summary(server.LIBRARY[k]) for k in keys])
    save(
        api / "report.json",
        {
            "validation": json.loads((server.DOC / "validation.json").read_text()),
            "reference": json.loads((server.DOC / "reference.json").read_text()),
            "snr": [server.typed(r) for r in server.rows(server.DOC / "snr.csv")],
        },
    )
    save(api / "pca.json", server.projection())
    for key in keys:
        export_recording(api, key)
    for name in (
        "app.js",
        "learn.js",
        "rhythm.js",
        "talk.js",
        "learn.css",
        "style.css",
        "logo.svg",
        "ocean.png",
    ):
        shutil.copyfile(STATIC / name, out / name)
    for src, dest in [("learn.html", "index.html"), ("index.html", "lab.html")]:
        html = (STATIC / src).read_text(encoding="utf-8")
        html = html.replace('<html lang="pl">', '<html lang="pl" data-static>')
        html = (
            html.replace('href="/lab', 'href="./lab.html')
            .replace('href="/', 'href="./')
            .replace('src="/', 'src="./')
        )
        (out / dest).write_text(html, encoding="utf-8")
    (out / "CREDITS.md").write_text(CREDITS, encoding="utf-8")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        export_site(Path(work))
        shutil.copytree(work, DESTINATION, dirs_exist_ok=True)
    print(f"Published static files to {DESTINATION}")
