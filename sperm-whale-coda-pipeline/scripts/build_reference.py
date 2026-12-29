"""Build the small packaged reference model and evaluate separately by recording year."""

import csv
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import adjusted_rand_score, classification_report, confusion_matrix

from whale_coda.clustering import classify, cluster, prototypes, score
from whale_coda.dsp import Config
from whale_coda.features import normalize

ROOT = Path(__file__).resolve().parents[1]


def data():
    with (ROOT / "data/reference/DominicaCodas.csv").open(encoding="utf-8-sig") as f:
        rows = [
            r
            for r in csv.DictReader(f)
            if r["CodaType"] in ("5R1", "5R2", "5R3", "1+1+3", "2+3")
            and r["nClicks"] == "5"
        ]
    ici = np.array([[float(r[f"ICI{i}"]) for i in range(1, 5)] for r in rows])
    labels = np.array(
        [r["CodaType"] if not r["CodaType"].startswith("5R") else "5R" for r in rows]
    )
    years = np.array([int(r["Date"][-4:]) for r in rows])
    return normalize(ici), labels, years


def build():
    x, y, years = data()
    train = years < 2015
    model = prototypes(x[train], y[train])
    pred = [classify(row, model)[0] for row in x[~train]]
    names = sorted(model) + ["unknown"]
    summary = {
        "train_n": int(train.sum()),
        "test_n": len(pred),
        "classes": names,
        "confusion": confusion_matrix(y[~train], pred, labels=names).tolist(),
        "report": classification_report(
            y[~train], pred, output_dict=True, zero_division=0, labels=names[:-1]
        ),
        "accuracy_including_rejections": float(np.mean(y[~train] == pred)),
    }
    cfg = Config(min_cluster_size=45)
    models = cluster(x, cfg)
    models["kmeans_3"] = cluster(x, Config(k=3, min_cluster_size=45))["kmeans"]
    for name, partition in models.items():
        keep = partition >= 0
        summary[name] = dict(
            **score(x, partition, cfg.seed),
            ari_assigned=adjusted_rand_score(y[keep], partition[keep]),
            ari_with_noise=adjusted_rand_score(y, partition),
        )
    (ROOT / "src/whale_coda/families.json").write_text(
        json.dumps(model, indent=2) + "\n"
    )
    (ROOT / "docs/reference.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    build()
