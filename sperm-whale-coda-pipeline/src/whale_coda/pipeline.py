import csv
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import soundfile as sf

from . import visualization as viz
from .audio import read
from .clustering import classify, cluster, score
from .detector import detect
from .dsp import Config, bandpass
from .features import features
from .segmentation import segments

DEFAULT = Config()
HEADERS = {
    "clicks": "file click_id time_s energy_db above_threshold_db segment_id",
    "segments": "file segment_id start_s end_s n_clicks status",
    "codas": "file segment_id start_s end_s n_clicks duration_s ici_s relative_ici mean_s std_s cv family_hint distance",
    "clusters": "file segment_id n_clicks kmeans hdbscan",
}


def write_csv(path, rows, keys=None):
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys or list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {k: json.dumps(v) if isinstance(v, list) else v for k, v in row.items()}
            )


def analyze(path, cfg=DEFAULT, out=None, channel=0, start=0, duration=None):
    x, sr, meta = read(path, channel, start, duration)
    y, upper = bandpass(x, sr, cfg)
    meta.update(low_hz=cfg.low_hz, upper_hz=upper)
    d = detect(y, sr, cfg)
    times = d.indices / sr + meta["offset_s"]
    clicks, groups, codas = [], [], []
    for gid, (t, status) in enumerate(segments(times, cfg), 1):
        ids = {"file": meta["file"], "segment_id": gid}
        groups.append(
            dict(**ids, start_s=t[0], end_s=t[-1], n_clicks=len(t), status=status)
        )
        for sec in t:
            i = d.indices[len(clicks)]
            clicks.append(
                dict(
                    **ids,
                    click_id=len(clicks) + 1,
                    time_s=sec,
                    energy_db=d.energy_db[i],
                    above_threshold_db=d.energy_db[i] - d.threshold_db[i],
                )
            )
        if status == "candidate":
            vals = features(t)
            name, dist = classify(vals["relative_ici"])
            codas.append(dict(**ids, **vals, family_hint=name, distance=dist))
    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        sf.write(out / "filtered_audio.wav", y, sr, subtype="FLOAT")
        viz.signal_plots(out, x, y, sr, d, meta)
    meta.update(clicks=len(clicks), candidates=len(codas))
    return meta, clicks, groups, codas


def run(
    files,
    out,
    cfg=DEFAULT,
    channel=0,
    start=0,
    duration=None,
    plots=True,
    umap=False,
    batch=False,
):
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)
    metadata = []
    tables = {k: [] for k in HEADERS}
    for path in files:
        dest = out / "recordings" / path.name if batch else out
        m, *rows = analyze(path, cfg, dest if plots else None, channel, start, duration)
        metadata.append(m)
        for k, r in zip(("clicks", "segments", "codas"), rows, strict=True):
            tables[k].extend(r)
    if not metadata:
        raise ValueError("No WAV files found")
    candidates = tables["codas"]
    if plots:
        viz.rhythms(candidates, out)
    stats = {}
    for n in sorted({r["n_clicks"] for r in candidates}):
        rows = [r for r in candidates if r["n_clicks"] == n]
        x = np.array([r["relative_ici"] for r in rows])
        labels = cluster(x, cfg)
        stats[n] = {m: score(x, partition, cfg.seed) for m, partition in labels.items()}
        for i, r in enumerate(rows):
            tables["clusters"].append(
                dict(
                    file=r["file"],
                    segment_id=r["segment_id"],
                    n_clicks=n,
                    **{m: int(partition[i]) for m, partition in labels.items()},
                )
            )
        available = {
            m: partition for m, partition in labels.items() if np.any(partition != -2)
        }
        if plots and available:
            for method in ["pca", "umap"] if umap else ["pca"]:
                viz.clusters(
                    x,
                    available,
                    out / f"rhythm_clusters_{n}_{method}.png",
                    f"{n}-click candidates   /   {len(x)} sequences",
                    cfg.seed,
                    method,
                )
    for name, rows in tables.items():
        write_csv(out / f"{name}.csv", rows, HEADERS[name].split())
    write_csv(out / "metadata.csv", metadata)
    summary = {
        "config": asdict(cfg),
        "files": len(files),
        "counts": {k: len(v) for k, v in tables.items()},
        "clustering": stats,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary
