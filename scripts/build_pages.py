#!/usr/bin/env python3
"""
Builds the self-contained static GitHub Pages bundle in docs/.
Copies app/static/ assets, injects ./static-adapter.js, and exports
compact JSON/WAV/mesh snapshots from app/data/ocean_turtles.db and app/loaders/*.

Usage:
    python3 scripts/build_pages.py
"""

import json
import math
import os
import re
import shutil
import sqlite3
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.loaders import bioacoustics, ceti, robotics  # noqa: E402

APP_STATIC_DIR = os.path.join(ROOT_DIR, "app", "static")
DB_PATH = os.path.join(ROOT_DIR, "app", "data", "ocean_turtles.db")
DOCS_DIR = os.path.join(ROOT_DIR, "docs")
OUT_DATA_DIR = os.path.join(DOCS_DIR, "static-data")
STATIC_ADAPTER_SRC = os.path.join(ROOT_DIR, "scripts", "static-adapter.js")

DEPTHS = [0, 5, 10, 15, 20, 30, 60, 100]
PROFILE_KEYS = ["temp", "sal", "curr", "chl", "pp", "nitrate", "density"]


def write_json(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


def downsample(rows, max_points):
    n = len(rows)
    if max_points <= 0 or n <= max_points:
        return rows
    step = n / float(max_points)
    return [rows[int(i * step)] for i in range(max_points)]


def quantile(sorted_vals, q):
    if not sorted_vals:
        return None
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return round(sorted_vals[lo], 4)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo), 4)


def safe_mesh_filename(mesh_id):
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", str(mesh_id)) + ".json"


def copy_static_shell():
    # CodaLab is an independent Pages export. Only refresh the Observatory data.
    if os.path.isdir(OUT_DATA_DIR):
        shutil.rmtree(OUT_DATA_DIR)
    os.makedirs(OUT_DATA_DIR, exist_ok=True)

    # .nojekyll so GitHub Pages serves everything untouched
    with open(os.path.join(DOCS_DIR, ".nojekyll"), "w", encoding="utf-8") as fh:
        fh.write("")

    for name in ("styles.css", "app.js", "modules", "vendor", "data"):
        src = os.path.join(APP_STATIC_DIR, name)
        dst = os.path.join(DOCS_DIR, name)
        if not os.path.exists(src):
            continue
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)

    shutil.copy2(STATIC_ADAPTER_SRC, os.path.join(DOCS_DIR, "static-adapter.js"))

    with open(os.path.join(APP_STATIC_DIR, "index.html"), "r", encoding="utf-8") as fh:
        html = fh.read()

    # Inject static adapter right before app.js
    target = '<script src="./app.js?v=20261229c"></script>'
    replacement = '<script src="./static-adapter.js?v=20261229c"></script>\n  <script src="./app.js?v=20261229c"></script>'
    if target not in html:
        raise RuntimeError("Could not find ./app.js script tag in app/static/index.html")
    html = html.replace(target, replacement, 1)

    footer_note = "Backend: Python 3.9 + SQLite"
    if footer_note in html:
        html = html.replace(
            footer_note,
            "Tryb statyczny GitHub Pages (snapshot danych z pełnej bazy SQLite i repozytoriów badawczych)",
            1,
        )

    with open(os.path.join(DOCS_DIR, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(html)


def build_turtles_data():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    overview_row = cur.execute("SELECT value_json FROM meta_cache WHERE key = 'overview'").fetchone()
    overview = json.loads(overview_row[0]) if overview_row else {}
    sites = rows_to_dicts(cur.execute("SELECT * FROM swio_sites ORDER BY location").fetchall())
    gateways = rows_to_dicts(cur.execute("SELECT * FROM swio_gateways ORDER BY network, name").fetchall())
    turtles_brief = rows_to_dicts(
        cur.execute(
            """SELECT name, location, species, scientific_name, weight_kg, length_curv_cm,
                      release_lat, release_lng, dive_rows, mean_maxdepth_m, max_maxdepth_m,
                      mean_tdive_s, msg_loss_pct
               FROM swio_turtles ORDER BY name"""
        ).fetchall()
    )
    write_json(
        os.path.join(OUT_DATA_DIR, "overview.json"),
        {
            "overview": overview,
            "swio_sites": sites,
            "swio_gateways": gateways,
            "swio_turtles_brief": turtles_brief,
        },
    )

    turtles_full = rows_to_dicts(cur.execute("SELECT * FROM swio_turtles ORDER BY location, name").fetchall())
    write_json(
        os.path.join(OUT_DATA_DIR, "swio_turtles.json"),
        {"turtles": turtles_full, "gateways": gateways, "sites": sites},
    )

    # Representative dives bundle: up to 45 dives per turtle + top 40 deepest/longest/variable
    dive_cols = """id, time_iso, hour_utc, turtle_name, location, dive_id, fcnt, gateway_id,
                   batt_v, rssi, snr, temp_c, tdive_s, tsurf_pre_s, tsurf_post_s,
                   profile_tstep_s, maxdepth_m, avgdepth_m, dive_variability,
                   dive_rate_of_change, dive_activity_phases, time_of_day, date_month,
                   maxdepth_cat, tdive_cat, profile_m_json, histo_json"""
    selected_by_id = {}

    def add_dive_rows(rows):
        for r in rows:
            if r["id"] in selected_by_id:
                continue
            d = dict(r)
            d["profile_m"] = json.loads(d.pop("profile_m_json") or "[]")
            d["dive_deep_histo"] = json.loads(d.pop("histo_json") or "[]")
            selected_by_id[d["id"]] = d

    for tr in turtles_full:
        trows = cur.execute(
            f"SELECT {dive_cols} FROM swio_dives WHERE turtle_name = ? ORDER BY time_iso ASC",
            (tr["name"],),
        ).fetchall()
        add_dive_rows(downsample(trows, 45))

    for order_sql in (
        "maxdepth_m DESC, time_iso ASC",
        "tdive_s DESC, time_iso ASC",
        "dive_variability DESC, time_iso ASC",
    ):
        top_rows = cur.execute(f"SELECT {dive_cols} FROM swio_dives ORDER BY {order_sql} LIMIT 40").fetchall()
        add_dive_rows(top_rows)

    dives_list = sorted(selected_by_id.values(), key=lambda x: (x["time_iso"] or "", x["id"]))
    write_json(os.path.join(OUT_DATA_DIR, "swio_dives_bundle.json"), {"dives": dives_list})

    # Precomputed circadian stats across ALL 98,642 dives (global + per location)
    circ_bundle = {}
    tod_order = ["dawn", "morning", "afternoon", "dusk", "night"]
    for loc_key in ("all", "aldabra", "europa", "mayotte", "reunion"):
        where = "" if loc_key == "all" else "WHERE location = ?"
        params = () if loc_key == "all" else (loc_key,)
        h_rows = cur.execute(
            f"""SELECT hour_utc, COUNT(*) as count,
                       ROUND(AVG(maxdepth_m), 2) as mean_depth,
                       ROUND(AVG(tdive_s), 1) as mean_duration,
                       ROUND(AVG(temp_c), 2) as mean_temp
                FROM swio_dives {where}
                {"AND" if where else "WHERE"} hour_utc IS NOT NULL
                GROUP BY hour_utc ORDER BY hour_utc""",
            params,
        ).fetchall()
        h_map = {r["hour_utc"]: dict(r) for r in h_rows}
        hourly = [
            h_map.get(h, {"hour_utc": h, "count": 0, "mean_depth": 0, "mean_duration": 0, "mean_temp": None})
            for h in range(24)
        ]
        t_rows = cur.execute(
            f"""SELECT time_of_day, COUNT(*) as count,
                       ROUND(AVG(maxdepth_m), 2) as mean_depth,
                       ROUND(AVG(tdive_s), 1) as mean_duration,
                       ROUND(AVG(temp_c), 2) as mean_temp
                FROM swio_dives {where}
                {"AND" if where else "WHERE"} time_of_day != ''
                GROUP BY time_of_day""",
            params,
        ).fetchall()
        t_map = {r["time_of_day"]: dict(r) for r in t_rows}
        circ_bundle[loc_key] = {
            "hourly": hourly,
            "time_of_day": [t_map[k] for k in tod_order if k in t_map],
        }
    write_json(os.path.join(OUT_DATA_DIR, "swio_circadian.json"), circ_bundle)

    # Telemetry health
    top_t = cur.execute(
        """SELECT turtle_name, COUNT(*) as cnt FROM swio_dives
           WHERE batt_v IS NOT NULL GROUP BY turtle_name ORDER BY cnt DESC LIMIT 8"""
    ).fetchall()
    batt_series = []
    for tr in top_t:
        tname = tr["turtle_name"]
        trows = cur.execute(
            "SELECT time_iso, batt_v FROM swio_dives WHERE turtle_name = ? AND batt_v IS NOT NULL ORDER BY time_iso ASC",
            (tname,),
        ).fetchall()
        pts = [{"time_iso": r["time_iso"], "batt_v": r["batt_v"]} for r in downsample(trows, 90)]
        batt_series.append({"turtle_name": tname, "points": pts})

    rf_rows = cur.execute(
        """SELECT turtle_name, location, rssi, snr, gateway_id FROM swio_dives
           WHERE rssi IS NOT NULL AND snr IS NOT NULL ORDER BY id ASC"""
    ).fetchall()
    rf_samples = rows_to_dicts(downsample(rf_rows, 700))

    gw_counts = rows_to_dicts(
        cur.execute(
            """SELECT location, CAST(gateway_id AS INT) as gateway_id, COUNT(*) as count,
                      ROUND(AVG(rssi), 1) as mean_rssi, ROUND(AVG(snr), 1) as mean_snr
               FROM swio_dives WHERE gateway_id IS NOT NULL
               GROUP BY location, CAST(gateway_id AS INT) ORDER BY count DESC LIMIT 20"""
        ).fetchall()
    )
    turtle_loss = rows_to_dicts(
        cur.execute(
            """SELECT name, location, species, msg_count, total_dives_reported,
                      msg_loss_count, msg_loss_pct, tx_period_days, last_batt_v,
                      avg_msg_period_hrs, failure_freq, dive_rows
               FROM swio_turtles ORDER BY msg_loss_pct DESC"""
        ).fetchall()
    )
    write_json(
        os.path.join(OUT_DATA_DIR, "swio_telemetry_health.json"),
        {
            "battery_series": batt_series,
            "rf_samples": rf_samples,
            "gateway_counts": gw_counts,
            "turtle_loss": turtle_loss,
            "sites": sites,
            "gateways": gateways,
        },
    )

    # Mediterranean tracks (2,500 presence with profile + 900 absence)
    p_rows = cur.execute(
        """SELECT id, tag_id, date_iso, lat, lon, depth_m, habitat, season,
                  temp_0m, temp_30m, sal_0m, curr_0m, surf_chl, mld, density_0m, profile_json
           FROM med_observations WHERE status = 'presence'
           ORDER BY tag_id ASC, date_iso ASC"""
    ).fetchall()
    by_tag = {}
    for r in p_rows:
        by_tag.setdefault(r["tag_id"], []).append(r)

    per_tag_budget = max(80, 2200 // max(1, len(by_tag)))
    presence_out = []
    for t in sorted(by_tag.keys()):
        for r in downsample(by_tag[t], per_tag_budget):
            d = dict(r)
            d["profile"] = json.loads(d.pop("profile_json") or "{}")
            presence_out.append(d)

    a_rows = cur.execute(
        """SELECT id, date_iso, lat, lon, depth_m, season, temp_0m, sal_0m, curr_0m, surf_chl, mld
           FROM med_observations WHERE status = 'absence' ORDER BY id ASC"""
    ).fetchall()
    absence_out = rows_to_dicts(downsample(a_rows, 900))

    tags_meta = rows_to_dicts(
        cur.execute(
            """SELECT tag_id, COUNT(*) as count,
                      ROUND(100.0 * SUM(CASE WHEN habitat = 'coastal' THEN 1 ELSE 0 END) / COUNT(*), 1) as coastal_pct,
                      MIN(date_iso) as date_start, MAX(date_iso) as date_end,
                      ROUND(AVG(temp_0m), 2) as mean_temp_0m, ROUND(AVG(depth_m), 1) as mean_depth_m
               FROM med_observations WHERE status = 'presence'
               GROUP BY tag_id ORDER BY count DESC"""
        ).fetchall()
    )
    write_json(
        os.path.join(OUT_DATA_DIR, "med_tracks.json"),
        {"presence": presence_out, "absence": absence_out, "tags": tags_meta},
    )

    # Precomputed ocean vertical profiles per season
    prof_rows = cur.execute("SELECT status, habitat, season, profile_json FROM med_observations").fetchall()
    parsed_prof = [(r["status"], r["habitat"], r["season"], json.loads(r["profile_json"])) for r in prof_rows]

    ocean_profiles = {}
    for skey in ("all", "spring", "summer", "autumn", "winter"):
        groups = {"presence": [], "absence": [], "coastal": [], "pelagic": []}
        for st, hab, s, prof in parsed_prof:
            if skey != "all" and s != skey:
                continue
            if st == "presence":
                groups["presence"].append(prof)
                if hab == "coastal":
                    groups["coastal"].append(prof)
                elif hab == "pelagic":
                    groups["pelagic"].append(prof)
            else:
                groups["absence"].append(prof)

        res = {"depths": DEPTHS, "counts": {k: len(v) for k, v in groups.items()}, "groups": {}}
        for gname, plist in groups.items():
            gdata = {}
            for pk in PROFILE_KEYS:
                means, p25s, p75s = [], [], []
                for di in range(len(DEPTHS)):
                    vals = sorted(p[pk][di] for p in plist if pk in p and di < len(p[pk]) and p[pk][di] is not None)
                    if vals:
                        means.append(round(sum(vals) / len(vals), 4))
                        p25s.append(quantile(vals, 0.25))
                        p75s.append(quantile(vals, 0.75))
                    else:
                        means.append(None)
                        p25s.append(None)
                        p75s.append(None)
                gdata[pk] = {"mean": means, "p25": p25s, "p75": p75s}
            res["groups"][gname] = gdata
        ocean_profiles[skey] = res
    write_json(os.path.join(OUT_DATA_DIR, "med_ocean_profile.json"), ocean_profiles)

    hab_row = cur.execute("SELECT value_json FROM meta_cache WHERE key = 'med_habitat_stats'").fetchone()
    write_json(os.path.join(OUT_DATA_DIR, "med_habitat_stats.json"), json.loads(hab_row[0]) if hab_row else {})

    conn.close()
    print(f"  Turtles static data built: {len(dives_list)} dives, {len(presence_out)} pres, {len(absence_out)} abs")


def build_ceti_data():
    write_json(os.path.join(OUT_DATA_DIR, "ceti_overview.json"), ceti.get_overview())
    write_json(os.path.join(OUT_DATA_DIR, "ceti_codas.json"), ceti.query_codas(limit=5000, offset=0))
    write_json(os.path.join(OUT_DATA_DIR, "ceti_coarticulation.json"), ceti.query_coarticulation(limit=5000))
    print("  CETI static data built")


def build_bioacoustics_data():
    bo = bioacoustics.get_overview()
    wav_files = bo.get("wav_files", [])

    # Pick representative WAVs totaling <= ~3.5 MB (always include triton_humpback + nice species variety)
    priority_ids = [
        "triton_humpback",
        "examplesounds_humpback_whale",
        "examplesounds_blue_whale",
        "right_whale_right_whale_example",
        "examplesounds_southern_right_whale_clip1",
        "examplesounds_southern_right_whale_clip2",
        "sounds_down_chirp",
        "examplesounds_dub_20200623_000152_885",
    ]
    by_id = {w["id"]: w for w in wav_files}
    chosen = []
    total_bytes = 0
    cap_bytes = 3_600_000

    for wid in priority_ids:
        w = by_id.get(wid)
        if w and w.get("size_bytes", 0) + total_bytes <= cap_bytes:
            chosen.append(w)
            total_bytes += w.get("size_bytes", 0)

    # Top up with a few more small unique WAVs up to 10 total
    for w in sorted(wav_files, key=lambda x: x.get("size_bytes", 9e9)):
        if len(chosen) >= 10:
            break
        if any(c["id"] == w["id"] for c in chosen):
            continue
        if w.get("size_bytes", 0) > 1_200_000:
            continue
        if w.get("size_bytes", 0) + total_bytes <= cap_bytes:
            chosen.append(w)
            total_bytes += w.get("size_bytes", 0)

    audio_dir = os.path.join(OUT_DATA_DIR, "audio")
    wav_json_dir = os.path.join(OUT_DATA_DIR, "wav")
    os.makedirs(audio_dir, exist_ok=True)
    os.makedirs(wav_json_dir, exist_ok=True)

    bundled_wav_meta = []
    for w in chosen:
        wid = w["id"]
        rec = bioacoustics.get_wav_record(wid)
        if not rec or not os.path.isfile(rec["abs_path"]):
            continue
        shutil.copy2(rec["abs_path"], os.path.join(audio_dir, f"{wid}.wav"))
        analysis = bioacoustics.get_wav_analysis(wid, offset_s=0.0, window_s=12.0)
        write_json(os.path.join(wav_json_dir, f"{wid}.json"), analysis)
        bundled_wav_meta.append(w)

    bo_static = dict(bo)
    bo_static["wav_files"] = bundled_wav_meta
    write_json(os.path.join(OUT_DATA_DIR, "bio_overview.json"), bo_static)

    # Detection CSVs
    det_bundle = {}
    for d in bo.get("detection_datasets", []):
        did = d["id"]
        det_bundle[did] = bioacoustics.query_detections(did, min_score=0.0, limit=300)
    write_json(os.path.join(OUT_DATA_DIR, "bio_detections.json"), det_bundle)

    # All 40 PGDF detail summaries
    pgdf_bundle = {}
    for p in bo.get("pgdf_files", []):
        pid = p["id"]
        pgdf_bundle[pid] = bioacoustics.get_pgdf(pid)
    write_json(os.path.join(OUT_DATA_DIR, "bio_pgdf.json"), pgdf_bundle)

    print(f"  Bioacoustics static data built: {len(bundled_wav_meta)} WAVs ({total_bytes / 1024:.0f} KB), {len(det_bundle)} CSVs, {len(pgdf_bundle)} PGDFs")


def build_robotics_data():
    ro = robotics.get_overview()
    all_meshes = ro.get("meshes", [])
    by_id = {m["id"]: m for m in all_meshes}

    curated_ids = [
        # RICKETTS (6)
        "ricketts_ricketts_frame",
        "ricketts_ricketts_float",
        "ricketts_ricketts_equipment",
        "ricketts_ricketts_ducts",
        "ricketts_thrusters",
        "ricketts_ricketts_stereo_camera",
        # MOLA_AUV (6)
        "mola_auv_frame",
        "mola_auv_dome",
        "mola_auv_sonar_oculus",
        "mola_auv_ccw",
        "mola_auv_dvl",
        "mola_auv_base",
        # LRAUV (6)
        "lrauv_body",
        "lrauv_nose",
        "lrauv_back",
        "lrauv_back_antenna",
        "lrauv_propeller",
        "lrauv_rudder",
        # ocean_sim (6)
        "ocean_sim_dinner_plate_jelly",
        "ocean_sim_botrynema_brucei_bell",
        "ocean_sim_docking_station_frame",
        "ocean_sim_coral_restoration_frame",
        "ocean_sim_giant_clam_outside",
        "ocean_sim_brain",
    ]

    mesh_dir = os.path.join(OUT_DATA_DIR, "meshes")
    if os.path.isdir(mesh_dir):
        shutil.rmtree(mesh_dir)
    os.makedirs(mesh_dir, exist_ok=True)

    by_cat = {}
    for m in all_meshes:
        by_cat.setdefault(m.get("category", "other"), []).append(m)

    seen_ids = set()
    seen_sigs = set()
    bundled_meshes = []

    def try_add(m):
        mid = m["id"]
        if mid in seen_ids or m.get("size_bytes", 0) > 2_500_000:
            return False
        data = robotics.get_mesh(mid, max_faces=1800)
        b = data.get("bounds") or {}
        sig = (
            data.get("total_vertices"),
            data.get("total_faces"),
            tuple(b.get("min") or ()),
            tuple(b.get("max") or ()),
        )
        if not data.get("vertices") or not data.get("faces") or sig in seen_sigs:
            return False
        write_json(os.path.join(mesh_dir, safe_mesh_filename(mid)), data)
        seen_ids.add(mid)
        seen_sigs.add(sig)
        bundled_meshes.append(m)
        return True

    for mid in curated_ids:
        if mid in by_id:
            try_add(by_id[mid])

    # Top up per category up to 6 if any curated ID was missing or deduplicated
    for cat in ("RICKETTS", "MOLA_AUV", "LRAUV", "ocean_sim"):
        cat_count = sum(1 for m in bundled_meshes if m.get("category") == cat)
        if cat_count >= 6:
            continue
        fallback_pool = sorted(
            by_cat.get(cat, []),
            key=lambda x: (
                1 if "_phy" in x["id"].lower() else 0,
                1 if "/rviz/" in x.get("rel_path", "").lower() else 0,
                x.get("size_bytes", 9e9),
            ),
        )
        for m in fallback_pool:
            if cat_count >= 6:
                break
            if try_add(m):
                cat_count += 1

    ro_static = dict(ro)
    ro_static["meshes"] = bundled_meshes
    write_json(os.path.join(OUT_DATA_DIR, "robotics_overview.json"), ro_static)
    print(f"  Robotics static data built: {len(bundled_meshes)} 3D meshes")


def main():
    print("Building GitHub Pages static bundle in docs/ ...")
    copy_static_shell()
    build_turtles_data()
    build_ceti_data()
    build_bioacoustics_data()
    build_robotics_data()
    print("Done! Static bundle ready in docs/")


if __name__ == "__main__":
    main()
