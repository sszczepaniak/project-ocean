"""Re-run real recordings, visual audit, controls and reproducible benchmark figures."""

import argparse
import csv
import json
import shutil
from collections import Counter, defaultdict

import numpy as np
from build_reference import ROOT, build, data
from threadpoolctl import threadpool_limits

from whale_coda import visualization as viz
from whale_coda.clustering import cluster
from whale_coda.dsp import Config
from whale_coda.evaluation import benchmark, match, metrics
from whale_coda.pipeline import analyze, run, write_csv

DOC = ROOT / "docs"
FIG = DOC / "figures"
RAW = ROOT / "data/raw"
OUT = ROOT / "results"
REPOS = ROOT.parent / "repos"


def table(p):
    with p.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def audit(dataset, marks):
    detections = defaultdict(list)
    for r in table(OUT / dataset / "clicks.csv"):
        detections[r["file"]].append(float(r["time_s"]))
    candidates = table(OUT / dataset / "codas.csv")
    refs = defaultdict(list)
    stop = {}
    for row in table(ROOT / "data/reference" / marks):
        file = row["file"]
        stop[file] = float(row.get("end_s", "inf"))
        refs[file].append([float(v) for v in row["seconds"].split()])
    all_errors = []
    n_true = n_found = 0
    details = {}
    for file, groups in refs.items():
        truth = [sec for group in groups for sec in group]
        found = [t for t in detections[file] if t < stop[file]]
        errors = match(truth, found, 0.02)
        n_true += len(truth)
        n_found += len(found)
        all_errors.extend(errors)
        details[file] = metrics(errors, len(truth), len(found))
        if dataset == "watkins":
            spans = [
                (float(c["start_s"]), float(c["end_s"]))
                for c in candidates
                if c["file"] == file
            ]
            details[file]["marked_trains"] = len(groups)
            details[file]["both_endpoints_within_20ms"] = sum(
                any(abs(a - g[0]) <= 0.02 and abs(b - g[-1]) <= 0.02 for a, b in spans)
                for g in groups
            )
    return {"pooled": metrics(all_errors, n_true, n_found), "by_file": details}


def controls():
    pam = REPOS / "02-bioacoustics-pam"
    paths = [
        pam / "PAMGuard/src/Resources/exampleSounds/dolphin_whistle.wav",
        pam / "Triton/Extras/humpback.wav",
    ]
    cetipath = REPOS / "01-ceti-whale-ai/coda-vowel-phonology/codamd.csv"
    if cetipath.exists():
        records = table(cetipath)
        rows = []
        for name, n in Counter(r["codatype"] for r in records).most_common():
            durations = [float(r["Duration"]) for r in records if r["codatype"] == name]
            rows.append(
                {
                    "codatype": name,
                    "n": n,
                    "median_duration_s": float(np.median(durations)),
                }
            )
        write_csv(DOC / "ceti_summary.csv", rows)
    return [analyze(p)[0] for p in paths if p.exists()]


def overview():
    inventory = []
    counts = {}
    for collection in ["watkins", "dswp"]:
        folder = OUT / collection
        metadata = table(folder / "metadata.csv")
        codas = table(folder / "codas.csv")
        counts[collection] = {
            "files": len(metadata),
            "seconds": sum(float(r["duration_s"]) for r in metadata),
            "peaks": sum(int(r["clicks"]) for r in metadata),
            "candidates": len(codas),
            "files_with_candidates": sum(int(r["candidates"]) > 0 for r in metadata),
            "families": dict(Counter(r["family_hint"] for r in codas)),
        }
        for r in metadata:
            inventory.append(dict(collection=collection, **r))
        for name in [
            "codas.csv",
            "clicks.csv",
            "segments.csv",
            "clusters.csv",
            "summary.json",
        ]:
            shutil.copyfile(folder / name, DOC / (collection + "_" + name))
    write_csv(ROOT / "data/metadata.csv", inventory)
    counts["watkins_visual"] = audit("watkins", "field_marks.csv")
    counts["dswp_visual"] = audit("dswp", "visual_marks.csv")
    counts["dswp_extra_visual"] = audit("dswp", "extra_marks.csv")
    counts["other_species_examples"] = controls()
    (DOC / "validation.json").write_text(json.dumps(counts, indent=2) + "\n")


def snr_plot():
    with threadpool_limits(limits=1):
        rows = benchmark(Config())
    write_csv(DOC / "snr.csv", rows)
    fig, (ax,) = viz.figure(
        "Synthetic detection   /   ten pulses, echo and mixed noise",
        height=4.2,
        width=9,
    )
    for key, c, marker in [
        ("precision", viz.GOLD, "s"),
        ("recall", viz.TEAL, "o"),
        ("f1", viz.INK, "x"),
    ]:
        ax.plot(
            [r["snr_db"] for r in rows],
            [r[key] if key != "precision" or r["detected"] else np.nan for r in rows],
            label=key.capitalize(),
            color=c,
            marker=marker,
            lw=2,
            ms=8,
            fillstyle="none",
        )
    ax.set(xlabel="Whole-recording SNR (dB)", ylabel="Score", ylim=(-0.06, 1.08))
    ax.legend(loc="center left", frameon=False)
    viz.save(fig, FIG / "evaluation.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--umap", action="store_true")
    args = parser.parse_args()
    FIG.mkdir(exist_ok=True, parents=True)
    build()
    x, y, _ = data()
    cfg = Config(min_cluster_size=45)
    partition = cluster(x, cfg)
    partition["kmeans_3"] = cluster(x, Config(k=3, min_cluster_size=45))["kmeans"]
    fig, (ax,) = viz.figure(
        "Five-click rhythms   /   examples nearest each cluster mean", height=4.5
    )
    names = []
    for method, key in [
        ("K-Means (k = 2)", "kmeans"),
        ("K-Means (k = 3)", "kmeans_3"),
        ("HDBSCAN", "hdbscan"),
    ]:
        for label in sorted(set(partition[key]) - {-1}):
            group = x[partition[key] == label]
            example = group[
                np.argmin(np.linalg.norm(group - group.mean(axis=0), axis=1))
            ]
            i = len(names)
            ax.hlines(i, 0, 1, color="#ccdbe4", lw=2)
            ax.scatter(
                np.r_[0, np.cumsum(example)],
                [i] * 5,
                s=210,
                marker="|",
                lw=4,
                color=viz.PAL[label],
            )
            names.append(f"{method}   ·   {label}   ({len(group):,})")
    ax.set_yticks(range(len(names)), names)
    ax.set_xlabel("Fraction of coda duration")
    ax.set_ylim(len(names) - 0.5, -0.5)
    viz.save(fig, FIG / "representatives.png")
    labels = {
        "Reference families": y,
        "K-Means": partition["kmeans"],
        "HDBSCAN": partition["hdbscan"],
    }
    for method in ["pca", "umap"] if args.umap else ["pca"]:
        viz.clusters(
            x,
            labels,
            FIG / f"reference_{method}.png",
            f"Dominica   /   {len(y):,} annotated five-click codas",
            cfg.seed,
            method,
        )
    for name in ["watkins", "dswp"]:
        files = sorted((RAW / name).glob("*.wav"))
        run(files, OUT / name, duration=30, plots=name == "watkins", batch=True)
    run([RAW / "watkins/62031003.wav"], OUT / "foreground", Config(peak_range_db=5))
    demo = OUT / "watkins/recordings/9420100L.wav"
    for name in ["spectrogram_comparison", "click_detection"]:
        shutil.copyfile(demo / f"{name}.png", FIG / f"{name}.png")
    rows = table(OUT / "dswp/codas.csv")
    for r in rows:
        for field in ["relative_ici", "ici_s", "n_clicks", "start_s"]:
            r[field] = json.loads(r[field])
    viz.rhythms(sorted(rows, key=lambda r: r["n_clicks"]), FIG)
    overview()
    snr_plot()


if __name__ == "__main__":
    main()
