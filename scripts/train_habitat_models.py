#!/usr/bin/env python3
"""
Trains nonlinear Random Forest habitat models (scikit-learn) with leak-free
Leave-One-Turtle-Out GroupKFold (Tag_ID) and 5-fold StratifiedKFold comparison,
computes cluster-robust per-turtle (N=7) paired t-statistics, and writes compact
serialized decision trees + audit metrics into app/data/ocean_turtles.db meta_cache.

Run using the local venv:
    .venv/bin/python3 scripts/train_habitat_models.py
"""

import json
import math
import os
import sqlite3

import numpy as np
from scipy import stats as scipy_stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT_DIR, "app", "data", "ocean_turtles.db")

NUM_FEATURES = [
    ("depth_m", "Głębokość dna [m]"),
    ("temp_0m", "Temperatura 0m [°C]"),
    ("temp_30m", "Temperatura 30m [°C]"),
    ("sal_0m", "Zasolenie 0m [PSU]"),
    ("curr_0m", "Prędkość prądu 0m [m/s]"),
    ("mld", "Warstwa mieszana MLD [m]"),
    ("surf_chl", "Chlorofil pow. [mg/m³]"),
    ("prim_prod_0m", "Produkcja pierw. 0m"),
]
SEASON_DUMMIES = [
    ("season_spring", "spring"),
    ("season_summer", "summer"),
    ("season_autumn", "autumn"),
]
FEATURE_NAMES = [k for k, _ in NUM_FEATURES] + [k for k, _ in SEASON_DUMMIES]
FEATURE_LABELS = [l for _, l in NUM_FEATURES] + ["Wiosna", "Lato", "Jesień"]

COMPARE_VARS = [
    "depth_m",
    "temp_0m",
    "temp_30m",
    "temp_100m",
    "sal_0m",
    "curr_0m",
    "mld",
    "surf_chl",
    "prim_prod_0m",
    "nitrate_0m",
    "density_0m",
]


def serialize_tree(estimator):
    """Compact JSON representation of a sklearn DecisionTreeClassifier."""
    t = estimator.tree_
    f_list = []
    th_list = []
    l_list = []
    r_list = []
    p_list = []
    for i in range(t.node_count):
        f_idx = int(t.feature[i])
        f_list.append(f_idx)
        th_list.append(round(float(t.threshold[i]), 5) if f_idx >= 0 else 0.0)
        l_list.append(int(t.children_left[i]))
        r_list.append(int(t.children_right[i]))
        counts = t.value[i][0]
        total = float(counts.sum())
        prob1 = float(counts[1]) / total if total > 0 else 0.5
        p_list.append(round(prob1, 4))
    return {"f": f_list, "t": th_list, "l": l_list, "r": r_list, "p": p_list}


def serialize_forest(clf, task_name, positive_label, cv_summary, feature_ranges):
    trees = [serialize_tree(est) for est in clf.estimators_]
    imps = [round(float(x), 4) for x in clf.feature_importances_]
    return {
        "model_type": f"RandomForestClassifier ({len(trees)} drzew, sklearn)",
        "task": task_name,
        "positive_label": positive_label,
        "reference_season": "winter",
        "feature_names": FEATURE_NAMES,
        "feature_labels": FEATURE_LABELS,
        "numeric_features": [{"key": k, "label": l} for k, l in NUM_FEATURES],
        "feature_importances": imps,
        "feature_ranges": feature_ranges,
        "cv": cv_summary,
        "trees": trees,
    }


def eval_cv(make_clf, X, y, groups, unique_tags):
    """Evaluate 5-fold StratifiedKFold (random) and Leave-One-Turtle-Out GroupKFold."""
    # Random Stratified 5-fold
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    oof_probs = np.zeros(len(y))
    for tr_idx, te_idx in skf.split(X, y):
        clf = make_clf()
        clf.fit(X[tr_idx], y[tr_idx])
        oof_probs[te_idx] = clf.predict_proba(X[te_idx])[:, 1]
    rand_auc = float(roc_auc_score(y, oof_probs))
    rand_acc = float(accuracy_score(y, (oof_probs >= 0.5).astype(int)))

    # Leave-One-Turtle-Out GroupKFold
    gkf = GroupKFold(n_splits=len(unique_tags))
    g_oof = np.zeros(len(y))
    per_turtle = []
    fold_aucs = []
    for tr_idx, te_idx in gkf.split(X, y, groups):
        clf = make_clf()
        clf.fit(X[tr_idx], y[tr_idx])
        probs = clf.predict_proba(X[te_idx])[:, 1]
        g_oof[te_idx] = probs
        tag_name = str(groups[te_idx[0]])
        y_te = y[te_idx]
        acc_t = float(accuracy_score(y_te, (probs >= 0.5).astype(int)))
        n_pos = int((y_te == 1).sum())
        n_neg = int((y_te == 0).sum())
        if n_pos > 0 and n_neg > 0:
            auc_t = float(roc_auc_score(y_te, probs))
            fold_aucs.append(auc_t)
        else:
            auc_t = None
        per_turtle.append({
            "tag_id": tag_name,
            "n_rows": int(len(te_idx)),
            "n_pos": n_pos,
            "n_neg": n_neg,
            "accuracy": round(acc_t, 4),
            "roc_auc": round(auc_t, 4) if auc_t is not None else None,
        })

    grp_acc = float(accuracy_score(y, (g_oof >= 0.5).astype(int)))
    grp_auc_pooled = float(roc_auc_score(y, g_oof)) if len(np.unique(y)) == 2 else 0.5
    grp_auc_mean = float(np.mean(fold_aucs)) if fold_aucs else None

    return {
        "random_cv_auc": round(rand_auc, 4),
        "random_cv_acc": round(rand_acc, 4),
        "group_cv_auc": round(grp_auc_pooled, 4),
        "group_cv_mean_fold_auc": round(grp_auc_mean, 4) if grp_auc_mean is not None else None,
        "group_cv_acc": round(grp_acc, 4),
        "n_groups": len(unique_tags),
        "per_turtle": sorted(per_turtle, key=lambda r: r["tag_id"]),
    }


def compute_cluster_stats(paired_pres, paired_abs, stat_rows, is_presence_vs_absence):
    """Add per-turtle (cluster-aware) paired t-test stats to each row."""
    by_tag_a = {}
    by_tag_b = {}
    if is_presence_vs_absence:
        for p, a in zip(paired_pres, paired_abs):
            t = p["tag_id"]
            by_tag_a.setdefault(t, []).append(p)
            by_tag_b.setdefault(t, []).append(a)
    else:
        for p in paired_pres:
            t = p["tag_id"]
            if p["habitat"] == "coastal":
                by_tag_a.setdefault(t, []).append(p)
            elif p["habitat"] == "pelagic":
                by_tag_b.setdefault(t, []).append(p)

    common_tags = sorted(set(by_tag_a.keys()) & set(by_tag_b.keys()))
    for row in stat_rows:
        var = row["variable"]
        deltas = []
        for t in common_tags:
            va = [r[var] for r in by_tag_a[t] if r[var] is not None]
            vb = [r[var] for r in by_tag_b[t] if r[var] is not None]
            if va and vb:
                deltas.append(float(np.mean(va)) - float(np.mean(vb)))
        n_t = len(deltas)
        row["n_turtles"] = n_t
        if n_t >= 2:
            arr = np.array(deltas, dtype=float)
            sd = float(arr.std(ddof=1))
            if sd > 1e-12:
                t_val = float(arr.mean() / (sd / math.sqrt(n_t)))
                p_val = float(scipy_stats.t.sf(abs(t_val), df=n_t - 1) * 2.0)
            else:
                t_val = 0.0
                p_val = 1.0
            row["cluster_t"] = round(t_val, 3)
            row["cluster_p"] = p_val
        else:
            row["cluster_t"] = None
            row["cluster_p"] = None


def build_feature_matrix(rows, tag_list, y_fn):
    X_list, y_list, g_list = [], [], []
    for r, tag in zip(rows, tag_list):
        vals = [r[k] for k, _ in NUM_FEATURES]
        if any(v is None for v in vals):
            continue
        season = r["season"]
        vec = vals + [1.0 if season == s else 0.0 for _, s in SEASON_DUMMIES]
        X_list.append(vec)
        y_list.append(y_fn(r))
        g_list.append(tag)
    return np.array(X_list, dtype=float), np.array(y_list, dtype=int), np.array(g_list)


def compute_ranges(X):
    ranges = {}
    for j, (key, label) in enumerate(NUM_FEATURES):
        col = X[:, j]
        ranges[key] = {
            "label": label,
            "min": round(float(np.min(col)), 4),
            "p5": round(float(np.percentile(col, 5)), 4),
            "median": round(float(np.percentile(col, 50)), 4),
            "p95": round(float(np.percentile(col, 95)), 4),
            "max": round(float(np.max(col)), 4),
        }
    return ranges


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cols_sql = ", ".join(
        ["status", "tag_id", "date_iso", "habitat", "season"] + COMPARE_VARS
    )
    pres_rows = [dict(r) for r in cur.execute(
        f"SELECT {cols_sql} FROM med_observations WHERE status='presence' ORDER BY id"
    ).fetchall()]
    abs_rows = [dict(r) for r in cur.execute(
        f"SELECT {cols_sql} FROM med_observations WHERE status='absence' ORDER BY id"
    ).fetchall()]

    assert len(pres_rows) == len(abs_rows), "Presence/absence count mismatch"
    exact_matches = sum(1 for p, a in zip(pres_rows, abs_rows) if p["date_iso"] == a["date_iso"])
    assert exact_matches == len(pres_rows), f"Date pairing mismatch: {exact_matches}/{len(pres_rows)}"
    print(f"Verified 1:1 timestamp pairing: {exact_matches}/{len(pres_rows)} rows")

    # Task A: Presence vs Absence (paired Tag_ID cluster)
    all_rows_a = pres_rows + abs_rows
    all_tags_a = [p["tag_id"] for p in pres_rows] + [p["tag_id"] for p in pres_rows]
    X_a, y_a, g_a = build_feature_matrix(all_rows_a, all_tags_a, lambda r: 1 if r["status"] == "presence" else 0)
    uniq_tags_a = sorted(set(g_a.tolist()))
    print(f"Task A (Presence vs Absence): X={X_a.shape}, groups={len(uniq_tags_a)}")

    cv_lr_a = eval_cv(
        lambda: Pipeline([("sc", StandardScaler()), ("lr", LogisticRegression(C=1.0, max_iter=500))]),
        X_a, y_a, g_a, uniq_tags_a,
    )
    make_rf_a = lambda: RandomForestClassifier(n_estimators=25, max_depth=6, min_samples_leaf=20, random_state=42, n_jobs=1)
    cv_rf_a = eval_cv(make_rf_a, X_a, y_a, g_a, uniq_tags_a)
    rf_a = make_rf_a().fit(X_a, y_a)
    print(f"  LR  PA: random_auc={cv_lr_a['random_cv_auc']}, group_auc={cv_lr_a['group_cv_auc']}")
    print(f"  RF  PA: random_auc={cv_rf_a['random_cv_auc']}, group_auc={cv_rf_a['group_cv_auc']} (mean_fold={cv_rf_a['group_cv_mean_fold_auc']})")

    # Task B: Coastal vs Pelagic (within presence fixes)
    cp_rows = [p for p in pres_rows if p["habitat"] in ("coastal", "pelagic")]
    cp_tags = [p["tag_id"] for p in cp_rows]
    X_b, y_b, g_b = build_feature_matrix(cp_rows, cp_tags, lambda r: 1 if r["habitat"] == "coastal" else 0)
    uniq_tags_b = sorted(set(g_b.tolist()))
    print(f"Task B (Coastal vs Pelagic): X={X_b.shape}, groups={len(uniq_tags_b)}, coastal={int(y_b.sum())}, pelagic={int((y_b==0).sum())}")

    make_rf_b = lambda: RandomForestClassifier(n_estimators=25, max_depth=5, min_samples_leaf=15, random_state=42, n_jobs=1)
    cv_rf_b = eval_cv(make_rf_b, X_b, y_b, g_b, uniq_tags_b)
    rf_b = make_rf_b().fit(X_b, y_b)
    print(f"  RF  CP: random_auc={cv_rf_b['random_cv_auc']}, group_auc={cv_rf_b['group_cv_auc']} (mean_fold={cv_rf_b['group_cv_mean_fold_auc']}, group_acc={cv_rf_b['group_cv_acc']})")

    # Load existing cached stats and merge cluster stats + RF models
    raw_meta = cur.execute("SELECT value_json FROM meta_cache WHERE key='med_habitat_stats'").fetchone()
    stats_payload = json.loads(raw_meta[0]) if raw_meta else {}

    compute_cluster_stats(pres_rows, abs_rows, stats_payload.get("presence_vs_absence", []), True)
    compute_cluster_stats(pres_rows, abs_rows, stats_payload.get("coastal_vs_pelagic", []), False)

    ranges_a = compute_ranges(X_a)
    ranges_b = compute_ranges(X_b)

    stats_payload["rf_presence_model"] = serialize_forest(
        rf_a, "presence_vs_absence", "Presence", cv_rf_a, ranges_a
    )
    stats_payload["rf_habitat_model"] = serialize_forest(
        rf_b, "coastal_vs_pelagic", "Coastal", cv_rf_b, ranges_b
    )
    stats_payload["cv_comparison"] = {
        "presence_vs_absence": {
            "logistic": cv_lr_a,
            "random_forest": cv_rf_a,
        },
        "coastal_vs_pelagic": {
            "random_forest": cv_rf_b,
        },
    }

    encoded = json.dumps(stats_payload, separators=(",", ":"))
    cur.execute(
        "INSERT OR REPLACE INTO meta_cache (key, value_json) VALUES (?, ?)",
        ("med_habitat_stats", encoded),
    )
    conn.commit()
    conn.close()
    print(f"Updated meta_cache['med_habitat_stats'] ({len(encoded) / 1024:.1f} KB)")

    print("Sample cluster-robust stats (Coastal vs Pelagic):")
    for r in stats_payload.get("coastal_vs_pelagic", [])[:5]:
        print(f"  {r['variable']:12s} n_turtles={r.get('n_turtles')} cluster_t={r.get('cluster_t')} cluster_p={r.get('cluster_p')}")


if __name__ == "__main__":
    main()
