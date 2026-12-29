"""Cluster within click count. Biological family names require reference data."""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score
from threadpoolctl import threadpool_limits


def cluster(x, cfg):
    x = np.asarray(x)
    n = len(x)
    out = {m: np.full(n, -2, dtype=int) for m in ["kmeans", "hdbscan"]}
    if n < max(2 * cfg.k, 5) or len(np.unique(x, axis=0)) < cfg.k:
        return out
    with threadpool_limits(limits=1):
        out["kmeans"] = KMeans(
            n_clusters=cfg.k, n_init=20, random_state=cfg.seed
        ).fit_predict(x)
        if n >= 2 * cfg.min_cluster_size:
            out["hdbscan"] = HDBSCAN(min_cluster_size=cfg.min_cluster_size).fit_predict(
                x
            )
    return out


def project(x, method, seed):
    if method == "umap":
        from umap import UMAP

        return UMAP(
            random_state=seed, n_neighbors=min(20, len(x) - 1), n_jobs=1
        ).fit_transform(x)
    return PCA(n_components=2).fit_transform(x)


def score(x, labels, seed):
    keep = labels >= 0
    k = len(np.unique(labels[keep]))
    sil = None
    if 1 < k < keep.sum():
        sil = float(
            silhouette_score(x[keep], labels[keep], sample_size=1500, random_state=seed)
        )
    return {"n": len(x), "groups": k, "assigned": int(keep.sum()), "silhouette": sil}


def prototypes(x, labels):
    model = {}
    for name in sorted(set(labels)):
        group = x[labels == name]
        center = np.median(group, axis=0)
        center /= center.sum()
        radius = np.quantile(np.linalg.norm(group - center, axis=1), 0.975)
        model[str(name)] = {
            "center": center.tolist(),
            "radius": float(radius),
            "n": len(group),
        }
    return model


@lru_cache
def reference():
    return json.loads(Path(__file__).with_name("families.json").read_text())


def classify(relative, model=None):
    """Match five-click candidates to Dominica family centroids, allowing rejection."""
    if len(relative) != 4:
        return "unsupported", None
    if model is None:
        model = reference()
    distance, name = min(
        (float(np.linalg.norm(np.asarray(relative) - v["center"])), k)
        for k, v in model.items()
    )
    return (name if distance <= model[name]["radius"] else "unknown"), distance
