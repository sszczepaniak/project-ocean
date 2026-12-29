"""Loopback-only CodaLab viewer. Start from any directory with the pipeline venv."""

import argparse
import csv
import io
import json
import mimetypes
import os
import re
import secrets
import sys
import tempfile
import threading
from collections import OrderedDict
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import numpy as np
import soundfile as sf
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "web/static"
DOC = ROOT / "docs"
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mpl"))
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "2")

# The viewer runs from a checkout, with src and scripts on the local import path.
from whale_coda.audio import read  # noqa: E402
from whale_coda.dsp import Config, bandpass, spectrogram  # noqa: E402
from whale_coda.pipeline import analyze  # noqa: E402

LIMIT = 32 * 1024**2
LOCK = threading.RLock()
PROCESS = threading.BoundedSemaphore(2)
UPLOADS = OrderedDict()
DEFAULT = "watkins-9420100L"


def rows(path):
    with path.open(encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def typed(row):
    parsed = {}
    for key, value in row.items():
        try:
            parsed[key] = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            parsed[key] = value
    return parsed


def catalog():
    library = {}
    for row in rows(ROOT / "data/metadata.csv"):
        r = typed(row)
        name = r["file"]
        source = r["collection"]
        path = ROOT / "data/raw" / source / name
        if not path.is_file():
            continue
        key = f"{source}-{path.stem}"
        library[key] = (path, dict(r, id=key), [], [], [])
    for source in ("watkins", "dswp"):
        for i, kind in enumerate(("clicks", "segments", "codas"), 2):
            for row in rows(DOC / f"{source}_{kind}.csv"):
                key = f"{source}-{Path(row['file']).stem}"
                if key in library:
                    library[key][i].append(typed(row))
    return library


LIBRARY = catalog()


def summary(item):
    return dict(
        item[1],
        trains=[
            [
                click["time_s"]
                for click in item[2]
                if click["segment_id"] == coda["segment_id"]
            ]
            for coda in item[4]
        ],
        classified=any(
            r["family_hint"] not in ("unknown", "unsupported") for r in item[4]
        ),
    )


def order(meta):
    return (
        meta["id"] != DEFAULT,
        meta["collection"] != "watkins",
        -meta["candidates"],
        int(meta["file"][:-4]) if meta["collection"] == "dswp" else meta["file"],
    )


def upload(data, name):
    if (
        not name.lower().endswith(".wav")
        or len(name) > 150
        or any(c in name for c in "/\\\r\n\x00")
    ):
        raise ValueError("Wybierz plik z rozszerzeniem .wav.")
    with sf.SoundFile(io.BytesIO(data)) as f:
        if (
            f.format not in ("WAV", "WAVEX", "RF64")
            or not 1 <= f.channels <= 2
            or not 8000 <= f.samplerate <= 96000
        ):
            raise ValueError("Wymagany WAV mono lub stereo, 8–96 kHz.")
        if len(f) < 0.05 * f.samplerate:
            raise ValueError("Nagranie jest krótsze niż 50 ms.")
    key = "local-" + secrets.token_hex(12)
    with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
        tmp.write(data)
        tmp.flush()
        meta, *tables = analyze(tmp.name, duration=30)
    for table in tables:
        for row in table:
            row["file"] = name
    meta.update(file=name, id=key, collection="local")
    with LOCK:
        while (
            UPLOADS
            and sum(len(r[0]) for r in UPLOADS.values()) + len(data) > 96 * 1024**2
        ):
            UPLOADS.popitem(last=False)
        UPLOADS[key] = (data, meta, *tables)
    return summary((data, meta, *tables))


def record(key):
    with LOCK:
        return LIBRARY.get(key) or UPLOADS[key]


def signal(key, mode):
    source, meta, *_ = record(key)
    if isinstance(source, bytes):
        x, sr = sf.read(
            io.BytesIO(source),
            frames=round(meta["duration_s"] * meta["sample_rate"]),
            always_2d=True,
        )
        x = x[:, 0]
    else:
        x, sr, _ = read(source, duration=30)
    if mode == "filtered":
        x, _ = bandpass(x, sr, Config())
    return x, sr


def envelope(x, bins):
    group = np.linspace(0, len(x), min(len(x), bins), endpoint=False, dtype=int)
    amp = np.maximum.reduceat(np.abs(x), group)
    return (
        np.round((amp / max(float(amp.max()), 1e-10)) ** 0.56 * 255)
        .astype(int)
        .tolist()
    )


@lru_cache(maxsize=12)
def audio(key, mode):
    x, sr = signal(key, mode)
    out = io.BytesIO()
    sf.write(out, x, sr, format="WAV", subtype="FLOAT")
    return out.getvalue()


# Equal dB limits for the raw and filtered views. Time bins preserve brief peaks.
colors = np.array(
    [
        [4, 13, 35],
        [7, 22, 57],
        [9, 39, 85],
        [8, 69, 126],
        [5, 119, 164],
        [15, 188, 198],
        [114, 233, 208],
        [255, 227, 135],
        [255, 152, 64],
        [255, 249, 199],
    ]
)
palette = np.array(
    [np.interp(np.linspace(0, 9, 256), np.arange(10), v) for v in colors.T],
    dtype="uint8",
).T


@lru_cache(maxsize=12)
def field(key, mode):
    x, sr = signal(key, mode)
    f, _, z = spectrogram(x, sr)
    z = z[f <= 20000][::-1, :]
    return z.astype("float32")


def ceiling(key):
    return float(5 * np.ceil(float(field(key, "raw").max()) / 5))


@lru_cache(maxsize=18)
def heatmap(key, mode):
    z = field(key, mode)
    top = ceiling(key)
    pix = min(3600, z.shape[1])
    blocks = np.linspace(0, z.shape[1], pix, endpoint=False, dtype=int)
    peaks = np.maximum.reduceat(z, blocks, axis=1)
    img = np.clip((peaks - top + 60) * 255 / 60, 0, 255).astype("uint8")
    im = Image.fromarray(img)
    im.putpalette(palette.tobytes())
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@lru_cache(maxsize=160)
def thumb(key):
    x, sr = signal(key, "raw")
    # Pool spectral peaks along time and frequency for the small library preview.
    f, _, z = spectrogram(x, sr)
    z = z[f <= 16000][::-1]
    z = np.maximum.reduceat(
        z,
        np.linspace(0, z.shape[1], min(144, z.shape[1]), endpoint=False, dtype=int),
        axis=1,
    )
    top = float(z.max())
    img = np.clip((z - top + 52) * 255 / 52, 0, 255).astype("uint8")
    im = Image.fromarray(palette[img]).resize((120, 84))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@lru_cache(maxsize=1)
def projection():
    from build_reference import data

    from whale_coda.clustering import cluster, project

    x, y, _ = data()
    ids = cluster(x, Config(min_cluster_size=45))
    xy = project(x, "pca", 42)
    return {
        "points": np.round(xy, 5).tolist(),
        "rhythms": np.round(x, 5).tolist(),
        "labels": y.tolist(),
        "kmeans": ids["kmeans"].tolist(),
        "hdbscan": ids["hdbscan"].tolist(),
    }


def detail(key):
    _, meta, clicks, groups, codas = record(key)
    return dict(
        meta=meta,
        clicks=clicks,
        segments=groups,
        codas=codas,
        top=ceiling(key),
        waves={m: envelope(signal(key, m)[0], 1200) for m in ["raw", "filtered"]},
    )


class Handler(BaseHTTPRequestHandler):
    def send(self, data, content="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(data)))
        self.send_header(
            "Cache-Control",
            "private, max-age=900"
            if content.startswith(("image/", "audio/"))
            else "no-store",
        )
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        return self.headers.get("Host") in [
            f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")
        ]

    def do_GET(self):
        if not self.valid_host():
            return self.send({}, status=403)
        p = urlsplit(self.path).path
        try:
            if p in (
                "/",
                "/index.html",
                "/lab",
                "/app.js",
                "/style.css",
                "/logo.svg",
                "/learn.css",
                "/learn.js",
                "/ocean.png",
                "/rhythm.js",
                "/talk.js",
            ):
                page = {
                    "/": "learn.html",
                    "/index.html": "learn.html",
                    "/lab": "index.html",
                }
                path = STATIC / page.get(p, p[1:])
                return self.send(
                    path.read_bytes(),
                    mimetypes.guess_type(str(path))[0],
                )
            if p == "/api/library":
                return self.send(
                    sorted([summary(v) for v in LIBRARY.values()], key=order)
                )
            if p == "/api/report":
                return self.send(
                    {
                        "validation": json.loads((DOC / "validation.json").read_text()),
                        "reference": json.loads((DOC / "reference.json").read_text()),
                        "snr": [typed(r) for r in rows(DOC / "snr.csv")],
                    }
                )
            if p == "/api/pca":
                with LOCK:
                    return self.send(projection())
            match = re.fullmatch(
                r"/api/(detail|thumb|audio|spectrum)/([a-zA-Z0-9-]+)(?:/(raw|filtered))?",
                p,
            )
            if match:
                action, key, mode = match.groups()
                record(key)
                with PROCESS:
                    if action == "detail":
                        return self.send(detail(key))
                    if action == "thumb":
                        return self.send(thumb(key), "image/png")
                    if action == "audio" and mode:
                        return self.send(audio(key, mode), "audio/wav")
                    if action == "spectrum" and mode:
                        return self.send(heatmap(key, mode), "image/png")
            return self.send({}, status=404)
        except (KeyError, FileNotFoundError):
            return self.send(
                {"error": "Plik jest niedostępny. Wczytaj ponownie dane."}, status=404
            )
        except (ConnectionResetError, BrokenPipeError):
            pass

    def do_POST(self):
        if (
            not self.valid_host()
            or self.headers.get("Origin") != "http://" + self.headers.get("Host", "")
            or self.path != "/api/upload"
            or not self.headers.get("X-Wav-Name")
        ):
            return self.send({}, status=403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= LIMIT:
                return self.send(
                    {"error": "Plik musi mieć od 1 bajtu do 32 MB."}, status=413
                )
            with PROCESS:
                data = self.rfile.read(size)
                meta = upload(data, unquote(self.headers["X-Wav-Name"]))
                return self.send(meta)
        except (ValueError, RuntimeError, OverflowError):
            self.send(
                {
                    "error": "Nie można odczytać sygnału. Wybierz WAV mono lub stereo, 8–96 kHz, min. 50 ms."
                },
                status=400,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8787)
    opts = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", opts.port), Handler) as server:
        print(
            f"CodaLab  http://127.0.0.1:{server.server_port}  ({len(LIBRARY)} WAV)",
            flush=True,
        )
        server.serve_forever()
