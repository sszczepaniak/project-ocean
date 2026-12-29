#!/usr/bin/env python3
"""
Pure-Python 3.9 ETL for Project Ocean - Module 1:
Sea Turtle Telemetry, Dive Profiler & Habitat Monitoring Observatory.

Builds app/data/ocean_turtles.db from:
  1. repos/04-sea-turtles/dataset-seaturtle-swio-2021 (SWIO bio-logger CSVs)
  2. repos/04-sea-turtles/SeaTurtleModelingFramework/input (Mediterranean XLSX)

Also computes Welch t-test / Cohen's d statistics and fits a real
L2-regularized Logistic Regression habitat suitability model (pure Python).
"""

import collections
import csv
import json
import math
import os
import random
import re
import sqlite3
import time
import xml.etree.ElementTree as ET
import zipfile

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT_DIR, "app")
DB_PATH = os.path.join(APP_DIR, "data", "ocean_turtles.db")

SWIO_DIR = os.path.join(ROOT_DIR, "repos", "04-sea-turtles", "dataset-seaturtle-swio-2021")
MED_DIR = os.path.join(ROOT_DIR, "repos", "04-sea-turtles", "SeaTurtleModelingFramework", "input")

DEPTHS = [0, 5, 10, 15, 20, 30, 60, 100]


def to_float(val, default=None):
    if val is None:
        return default
    s = str(val).strip()
    if not s or s.lower() == "nan" or s.lower() == "none":
        return default
    try:
        v = float(s)
        if math.isnan(v) or math.isinf(v):
            return default
        return v
    except ValueError:
        return default


def to_int(val, default=None):
    f = to_float(val, None)
    if f is None:
        return default
    return int(round(f))


def round_opt(val, ndigits=3):
    if val is None:
        return None
    return round(val, ndigits)


def parse_hour_utc(time_iso):
    if not time_iso or len(time_iso) < 13:
        return None
    try:
        return int(time_iso[11:13])
    except ValueError:
        return None


def parse_list_json(raw, ndigits=2):
    if not raw:
        return "[]"
    s = str(raw).strip()
    if not s.startswith("["):
        return "[]"
    try:
        arr = json.loads(s)
        out = []
        for x in arr:
            if x is None:
                out.append(None)
            else:
                try:
                    fx = float(x)
                    out.append(None if (math.isnan(fx) or math.isinf(fx)) else round(fx, ndigits))
                except (ValueError, TypeError):
                    out.append(None)
        return json.dumps(out, separators=(",", ":"))
    except json.JSONDecodeError:
        return "[]"


def col_idx_from_ref(cell_ref):
    m = re.match(r"([A-Z]+)", cell_ref)
    if not m:
        return -1
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def iter_xlsx_rows(path):
    """Stream rows from sheet1.xml of an XLSX file as dicts keyed by header name."""
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    tag_si = "{" + ns_main + "}si"
    tag_t = "{" + ns_main + "}t"
    tag_row = "{" + ns_main + "}row"
    tag_v = "{" + ns_main + "}v"

    with zipfile.ZipFile(path, "r") as z:
        shared_strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall(tag_si):
                shared_strings.append("".join(t.text or "" for t in si.iter(tag_t)))

        headers = {}
        with z.open("xl/worksheets/sheet1.xml") as sf:
            for _ev, elem in ET.iterparse(sf, events=("end",)):
                if elem.tag != tag_row:
                    continue
                rnum = int(elem.attrib.get("r", "0"))
                row_by_col = {}
                for c in elem:
                    ref = c.attrib.get("r", "")
                    ci = col_idx_from_ref(ref)
                    if ci < 0:
                        continue
                    ctype = c.attrib.get("t")
                    v_el = c.find(tag_v)
                    if v_el is not None and v_el.text is not None:
                        val = shared_strings[int(v_el.text)] if ctype == "s" else v_el.text
                        row_by_col[ci] = val
                elem.clear()
                if rnum == 1:
                    headers = {ci: str(name).strip() for ci, name in row_by_col.items()}
                else:
                    row_dict = {}
                    for ci, name in headers.items():
                        row_dict[name] = row_by_col.get(ci)
                    yield row_dict


def create_schema(conn):
    cur = conn.cursor()
    cur.executescript(
        """
        DROP TABLE IF EXISTS swio_dives;
        DROP TABLE IF EXISTS swio_turtles;
        DROP TABLE IF EXISTS swio_gateways;
        DROP TABLE IF EXISTS swio_sites;
        DROP TABLE IF EXISTS med_observations;
        DROP TABLE IF EXISTS meta_cache;

        CREATE TABLE swio_turtles (
            name TEXT PRIMARY KEY,
            dev_eui TEXT,
            location TEXT,
            zone TEXT,
            capture_time TEXT,
            capture_lat REAL,
            capture_lng REAL,
            release_lat REAL,
            release_lng REAL,
            species TEXT,
            scientific_name TEXT,
            weight_kg REAL,
            length_curv_cm REAL,
            width_curv_cm REAL,
            length_straight_cm REAL,
            msg_count INTEGER,
            total_dives_reported REAL,
            msg_loss_count REAL,
            msg_loss_pct REAL,
            tx_period_days REAL,
            last_batt_v REAL,
            avg_msg_period_hrs REAL,
            failure_freq REAL,
            dive_rows INTEGER DEFAULT 0,
            mean_maxdepth_m REAL,
            max_maxdepth_m REAL,
            mean_tdive_s REAL,
            max_tdive_s REAL,
            mean_temp_c REAL
        );

        CREATE TABLE swio_gateways (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            eui TEXT,
            network TEXT,
            short_id TEXT,
            lat REAL,
            lng REAL
        );

        CREATE TABLE swio_sites (
            location TEXT PRIMARY KEY,
            total_messages REAL,
            total_dives REAL,
            total_msg_loss REAL,
            avg_msg_loss_pct REAL,
            tx_period_days REAL,
            total_failures REAL,
            daily_lost REAL,
            daily_received REAL
        );

        CREATE TABLE swio_dives (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            time_iso TEXT,
            hour_utc INTEGER,
            turtle_name TEXT,
            dev_eui TEXT,
            location TEXT,
            dive_id REAL,
            fcnt REAL,
            gateway_id REAL,
            batt_v REAL,
            rssi REAL,
            snr REAL,
            temp_c REAL,
            tdive_s REAL,
            tsurf_pre_s REAL,
            tsurf_post_s REAL,
            profile_tstep_s REAL,
            maxdepth_m REAL,
            avgdepth_m REAL,
            dive_variability REAL,
            dive_rate_of_change REAL,
            dive_activity_phases REAL,
            time_of_day TEXT,
            date_month TEXT,
            maxdepth_cat TEXT,
            tdive_cat TEXT,
            profile_m_json TEXT,
            histo_json TEXT
        );

        CREATE TABLE med_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT,
            tag_id TEXT,
            date_iso TEXT,
            lat REAL,
            lon REAL,
            depth_m REAL,
            habitat TEXT,
            season TEXT,
            temp_0m REAL,
            temp_30m REAL,
            temp_100m REAL,
            sal_0m REAL,
            curr_0m REAL,
            curr_u_0m REAL,
            curr_v_0m REAL,
            mld REAL,
            surf_chl REAL,
            prim_prod_0m REAL,
            nitrate_0m REAL,
            phosphate_0m REAL,
            density_0m REAL,
            bvf REAL,
            profile_json TEXT
        );

        CREATE TABLE meta_cache (
            key TEXT PRIMARY KEY,
            value_json TEXT
        );
        """
    )
    conn.commit()


def load_swio(conn):
    cur = conn.cursor()

    # 1. Gateways
    gw_path = os.path.join(SWIO_DIR, "data", "gw_info_summary.csv")
    gw_rows = []
    with open(gw_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            gw_rows.append(
                (
                    row.get("name", "").strip(),
                    row.get("eui", "").strip(),
                    row.get("network", "").strip().lower(),
                    row.get("shortid", "").strip(),
                    to_float(row.get("lat")),
                    to_float(row.get("lng")),
                )
            )
    cur.executemany(
        "INSERT INTO swio_gateways (name, eui, network, short_id, lat, lng) VALUES (?, ?, ?, ?, ?, ?)",
        gw_rows,
    )

    # 2. Sites
    sites_path = os.path.join(SWIO_DIR, "output", "nb_dive_and_msgloss_per_sites.csv")
    site_rows = []
    with open(sites_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            site_rows.append(
                (
                    row.get("Location", "").strip().lower(),
                    to_float(row.get("Total Messages")),
                    to_float(row.get("Total Dives")),
                    to_float(row.get("Total Message Loss")),
                    to_float(row.get("Average Message Loss Percentage")),
                    to_float(row.get("Total Transmission Period (days)")),
                    to_float(row.get("Total Failures")),
                    to_float(row.get("Daily Number of Messages Lost")),
                    to_float(row.get("Daily Number of Messages Received")),
                )
            )
    cur.executemany(
        """INSERT INTO swio_sites (
            location, total_messages, total_dives, total_msg_loss, avg_msg_loss_pct,
            tx_period_days, total_failures, daily_lost, daily_received
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        site_rows,
    )

    # 3. Turtle loss/stats summary
    loss_by_name = {}
    loss_path = os.path.join(SWIO_DIR, "output", "nb_dive_and_msgloss_per_turtle.csv")
    with open(loss_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            name = row.get("Name", "").strip()
            if name:
                loss_by_name[name] = row

    # 4. Turtles metadata
    tag_path = os.path.join(SWIO_DIR, "data", "tag_info_summary.csv")
    turtle_rows = []
    with open(tag_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            name = row.get("Name", "").strip()
            loss = loss_by_name.get(name, {})
            turtle_rows.append(
                (
                    name,
                    row.get("DevEUI", "").strip(),
                    row.get("Location", "").strip().lower(),
                    row.get("Zone", "").strip(),
                    row.get("CaptureReleaseTime", "").strip(),
                    to_float(row.get("CaptureLat")),
                    to_float(row.get("CaptureLng")),
                    to_float(row.get("ReleaseLat")),
                    to_float(row.get("ReleaseLng")),
                    row.get("Specie", "").strip(),
                    row.get("ScientificName", "").strip(),
                    to_float(row.get("Weight_kg")),
                    to_float(row.get("LengthCurv_cm")),
                    to_float(row.get("WidthCurv_cm")),
                    to_float(row.get("LengthStraight_cm")),
                    to_int(loss.get("Number of Messages")),
                    to_float(loss.get("Number of Dives")),
                    to_float(loss.get("Message Loss Count")),
                    to_float(loss.get("Message Loss Percentage")),
                    to_float(loss.get("Transmission period")),
                    to_float(loss.get("Last battery level V")),
                    to_float(loss.get("Average Period Between Messages (hrs)")),
                    to_float(loss.get("Frequency of Failures")),
                )
            )
    cur.executemany(
        """INSERT INTO swio_turtles (
            name, dev_eui, location, zone, capture_time, capture_lat, capture_lng,
            release_lat, release_lng, species, scientific_name, weight_kg,
            length_curv_cm, width_curv_cm, length_straight_cm,
            msg_count, total_dives_reported, msg_loss_count, msg_loss_pct,
            tx_period_days, last_batt_v, avg_msg_period_hrs, failure_freq
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        turtle_rows,
    )

    # 5. Dives (98,642 rows)
    dives_path = os.path.join(SWIO_DIR, "data", "iot_all_turtles_labelled.csv")
    batch = []
    count = 0
    with open(dives_path, "r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            t_iso = (row.get("_time") or "").strip()
            raw_temp = to_float(row.get("temperature"))
            raw_batt = to_float(row.get("battLevel_mV"))
            temp_c = round(raw_temp / 100.0, 2) if raw_temp is not None else None
            batt_v = round(raw_batt / 1000.0, 3) if raw_batt is not None else None
            batch.append(
                (
                    t_iso,
                    parse_hour_utc(t_iso),
                    (row.get("Name") or "").strip(),
                    (row.get("devEUI") or "").strip(),
                    (row.get("location") or "").strip().lower(),
                    to_float(row.get("diveID")),
                    to_float(row.get("fcnt")),
                    to_float(row.get("gatewayID")),
                    batt_v,
                    to_float(row.get("rssi")),
                    to_float(row.get("snr")),
                    temp_c,
                    round_opt(to_float(row.get("tdive_s")), 1),
                    round_opt(to_float(row.get("tsurf_predive_s")), 1),
                    round_opt(to_float(row.get("tsurf_postdive_s")), 1),
                    round_opt(to_float(row.get("profile_tstep_s")), 1),
                    round_opt(to_float(row.get("maxdepth_m")), 2),
                    round_opt(to_float(row.get("avgdepth_m")), 2),
                    round_opt(to_float(row.get("dive_variability")), 4),
                    round_opt(to_float(row.get("dive_rate_of_change")), 4),
                    round_opt(to_float(row.get("dive_activity_phases")), 1),
                    (row.get("time_of_day") or "").strip().lower(),
                    (row.get("date_month") or "").strip(),
                    (row.get("maxdepth_m_category") or "").strip().lower(),
                    (row.get("tdive_s_category") or "").strip().lower(),
                    parse_list_json(row.get("profile_m"), 2),
                    parse_list_json(row.get("diveDeepHisto"), 1),
                )
            )
            count += 1
            if len(batch) >= 5000:
                cur.executemany(
                    """INSERT INTO swio_dives (
                        time_iso, hour_utc, turtle_name, dev_eui, location, dive_id, fcnt,
                        gateway_id, batt_v, rssi, snr, temp_c, tdive_s, tsurf_pre_s, tsurf_post_s,
                        profile_tstep_s, maxdepth_m, avgdepth_m, dive_variability,
                        dive_rate_of_change, dive_activity_phases, time_of_day, date_month,
                        maxdepth_cat, tdive_cat, profile_m_json, histo_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    batch,
                )
                batch = []
    if batch:
        cur.executemany(
            """INSERT INTO swio_dives (
                time_iso, hour_utc, turtle_name, dev_eui, location, dive_id, fcnt,
                gateway_id, batt_v, rssi, snr, temp_c, tdive_s, tsurf_pre_s, tsurf_post_s,
                profile_tstep_s, maxdepth_m, avgdepth_m, dive_variability,
                dive_rate_of_change, dive_activity_phases, time_of_day, date_month,
                maxdepth_cat, tdive_cat, profile_m_json, histo_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            batch,
        )

    # Update live per-turtle aggregates from swio_dives
    cur.execute(
        """
        UPDATE swio_turtles
        SET
            dive_rows = COALESCE((SELECT COUNT(*) FROM swio_dives d WHERE d.turtle_name = swio_turtles.name), 0),
            mean_maxdepth_m = (SELECT ROUND(AVG(maxdepth_m), 2) FROM swio_dives d WHERE d.turtle_name = swio_turtles.name),
            max_maxdepth_m = (SELECT ROUND(MAX(maxdepth_m), 2) FROM swio_dives d WHERE d.turtle_name = swio_turtles.name),
            mean_tdive_s = (SELECT ROUND(AVG(tdive_s), 1) FROM swio_dives d WHERE d.turtle_name = swio_turtles.name),
            max_tdive_s = (SELECT ROUND(MAX(tdive_s), 1) FROM swio_dives d WHERE d.turtle_name = swio_turtles.name),
            mean_temp_c = (SELECT ROUND(AVG(temp_c), 2) FROM swio_dives d WHERE d.turtle_name = swio_turtles.name)
        """
    )

    cur.executescript(
        """
        CREATE INDEX idx_dives_turtle_time ON swio_dives(turtle_name, time_iso);
        CREATE INDEX idx_dives_loc_time ON swio_dives(location, time_iso);
        CREATE INDEX idx_dives_tod ON swio_dives(time_of_day);
        CREATE INDEX idx_dives_depth ON swio_dives(maxdepth_m);
        """
    )
    conn.commit()
    return len(turtle_rows), len(gw_rows), len(site_rows), count


def load_med(conn):
    cur = conn.cursor()
    counts = {}

    for status, rel_path in [
        ("presence", os.path.join("presence", "features.xlsx")),
        ("absence", os.path.join("absence", "features.xlsx")),
    ]:
        full_path = os.path.join(MED_DIR, rel_path)
        batch = []
        n = 0
        for row in iter_xlsx_rows(full_path):
            lat = to_float(row.get("Latitude"))
            lon = to_float(row.get("Longitude"))
            if lat is None or lon is None:
                continue

            prof = {
                "temp": [round_opt(to_float(row.get(f"Temperature_{d}m")), 3) for d in DEPTHS],
                "sal": [round_opt(to_float(row.get(f"Salinity_{d}m")), 3) for d in DEPTHS],
                "curr": [round_opt(to_float(row.get(f"Currents_Intensity_{d}m")), 4) for d in DEPTHS],
                "chl": [round_opt(to_float(row.get(f"3D-Chlorophyll_{d}m")), 4) for d in DEPTHS],
                "pp": [round_opt(to_float(row.get(f"Primary_Production_{d}m")), 4) for d in DEPTHS],
                "nitrate": [round_opt(to_float(row.get(f"Nitrate_{d}m")), 4) for d in DEPTHS],
                "density": [round_opt(to_float(row.get(f"Density_{d}m")), 3) for d in DEPTHS],
            }

            tag_id = (row.get("Tag_ID") or "").strip() if status == "presence" else ""
            habitat = (row.get("Habitat") or "").strip().lower() if status == "presence" else ""
            season = (row.get("Season") or "").strip().lower()

            batch.append(
                (
                    status,
                    tag_id,
                    (row.get("Date") or "").strip(),
                    round(lat, 6),
                    round(lon, 6),
                    round_opt(to_float(row.get("Depth")), 2),
                    habitat,
                    season,
                    round_opt(to_float(row.get("Temperature_0m")), 3),
                    round_opt(to_float(row.get("Temperature_30m")), 3),
                    round_opt(to_float(row.get("Temperature_100m")), 3),
                    round_opt(to_float(row.get("Salinity_0m")), 3),
                    round_opt(to_float(row.get("Currents_Intensity_0m")), 4),
                    round_opt(to_float(row.get("U_Currents_Component_0m")), 4),
                    round_opt(to_float(row.get("V_Currents_Component_0m")), 4),
                    round_opt(to_float(row.get("Mixed_Layer_Depth")), 3),
                    round_opt(to_float(row.get("Surface_Chlorophyll")), 4),
                    round_opt(to_float(row.get("Primary_Production_0m")), 4),
                    round_opt(to_float(row.get("Nitrate_0m")), 4),
                    round_opt(to_float(row.get("Phosphate_0m")), 4),
                    round_opt(to_float(row.get("Density_0m")), 3),
                    round_opt(to_float(row.get("Squared_Brunt_Vaisala_Frequency")), 6),
                    json.dumps(prof, separators=(",", ":")),
                )
            )
            n += 1
            if len(batch) >= 2000:
                cur.executemany(
                    """INSERT INTO med_observations (
                        status, tag_id, date_iso, lat, lon, depth_m, habitat, season,
                        temp_0m, temp_30m, temp_100m, sal_0m, curr_0m, curr_u_0m, curr_v_0m,
                        mld, surf_chl, prim_prod_0m, nitrate_0m, phosphate_0m, density_0m,
                        bvf, profile_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    batch,
                )
                batch = []
        if batch:
            cur.executemany(
                """INSERT INTO med_observations (
                    status, tag_id, date_iso, lat, lon, depth_m, habitat, season,
                    temp_0m, temp_30m, temp_100m, sal_0m, curr_0m, curr_u_0m, curr_v_0m,
                    mld, surf_chl, prim_prod_0m, nitrate_0m, phosphate_0m, density_0m,
                    bvf, profile_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                batch,
            )
        counts[status] = n

    cur.executescript(
        """
        CREATE INDEX idx_med_status_tag_date ON med_observations(status, tag_id, date_iso);
        CREATE INDEX idx_med_status_season_hab ON med_observations(status, season, habitat);
        """
    )
    conn.commit()
    return counts


def welch_stats(xs, ys):
    nx = len(xs)
    ny = len(ys)
    if nx < 2 or ny < 2:
        return None
    mx = sum(xs) / nx
    my = sum(ys) / ny
    vx = sum((x - mx) ** 2 for x in xs) / (nx - 1)
    vy = sum((y - my) ** 2 for y in ys) / (ny - 1)
    sx = math.sqrt(vx)
    sy = math.sqrt(vy)
    se = math.sqrt(vx / nx + vy / ny)
    t_val = (mx - my) / se if se > 1e-12 else 0.0
    pooled = math.sqrt(((nx - 1) * vx + (ny - 1) * vy) / (nx + ny - 2))
    cohens_d = (mx - my) / pooled if pooled > 1e-12 else 0.0
    p_val = math.erfc(abs(t_val) / math.sqrt(2.0))
    return {
        "n_a": nx,
        "n_b": ny,
        "mean_a": round(mx, 4),
        "std_a": round(sx, 4),
        "mean_b": round(my, 4),
        "std_b": round(sy, 4),
        "welch_t": round(t_val, 3),
        "cohens_d": round(cohens_d, 3),
        "p_value": p_val,
    }


def quantile(sorted_vals, q):
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def sigmoid(z):
    if z >= 35.0:
        return 1.0 - 1e-15
    if z <= -35.0:
        return 1e-15
    return 1.0 / (1.0 + math.exp(-z))


def roc_auc_score(y_true, y_score):
    pairs = sorted(zip(y_score, y_true), key=lambda p: p[0])
    n_pos = sum(y_true)
    n_neg = len(y_true) - n_pos
    if n_pos == 0 or n_neg == 0:
        return 0.5
    rank_sum = 0.0
    i = 0
    n = len(pairs)
    while i < n:
        j = i + 1
        while j < n and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = 0.5 * (i + 1 + j)
        for k in range(i, j):
            if pairs[k][1] == 1:
                rank_sum += avg_rank
        i = j
    return (rank_sum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def fit_logistic_model(rows):
    """
    Fit L2-regularized Logistic Regression (presence vs absence) using batch
    gradient descent with Adam optimizer on standardized numeric features
    + season one-hot (winter = reference). Deterministic seed 42, 80/20 stratified split.
    """
    num_features = [
        ("depth_m", "Głębokość dna [m]"),
        ("temp_0m", "Temperatura 0m [°C]"),
        ("temp_30m", "Temperatura 30m [°C]"),
        ("sal_0m", "Zasolenie 0m [PSU]"),
        ("curr_0m", "Prędkość prądu 0m [m/s]"),
        ("mld", "Warstwa mieszana MLD [m]"),
        ("surf_chl", "Chlorofil pow. [mg/m³]"),
        ("prim_prod_0m", "Produkcja pierw. 0m"),
    ]
    season_dummies = [
        ("season_spring", "spring"),
        ("season_summer", "summer"),
        ("season_autumn", "autumn"),
    ]
    all_names = [k for k, _ in num_features] + [k for k, _ in season_dummies]

    pos = []
    neg = []
    for r in rows:
        vals = [r[k] for k, _ in num_features]
        if any(v is None for v in vals):
            continue
        season = r["season"]
        vec = vals + [1.0 if season == s else 0.0 for _, s in season_dummies]
        y = 1 if r["status"] == "presence" else 0
        if y == 1:
            pos.append((vec, y))
        else:
            neg.append((vec, y))

    rng = random.Random(42)
    rng.shuffle(pos)
    rng.shuffle(neg)

    p_split = int(len(pos) * 0.8)
    n_split = int(len(neg) * 0.8)
    train = pos[:p_split] + neg[:n_split]
    test = pos[p_split:] + neg[n_split:]
    rng.shuffle(train)
    rng.shuffle(test)

    n_tr = len(train)
    d = len(all_names)

    # Standardize numeric features using TRAIN split only (avoid leakage)
    means = [0.0] * d
    stds = [1.0] * d
    for j in range(len(num_features)):
        col = [x[j] for x, _ in train]
        m = sum(col) / n_tr
        v = sum((val - m) ** 2 for val in col) / n_tr
        means[j] = m
        stds[j] = math.sqrt(v) if v > 1e-12 else 1.0

    X_tr = [[(x[j] - means[j]) / stds[j] for j in range(d)] for x, _ in train]
    y_tr = [y for _, y in train]
    X_te = [[(x[j] - means[j]) / stds[j] for j in range(d)] for x, _ in test]
    y_te = [y for _, y in test]

    # Adam batch optimization with mild L2 penalty
    w = [0.0] * d
    b = 0.0
    m_w = [0.0] * d
    v_w = [0.0] * d
    m_b = 0.0
    v_b = 0.0
    lr = 0.08
    beta1 = 0.9
    beta2 = 0.999
    eps = 1e-8
    l2 = 0.002

    for step in range(1, 221):
        gw = [0.0] * d
        gb = 0.0
        for i in range(n_tr):
            xi = X_tr[i]
            z = b
            for j in range(d):
                z += w[j] * xi[j]
            err = sigmoid(z) - y_tr[i]
            gb += err
            for j in range(d):
                gw[j] += err * xi[j]
        inv_n = 1.0 / n_tr
        gb *= inv_n
        for j in range(d):
            gw[j] = gw[j] * inv_n + l2 * w[j]

        m_b = beta1 * m_b + (1 - beta1) * gb
        v_b = beta2 * v_b + (1 - beta2) * (gb * gb)
        mb_hat = m_b / (1 - beta1 ** step)
        vb_hat = v_b / (1 - beta2 ** step)
        b -= lr * mb_hat / (math.sqrt(vb_hat) + eps)

        b1c = 1 - beta1 ** step
        b2c = 1 - beta2 ** step
        for j in range(d):
            m_w[j] = beta1 * m_w[j] + (1 - beta1) * gw[j]
            v_w[j] = beta2 * v_w[j] + (1 - beta2) * (gw[j] * gw[j])
            w[j] -= lr * (m_w[j] / b1c) / (math.sqrt(v_w[j] / b2c) + eps)

    # Evaluate on holdout test set
    def predict_probs(X):
        out = []
        for xi in X:
            z = b
            for j in range(d):
                z += w[j] * xi[j]
            out.append(sigmoid(z))
        return out

    probs_te = predict_probs(X_te)
    acc_te = sum(1 for p, y in zip(probs_te, y_te) if (1 if p >= 0.5 else 0) == y) / len(y_te)
    auc_te = roc_auc_score(y_te, probs_te)

    # Feature ranges for UI sliders (from all complete rows)
    all_rows = pos + neg
    ranges = {}
    for j, (key, label) in enumerate(num_features):
        col = sorted(x[j] for x, _ in all_rows)
        ranges[key] = {
            "label": label,
            "min": round(col[0], 4),
            "p5": round(quantile(col, 0.05), 4),
            "median": round(quantile(col, 0.50), 4),
            "p95": round(quantile(col, 0.95), 4),
            "max": round(col[-1], 4),
        }

    return {
        "model_type": "L2 Logistic Regression (Pure Python, 80/20 stratified split)",
        "reference_season": "winter",
        "feature_names": all_names,
        "numeric_features": [{"key": k, "label": l} for k, l in num_features],
        "weights": [round(x, 6) for x in w],
        "intercept": round(b, 6),
        "means": [round(x, 6) for x in means],
        "stds": [round(x, 6) for x in stds],
        "feature_ranges": ranges,
        "train_rows": n_tr,
        "test_rows": len(test),
        "test_accuracy": round(acc_te, 4),
        "test_roc_auc": round(auc_te, 4),
    }


def compute_meta_cache(conn):
    cur = conn.cursor()
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # --- Overview ---
    swio_turtles_n = cur.execute("SELECT COUNT(*) FROM swio_turtles").fetchone()[0]
    swio_dives_n = cur.execute("SELECT COUNT(*) FROM swio_dives").fetchone()[0]
    swio_gw_n = cur.execute("SELECT COUNT(*) FROM swio_gateways").fetchone()[0]
    med_pres_n = cur.execute("SELECT COUNT(*) FROM med_observations WHERE status='presence'").fetchone()[0]
    med_abs_n = cur.execute("SELECT COUNT(*) FROM med_observations WHERE status='absence'").fetchone()[0]
    med_tags_n = cur.execute("SELECT COUNT(DISTINCT tag_id) FROM med_observations WHERE status='presence'").fetchone()[0]
    swio_max_depth = cur.execute("SELECT ROUND(MAX(maxdepth_m), 2) FROM swio_dives").fetchone()[0]
    swio_mean_depth = cur.execute("SELECT ROUND(AVG(maxdepth_m), 2) FROM swio_dives").fetchone()[0]
    swio_mean_temp = cur.execute("SELECT ROUND(AVG(temp_c), 2) FROM swio_dives").fetchone()[0]
    swio_time_range = cur.execute("SELECT MIN(time_iso), MAX(time_iso) FROM swio_dives").fetchone()
    med_time_range = cur.execute("SELECT MIN(date_iso), MAX(date_iso) FROM med_observations WHERE status='presence'").fetchone()

    species_counts = [
        {"species": r[0], "count": r[1]}
        for r in cur.execute("SELECT species, COUNT(*) FROM swio_turtles GROUP BY species ORDER BY COUNT(*) DESC").fetchall()
    ]
    med_season_habitat = [
        {"season": r[0], "habitat": r[1], "count": r[2]}
        for r in cur.execute(
            "SELECT season, habitat, COUNT(*) FROM med_observations WHERE status='presence' GROUP BY season, habitat"
        ).fetchall()
    ]

    overview = {
        "swio_turtles": swio_turtles_n,
        "swio_dives": swio_dives_n,
        "swio_gateways": swio_gw_n,
        "swio_max_depth_m": swio_max_depth,
        "swio_mean_depth_m": swio_mean_depth,
        "swio_mean_temp_c": swio_mean_temp,
        "swio_date_start": (swio_time_range[0] or "")[:10],
        "swio_date_end": (swio_time_range[1] or "")[:10],
        "med_presence": med_pres_n,
        "med_absence": med_abs_n,
        "med_tags": med_tags_n,
        "med_date_start": (med_time_range[0] or "")[:10],
        "med_date_end": (med_time_range[1] or "")[:10],
        "species_counts": species_counts,
        "med_season_habitat": med_season_habitat,
    }

    # --- Mediterranean Habitat Stats + Logistic Model ---
    compare_vars = [
        ("depth_m", "Głębokość dna [m]"),
        ("temp_0m", "Temperatura 0m [°C]"),
        ("temp_30m", "Temperatura 30m [°C]"),
        ("temp_100m", "Temperatura 100m [°C]"),
        ("sal_0m", "Zasolenie 0m [PSU]"),
        ("curr_0m", "Prędkość prądu 0m [m/s]"),
        ("mld", "Warstwa mieszana MLD [m]"),
        ("surf_chl", "Chlorofil pow. [mg/m³]"),
        ("prim_prod_0m", "Produkcja pierw. 0m"),
        ("nitrate_0m", "Azotany 0m"),
        ("density_0m", "Gęstość wody 0m"),
    ]

    med_rows = cur.execute(
        """SELECT status, habitat, season, depth_m, temp_0m, temp_30m, temp_100m,
                  sal_0m, curr_0m, mld, surf_chl, prim_prod_0m, nitrate_0m, density_0m
           FROM med_observations"""
    ).fetchall()

    pres_vs_abs = []
    coastal_vs_pelagic = []
    for key, label in compare_vars:
        p_vals = [r[key] for r in med_rows if r["status"] == "presence" and r[key] is not None]
        a_vals = [r[key] for r in med_rows if r["status"] == "absence" and r[key] is not None]
        st_pa = welch_stats(p_vals, a_vals)
        if st_pa:
            st_pa["variable"] = key
            st_pa["label"] = label
            pres_vs_abs.append(st_pa)

        c_vals = [r[key] for r in med_rows if r["status"] == "presence" and r["habitat"] == "coastal" and r[key] is not None]
        pel_vals = [r[key] for r in med_rows if r["status"] == "presence" and r["habitat"] == "pelagic" and r[key] is not None]
        st_cp = welch_stats(c_vals, pel_vals)
        if st_cp:
            st_cp["variable"] = key
            st_cp["label"] = label
            coastal_vs_pelagic.append(st_cp)

    logistic_model = fit_logistic_model(med_rows)

    med_habitat_stats = {
        "presence_vs_absence": pres_vs_abs,
        "coastal_vs_pelagic": coastal_vs_pelagic,
        "logistic_model": logistic_model,
    }

    cur.execute(
        "INSERT OR REPLACE INTO meta_cache (key, value_json) VALUES (?, ?)",
        ("overview", json.dumps(overview, separators=(",", ":"))),
    )
    cur.execute(
        "INSERT OR REPLACE INTO meta_cache (key, value_json) VALUES (?, ?)",
        ("med_habitat_stats", json.dumps(med_habitat_stats, separators=(",", ":"))),
    )
    conn.commit()
    return overview, logistic_model


def main():
    t0 = time.time()
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    print(f"Building {DB_PATH} ...")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute("PRAGMA temp_store=MEMORY")

    create_schema(conn)
    nt, ng, ns, nd = load_swio(conn)
    print(f"  SWIO loaded: turtles={nt}, gateways={ng}, sites={ns}, dives={nd}")

    med_counts = load_med(conn)
    print(f"  MED loaded: {med_counts}")

    overview, model = compute_meta_cache(conn)
    print(f"  Overview KPIs: {overview['swio_dives']} dives, {overview['med_presence']} presence, {overview['med_absence']} absence")
    print(f"  Logistic model (train={model['train_rows']}, test={model['test_rows']}): accuracy={model['test_accuracy']}, roc_auc={model['test_roc_auc']}")

    conn.execute("VACUUM")
    conn.close()
    sz_mb = os.path.getsize(DB_PATH) / (1024 * 1024)
    print(f"Done in {time.time() - t0:.1f}s. DB size: {sz_mb:.1f} MB")


if __name__ == "__main__":
    main()
