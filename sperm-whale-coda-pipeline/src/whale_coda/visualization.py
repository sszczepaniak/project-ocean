"""Static, headless publication figures."""

from pathlib import Path

import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure

from .clustering import project
from .dsp import spectrogram

INK = "#102e46"
TEAL = "#00857d"
GOLD = "#da751e"
CORAL = "#d84657"
PAL = [TEAL, "#5656b5", GOLD, CORAL, "#457cae", "#9a4569"]
SEA = LinearSegmentedColormap.from_list(
    "sea", ["#071327", "#153463", "#146588", "#13a39e", "#a6ebc5", "#ffe795"]
)


def figure(title, n=1, height=4, width=11):
    fig = Figure(figsize=(width, height), layout="constrained")
    axes = fig.subplots(n, 1, squeeze=False)[:, 0]
    fig.suptitle(title, x=0.065, ha="left", size=16, color=INK, weight="bold")
    for ax in axes:
        style(ax)
    return fig, axes


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set_color("#acc2ce")
    ax.tick_params(colors=INK, labelsize=9, length=3)
    ax.grid(color="#e1e9ee", lw=0.65)
    ax.set_axisbelow(True)


def save(fig, path):
    fig.savefig(path, dpi=155, facecolor="white", bbox_inches="tight")
    fig.clear()


def signal_plots(path, x, y, sr, d, meta):
    offset = meta["offset_s"]
    seconds = d.indices / sr + offset
    t = np.arange(len(x)) / sr + offset
    fig, axes = figure("Hydrophone signal   /   " + meta["file"], 3, 7.3)
    axes[0].plot(t, x, color=INK, lw=0.5)
    axes[0].set_ylabel("Amplitude")
    axes[0].set_title("Original waveform", loc="left", fontsize=11)
    specs = [spectrogram(z, sr) for z in [x, y]]
    vmax = max(z.max() for _, _, z in specs)
    for ax, (f, times, z), name in zip(
        axes[1:],
        specs,
        [
            "Raw STFT",
            f"Filtered STFT   ·   {meta['low_hz'] / 1000:g}–{meta['upper_hz'] / 1000:g} kHz   ·   {len(seconds)} peaks",
        ],
        strict=True,
    ):
        ax.grid(False)
        m = ax.imshow(
            z,
            origin="lower",
            extent=(offset, offset + times[-1], 0, f[-1] / 1000),
            cmap=SEA,
            aspect="auto",
            vmin=vmax - 75,
            vmax=vmax,
            interpolation="none",
        )
        ax.set_ylim(0, min(20, f[-1] / 1e3))
        ax.set_ylabel("kHz")
        ax.set_title(name, loc="left", fontsize=11)
    for ax in axes:
        ax.set_xlim(t[0], t[-1])
    axes[-1].scatter(
        seconds,
        np.full(len(seconds), 0.95),
        transform=axes[-1].get_xaxis_transform(),
        marker="v",
        s=30,
        c="#ff9577",
        edgecolors=INK,
        lw=0.4,
    )
    axes[-1].set_xlabel("Recording time (s)")
    fig.colorbar(m, ax=axes[1:].tolist(), label="STFT magnitude (dB re 1)")
    save(fig, path / "spectrogram_comparison.png")
    fig, axes = figure("Click detection   /   " + meta["file"], 2, 5.6)
    axes[0].plot(t, y, color=TEAL, lw=0.55)
    axes[0].vlines(
        seconds,
        0,
        0.98,
        transform=axes[0].get_xaxis_transform(),
        color=CORAL,
        lw=0.65,
        alpha=0.7,
    )
    axes[0].set_ylabel("Filtered amplitude")
    ax = axes[1]
    ax.plot(t, d.energy_db, color=INK, lw=0.6, label="Smoothed TKEO")
    ax.plot(t, d.threshold_db, color=GOLD, lw=1.6, label="Adaptive threshold")
    ax.scatter(
        seconds, d.energy_db[d.indices], color=CORAL, s=19, zorder=3, label="Peaks"
    )
    ax.legend(ncols=3, loc="lower right", fontsize=8)
    ax.set_ylabel("Energy (dB re 1)")
    ax.set_xlabel("Recording time (s)")
    for a in axes:
        a.set_xlim(t[0], t[-1])
    save(fig, path / "click_detection.png")


def rhythms(rows, path):
    fig, (ax,) = figure("Candidate rhythms   /   relative click time", height=5)
    for i, r in enumerate(rows[:40]):
        t = np.r_[0, np.cumsum(r["relative_ici"])]
        ax.hlines(i, 0, 1, color="#dae5ec")
        ax.scatter(
            t, [i] * len(t), color=PAL[r["n_clicks"] % 6], s=40, marker="|", linewidth=2
        )
    if rows:
        ax.set_yticks(
            range(len(rows[:40])),
            [f"{r['file']}  ·  {r['start_s']:.2f} s" for r in rows[:40]],
            fontsize=7,
        )
        ax.invert_yaxis()
        fig.set_figheight(max(3.2, min(len(rows), 40) * 0.23 + 1.6))
    else:
        ax.text(0.5, 0.5, "No candidate sequences", ha="center", transform=ax.transAxes)
    ax.set_xlabel("Fraction of candidate duration   ·   first 40 sequences")
    save(fig, path / "coda_rhythms.png")
    fig, (ax,) = figure("Inter-click intervals   /   candidate sequences")
    ax.hist(
        [v * 1000 for r in rows for v in r["ici_s"]],
        bins=35,
        color=TEAL,
        edgecolor="white",
    )
    ax.set(xlabel="Interval (ms)", ylabel="Count")
    save(fig, path / "ici_distribution.png")


def scatter(ax, xy, labels):
    for i, label in enumerate(sorted(set(labels))):
        mask = labels == label
        name = "Noise" if str(label) == "-1" else str(label)
        color = "#a9b8bf" if name == "Noise" else PAL[i % len(PAL)]
        ax.scatter(
            *xy[mask].T,
            color=color,
            s=16,
            alpha=0.62,
            edgecolors="none",
            label=f"{name}  ({mask.sum():,})",
        )
    ax.legend(fontsize=8, frameon=False, loc="best", markerscale=1.5)


def clusters(x, labels, path, title, seed, method="pca"):
    xy = project(x, method, seed)
    fig = Figure(figsize=(5 * len(labels), 4.6), layout="constrained")
    fig.suptitle(title, fontsize=15, weight="bold", color=INK)
    for ax, (name, partition) in zip(
        fig.subplots(1, len(labels), squeeze=False)[0], labels.items(), strict=True
    ):
        style(ax)
        scatter(ax, xy, partition)
        ax.set(title=name, xlabel=method.upper() + " 1", ylabel=method.upper() + " 2")
    save(fig, Path(path))
