#!/usr/bin/env python3
"""
Pure-Python 3.9 REST API + Static Server for Project Ocean - Module 1.
Serves app/static/* and queries app/data/ocean_turtles.db (read-only).

Usage:
    python3 app/server.py --host 127.0.0.1 --port 8765
"""

import argparse
import csv
import io
import json
import math
import mimetypes
import os
import re
import sqlite3
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(APP_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.loaders import bioacoustics as bio_loader
from app.loaders import ceti as ceti_loader
from app.loaders import robotics as robo_loader

STATIC_DIR = os.path.join(APP_DIR, "static")
DB_PATH = os.path.join(APP_DIR, "data", "ocean_turtles.db")

DEPTHS = [0, 5, 10, 15, 20, 30, 60, 100]
PROFILE_KEYS = ["temp", "sal", "curr", "chl", "pp", "nitrate", "density"]
_THREAD_LOCAL = threading.local()


def get_conn():
    conn = getattr(_THREAD_LOCAL, "conn", None)
    if conn is None:
        uri = f"file:{urllib.parse.quote(DB_PATH)}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        _THREAD_LOCAL.conn = conn
    return conn


def rows_to_dicts(rows):
    return [dict(r) for r in rows]


def quantile(sorted_vals, q):
    if not sorted_vals:
        return None
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return round(sorted_vals[lo], 4)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo), 4)


def parse_int_param(qs, key, default, lo=None, hi=None):
    raw = qs.get(key, [None])[0]
    if raw is None or raw == "":
        return default
    try:
        v = int(raw)
    except ValueError:
        return default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def parse_float_param(qs, key, default=None):
    raw = qs.get(key, [None])[0]
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def get_param(qs, key):
    val = qs.get(key, [None])[0]
    if val is None:
        return ""
    return val.strip()


def build_swio_dives_where(qs):
    clauses = []
    params = []
    turtle = get_param(qs, "turtle")
    if turtle and turtle.lower() != "all":
        clauses.append("turtle_name = ?")
        params.append(turtle)
    location = get_param(qs, "location").lower()
    if location and location != "all":
        clauses.append("location = ?")
        params.append(location)
    tod = get_param(qs, "time_of_day").lower()
    if tod and tod != "all":
        clauses.append("time_of_day = ?")
        params.append(tod)
    mcat = get_param(qs, "maxdepth_cat").lower()
    if mcat and mcat != "all":
        clauses.append("maxdepth_cat = ?")
        params.append(mcat)
    min_d = parse_float_param(qs, "min_depth")
    if min_d is not None:
        clauses.append("maxdepth_m >= ?")
        params.append(min_d)
    max_d = parse_float_param(qs, "max_depth")
    if max_d is not None:
        clauses.append("maxdepth_m <= ?")
        params.append(max_d)
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


def build_med_where(qs, default_status=None):
    clauses = []
    params = []
    status = get_param(qs, "status").lower()
    if status in ("presence", "absence"):
        clauses.append("status = ?")
        params.append(status)
    elif default_status:
        clauses.append("status = ?")
        params.append(default_status)

    tag_id = get_param(qs, "tag_id")
    if tag_id and tag_id.lower() != "all":
        clauses.append("tag_id = ?")
        params.append(tag_id)
    season = get_param(qs, "season").lower()
    if season and season != "all":
        clauses.append("season = ?")
        params.append(season)
    habitat = get_param(qs, "habitat").lower()
    if habitat and habitat != "all":
        clauses.append("habitat = ?")
        params.append(habitat)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


def downsample_rows(rows, max_points):
    n = len(rows)
    if max_points <= 0 or n <= max_points:
        return rows
    step = n / float(max_points)
    return [rows[int(i * step)] for i in range(max_points)]


class OceanHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        # Quiet request logging except errors
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_bytes(self, body, content_type, status=200, headers=None):
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if headers:
                for k, v in headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def stream_file_range(self, file_path, content_type):
        size = os.path.getsize(file_path)
        range_hdr = self.headers.get("Range")
        start = 0
        end = size - 1 if size > 0 else 0
        status = 200
        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-cache",
        }

        if range_hdr:
            m = re.match(r"^\s*bytes=(\d*)-(\d*)\s*$", range_hdr)
            if not m or (m.group(1) == "" and m.group(2) == "") or size == 0:
                self.send_json_with_headers(
                    {"error": "Range Not Satisfiable"},
                    status=416,
                    headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"},
                )
                return
            s_str, e_str = m.group(1), m.group(2)
            if s_str == "":
                # Suffix range: bytes=-N
                suffix_len = int(e_str)
                if suffix_len <= 0:
                    self.send_json_with_headers(
                        {"error": "Range Not Satisfiable"},
                        status=416,
                        headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"},
                    )
                    return
                start = max(0, size - suffix_len)
                end = size - 1
            else:
                start = int(s_str)
                end = int(e_str) if e_str != "" else (size - 1)
                if start >= size or end < start:
                    self.send_json_with_headers(
                        {"error": "Range Not Satisfiable"},
                        status=416,
                        headers={"Content-Range": f"bytes */{size}", "Accept-Ranges": "bytes"},
                    )
                    return
                end = min(end, size - 1)
            status = 206
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"

        length = (end - start + 1) if size > 0 else 0
        chunk_size = 65536
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()

            if length > 0:
                with open(file_path, "rb") as fh:
                    fh.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = fh.read(min(chunk_size, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def send_json_with_headers(self, payload, status=200, headers=None):
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            if headers:
                for k, v in headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/favicon.ico":
                try:
                    self.send_response(204)
                    self.send_header("Content-Length", "0")
                    self.send_header("Cache-Control", "public, max-age=86400")
                    self.end_headers()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
            if path.startswith("/api/"):
                self.route_api(path, qs)
            else:
                self.serve_static(path)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self.send_json({"error": str(exc)}, status=500)

    def serve_static(self, path):
        clean_path = urllib.parse.unquote(path)
        if clean_path == "/" or clean_path == "":
            rel = "index.html"
        else:
            rel = clean_path.lstrip("/")
        abs_static = os.path.abspath(STATIC_DIR)
        norm = os.path.normpath(os.path.join(abs_static, rel))
        try:
            in_static = os.path.commonpath([abs_static, norm]) == abs_static
        except ValueError:
            in_static = False
        if not in_static:
            self.send_bytes(b"Forbidden", "text/plain", status=403)
            return
        if not os.path.isfile(norm):
            self.send_bytes(b"Not found", "text/plain", status=404)
            return
        ctype, _ = mimetypes.guess_type(norm)
        if norm.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif norm.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif norm.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        elif norm.endswith(".geojson") or norm.endswith(".json"):
            ctype = "application/json; charset=utf-8"
        elif ctype is None:
            ctype = "application/octet-stream"

        with open(norm, "rb") as fh:
            data = fh.read()
        cache = "public, max-age=86400" if "/vendor/" in path else "no-cache"
        self.send_bytes(data, ctype, status=200, headers={"Cache-Control": cache})

    def route_api(self, path, qs):
        conn = get_conn()
        cur = conn.cursor()

        if path == "/api/overview":
            row = cur.execute("SELECT value_json FROM meta_cache WHERE key = 'overview'").fetchone()
            overview = json.loads(row[0]) if row else {}
            sites = rows_to_dicts(cur.execute("SELECT * FROM swio_sites ORDER BY location").fetchall())
            gateways = rows_to_dicts(cur.execute("SELECT * FROM swio_gateways ORDER BY network, name").fetchall())
            turtles = rows_to_dicts(
                cur.execute(
                    """SELECT name, location, species, scientific_name, weight_kg, length_curv_cm,
                              release_lat, release_lng, dive_rows, mean_maxdepth_m, max_maxdepth_m,
                              mean_tdive_s, msg_loss_pct
                       FROM swio_turtles ORDER BY name"""
                ).fetchall()
            )
            self.send_json({
                "overview": overview,
                "swio_sites": sites,
                "swio_gateways": gateways,
                "swio_turtles_brief": turtles,
            })
            return

        if path == "/api/swio/turtles":
            turtles = rows_to_dicts(cur.execute("SELECT * FROM swio_turtles ORDER BY location, name").fetchall())
            gateways = rows_to_dicts(cur.execute("SELECT * FROM swio_gateways ORDER BY network, name").fetchall())
            sites = rows_to_dicts(cur.execute("SELECT * FROM swio_sites ORDER BY location").fetchall())
            self.send_json({"turtles": turtles, "gateways": gateways, "sites": sites})
            return

        if path == "/api/swio/dives":
            where_sql, params = build_swio_dives_where(qs)
            sort_key = get_param(qs, "sort") or "time_asc"
            order_map = {
                "time_asc": "time_iso ASC",
                "time_desc": "time_iso DESC",
                "depth_desc": "maxdepth_m DESC, time_iso ASC",
                "duration_desc": "tdive_s DESC, time_iso ASC",
                "variability_desc": "dive_variability DESC, time_iso ASC",
            }
            order_sql = order_map.get(sort_key, "time_iso ASC")
            limit = parse_int_param(qs, "limit", 300, 1, 1500)
            offset = parse_int_param(qs, "offset", 0, 0, 1000000)
            stride = parse_int_param(qs, "stride", 0, 0, 1000)

            summary_row = cur.execute(
                f"""SELECT COUNT(*) as total,
                           ROUND(AVG(maxdepth_m), 2) as mean_depth,
                           ROUND(MAX(maxdepth_m), 2) as max_depth,
                           ROUND(AVG(tdive_s), 1) as mean_duration,
                           ROUND(MAX(tdive_s), 1) as max_duration,
                           ROUND(AVG(temp_c), 2) as mean_temp
                    FROM swio_dives {where_sql}""",
                params,
            ).fetchone()
            total = summary_row["total"]

            # Depth histogram (0..26m in 2m bins)
            bin_rows = cur.execute(
                f"""SELECT CAST(maxdepth_m / 2.0 AS INT) * 2 as bin_start, COUNT(*) as cnt
                    FROM swio_dives {where_sql}
                    {"AND" if where_sql else "WHERE"} maxdepth_m IS NOT NULL
                    GROUP BY bin_start ORDER BY bin_start""",
                params,
            ).fetchall()
            depth_hist = [{"bin_start": r["bin_start"], "count": r["cnt"]} for r in bin_rows if r["bin_start"] <= 28]

            cols = """id, time_iso, hour_utc, turtle_name, location, dive_id, fcnt, gateway_id,
                      batt_v, rssi, snr, temp_c, tdive_s, tsurf_pre_s, tsurf_post_s,
                      profile_tstep_s, maxdepth_m, avgdepth_m, dive_variability,
                      dive_rate_of_change, dive_activity_phases, time_of_day, date_month,
                      maxdepth_cat, tdive_cat"""

            if stride > 1 and offset == 0:
                rows = cur.execute(
                    f"SELECT {cols} FROM swio_dives {where_sql} ORDER BY {order_sql}",
                    params,
                ).fetchall()
                items = rows_to_dicts(rows[::stride][:limit])
            else:
                rows = cur.execute(
                    f"SELECT {cols} FROM swio_dives {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
                    params + [limit, offset],
                ).fetchall()
                items = rows_to_dicts(rows)

            self.send_json({
                "total": total,
                "limit": limit,
                "offset": offset,
                "items": items,
                "summary": {
                    "count": total,
                    "mean_depth_m": summary_row["mean_depth"],
                    "max_depth_m": summary_row["max_depth"],
                    "mean_duration_s": summary_row["mean_duration"],
                    "max_duration_s": summary_row["max_duration"],
                    "mean_temp_c": summary_row["mean_temp"],
                    "depth_hist": depth_hist,
                },
            })
            return

        m_dive = re.match(r"^/api/swio/dive/(\d+)$", path)
        if m_dive:
            dive_pk = int(m_dive.group(1))
            row = cur.execute("SELECT * FROM swio_dives WHERE id = ?", (dive_pk,)).fetchone()
            if not row:
                self.send_json({"error": "Dive not found"}, status=404)
                return
            d = dict(row)
            d["profile_m"] = json.loads(d.pop("profile_m_json") or "[]")
            d["dive_deep_histo"] = json.loads(d.pop("histo_json") or "[]")

            prev_row = cur.execute(
                """SELECT id FROM swio_dives
                   WHERE turtle_name = ? AND (time_iso < ? OR (time_iso = ? AND id < ?))
                   ORDER BY time_iso DESC, id DESC LIMIT 1""",
                (d["turtle_name"], d["time_iso"], d["time_iso"], dive_pk),
            ).fetchone()
            next_row = cur.execute(
                """SELECT id FROM swio_dives
                   WHERE turtle_name = ? AND (time_iso > ? OR (time_iso = ? AND id > ?))
                   ORDER BY time_iso ASC, id ASC LIMIT 1""",
                (d["turtle_name"], d["time_iso"], d["time_iso"], dive_pk),
            ).fetchone()
            d["prev_id"] = prev_row["id"] if prev_row else None
            d["next_id"] = next_row["id"] if next_row else None
            self.send_json(d)
            return

        if path == "/api/swio/circadian":
            where_sql, params = build_swio_dives_where(qs)
            hourly_rows = cur.execute(
                f"""SELECT hour_utc,
                           COUNT(*) as count,
                           ROUND(AVG(maxdepth_m), 2) as mean_depth,
                           ROUND(AVG(tdive_s), 1) as mean_duration,
                           ROUND(AVG(temp_c), 2) as mean_temp
                    FROM swio_dives {where_sql}
                    {"AND" if where_sql else "WHERE"} hour_utc IS NOT NULL
                    GROUP BY hour_utc ORDER BY hour_utc""",
                params,
            ).fetchall()
            hourly_map = {r["hour_utc"]: dict(r) for r in hourly_rows}
            hourly = [
                hourly_map.get(h, {"hour_utc": h, "count": 0, "mean_depth": 0, "mean_duration": 0, "mean_temp": None})
                for h in range(24)
            ]

            tod_order = ["dawn", "morning", "afternoon", "dusk", "night"]
            tod_rows = cur.execute(
                f"""SELECT time_of_day,
                           COUNT(*) as count,
                           ROUND(AVG(maxdepth_m), 2) as mean_depth,
                           ROUND(AVG(tdive_s), 1) as mean_duration,
                           ROUND(AVG(temp_c), 2) as mean_temp
                    FROM swio_dives {where_sql}
                    {"AND" if where_sql else "WHERE"} time_of_day != ''
                    GROUP BY time_of_day""",
                params,
            ).fetchall()
            tod_map = {r["time_of_day"]: dict(r) for r in tod_rows}
            by_tod = [tod_map[k] for k in tod_order if k in tod_map]

            self.send_json({"hourly": hourly, "time_of_day": by_tod})
            return

        if path == "/api/swio/telemetry-health":
            location = get_param(qs, "location").lower()
            turtle = get_param(qs, "turtle")
            where_sql, params = build_swio_dives_where(qs)

            # Battery voltage time series
            if turtle and turtle.lower() != "all":
                raw_batt = cur.execute(
                    f"""SELECT time_iso, turtle_name, batt_v, rssi, snr
                        FROM swio_dives {where_sql}
                        {"AND" if where_sql else "WHERE"} batt_v IS NOT NULL
                        ORDER BY time_iso ASC""",
                    params,
                ).fetchall()
                batt_series = [{"turtle_name": turtle, "points": rows_to_dicts(downsample_rows(raw_batt, 400))}]
            else:
                # Pick up to 8 representative turtles with most dives in filter
                top_t = cur.execute(
                    f"""SELECT turtle_name, COUNT(*) as cnt
                        FROM swio_dives {where_sql}
                        {"AND" if where_sql else "WHERE"} batt_v IS NOT NULL
                        GROUP BY turtle_name ORDER BY cnt DESC LIMIT 8""",
                    params,
                ).fetchall()
                batt_series = []
                for tr in top_t:
                    tname = tr["turtle_name"]
                    trows = cur.execute(
                        """SELECT time_iso, batt_v FROM swio_dives
                           WHERE turtle_name = ? AND batt_v IS NOT NULL
                           ORDER BY time_iso ASC""",
                        (tname,),
                    ).fetchall()
                    pts = [{"time_iso": r["time_iso"], "batt_v": r["batt_v"]} for r in downsample_rows(trows, 100)]
                    batt_series.append({"turtle_name": tname, "points": pts})

            # RSSI vs SNR scatter (<= 800 points)
            rf_rows = cur.execute(
                f"""SELECT turtle_name, location, rssi, snr, gateway_id
                    FROM swio_dives {where_sql}
                    {"AND" if where_sql else "WHERE"} rssi IS NOT NULL AND snr IS NOT NULL
                    ORDER BY id ASC""",
                params,
            ).fetchall()
            rf_samples = rows_to_dicts(downsample_rows(rf_rows, 800))

            # Gateway counts
            gw_counts = rows_to_dicts(
                cur.execute(
                    f"""SELECT location, CAST(gateway_id AS INT) as gateway_id, COUNT(*) as count,
                               ROUND(AVG(rssi), 1) as mean_rssi, ROUND(AVG(snr), 1) as mean_snr
                        FROM swio_dives {where_sql}
                        {"AND" if where_sql else "WHERE"} gateway_id IS NOT NULL
                        GROUP BY location, CAST(gateway_id AS INT)
                        ORDER BY count DESC LIMIT 20""",
                    params,
                ).fetchall()
            )

            # Per-turtle loss table
            t_clauses = []
            t_params = []
            if location and location != "all":
                t_clauses.append("location = ?")
                t_params.append(location)
            if turtle and turtle.lower() != "all":
                t_clauses.append("name = ?")
                t_params.append(turtle)
            t_where = ("WHERE " + " AND ".join(t_clauses)) if t_clauses else ""
            turtle_loss = rows_to_dicts(
                cur.execute(
                    f"""SELECT name, location, species, msg_count, total_dives_reported,
                               msg_loss_count, msg_loss_pct, tx_period_days, last_batt_v,
                               avg_msg_period_hrs, failure_freq, dive_rows
                        FROM swio_turtles {t_where}
                        ORDER BY msg_loss_pct DESC""",
                    t_params,
                ).fetchall()
            )
            sites = rows_to_dicts(cur.execute("SELECT * FROM swio_sites ORDER BY location").fetchall())
            gateways = rows_to_dicts(cur.execute("SELECT * FROM swio_gateways ORDER BY network, name").fetchall())

            self.send_json({
                "battery_series": batt_series,
                "rf_samples": rf_samples,
                "gateway_counts": gw_counts,
                "turtle_loss": turtle_loss,
                "sites": sites,
                "gateways": gateways,
            })
            return

        if path == "/api/med/tracks":
            tag_id = get_param(qs, "tag_id")
            season = get_param(qs, "season").lower()
            habitat = get_param(qs, "habitat").lower()
            include_abs = get_param(qs, "include_absence") == "1"
            max_points = parse_int_param(qs, "max_points", 2500, 100, 10000)

            where_sql, params = build_med_where(qs, default_status="presence")
            # Force status='presence' for tracks
            clauses = ["status = 'presence'"]
            p_params = []
            if tag_id and tag_id.lower() != "all":
                clauses.append("tag_id = ?")
                p_params.append(tag_id)
            if season and season != "all":
                clauses.append("season = ?")
                p_params.append(season)
            if habitat and habitat != "all":
                clauses.append("habitat = ?")
                p_params.append(habitat)
            p_where = "WHERE " + " AND ".join(clauses)

            p_rows = cur.execute(
                f"""SELECT id, tag_id, date_iso, lat, lon, depth_m, habitat, season,
                           temp_0m, temp_30m, sal_0m, curr_0m, surf_chl, mld, density_0m
                    FROM med_observations {p_where}
                    ORDER BY tag_id ASC, date_iso ASC""",
                p_params,
            ).fetchall()
            total_presence = len(p_rows)

            # Downsample per tag preserving order so tracks stay smooth
            by_tag = {}
            for r in p_rows:
                by_tag.setdefault(r["tag_id"], []).append(r)

            presence_out = []
            if total_presence > max_points and len(by_tag) > 0:
                per_tag_budget = max(50, max_points // len(by_tag))
                for t, trows in sorted(by_tag.items()):
                    for r in downsample_rows(trows, per_tag_budget):
                        presence_out.append(dict(r))
            else:
                presence_out = rows_to_dicts(p_rows)

            # Per-tag summary (across ALL presence fixes)
            tags_meta = rows_to_dicts(
                cur.execute(
                    """SELECT tag_id,
                              COUNT(*) as count,
                              ROUND(100.0 * SUM(CASE WHEN habitat = 'coastal' THEN 1 ELSE 0 END) / COUNT(*), 1) as coastal_pct,
                              MIN(date_iso) as date_start,
                              MAX(date_iso) as date_end,
                              ROUND(AVG(temp_0m), 2) as mean_temp_0m,
                              ROUND(AVG(depth_m), 1) as mean_depth_m
                       FROM med_observations
                       WHERE status = 'presence'
                       GROUP BY tag_id
                       ORDER BY count DESC"""
                ).fetchall()
            )

            absence_out = []
            if include_abs:
                a_clauses = ["status = 'absence'"]
                a_params = []
                if season and season != "all":
                    a_clauses.append("season = ?")
                    a_params.append(season)
                a_where = "WHERE " + " AND ".join(a_clauses)
                a_rows = cur.execute(
                    f"""SELECT id, date_iso, lat, lon, depth_m, season, temp_0m, sal_0m, curr_0m, surf_chl, mld
                        FROM med_observations {a_where}
                        ORDER BY id ASC""",
                    a_params,
                ).fetchall()
                absence_out = rows_to_dicts(downsample_rows(a_rows, min(1200, max_points)))

            self.send_json({
                "total_presence": total_presence,
                "returned_presence": len(presence_out),
                "presence": presence_out,
                "absence": absence_out,
                "tags": tags_meta,
            })
            return

        m_med = re.match(r"^/api/med/observation/(\d+)$", path)
        if m_med:
            obs_id = int(m_med.group(1))
            row = cur.execute("SELECT * FROM med_observations WHERE id = ?", (obs_id,)).fetchone()
            if not row:
                self.send_json({"error": "Observation not found"}, status=404)
                return
            d = dict(row)
            d["depths"] = DEPTHS
            d["profile"] = json.loads(d.pop("profile_json") or "{}")
            self.send_json(d)
            return

        if path == "/api/med/ocean-profile":
            tag_id = get_param(qs, "tag_id")
            season = get_param(qs, "season").lower()

            clauses = []
            params = []
            if season and season != "all":
                clauses.append("season = ?")
                params.append(season)
            base_where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

            rows = cur.execute(
                f"SELECT status, tag_id, habitat, profile_json FROM med_observations {base_where}",
                params,
            ).fetchall()

            groups = {"presence": [], "absence": [], "coastal": [], "pelagic": []}
            for r in rows:
                prof = json.loads(r["profile_json"])
                if r["status"] == "presence":
                    if tag_id and tag_id.lower() != "all" and r["tag_id"] != tag_id:
                        continue
                    groups["presence"].append(prof)
                    if r["habitat"] == "coastal":
                        groups["coastal"].append(prof)
                    elif r["habitat"] == "pelagic":
                        groups["pelagic"].append(prof)
                else:
                    groups["absence"].append(prof)

            result = {"depths": DEPTHS, "counts": {k: len(v) for k, v in groups.items()}, "groups": {}}
            for gname, plist in groups.items():
                gdata = {}
                for pk in PROFILE_KEYS:
                    means = []
                    p25s = []
                    p75s = []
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
                result["groups"][gname] = gdata

            self.send_json(result)
            return

        if path == "/api/med/habitat-stats":
            row = cur.execute("SELECT value_json FROM meta_cache WHERE key = 'med_habitat_stats'").fetchone()
            if not row:
                self.send_json({"error": "Stats not cached"}, status=404)
                return
            self.send_json(json.loads(row[0]))
            return

        if path == "/api/med/observations":
            where_sql, params = build_med_where(qs, default_status=None)
            limit = parse_int_param(qs, "limit", 100, 1, 500)
            offset = parse_int_param(qs, "offset", 0, 0, 1000000)
            total = cur.execute(f"SELECT COUNT(*) FROM med_observations {where_sql}", params).fetchone()[0]
            rows = cur.execute(
                f"""SELECT id, status, tag_id, date_iso, lat, lon, depth_m, habitat, season,
                           temp_0m, temp_30m, temp_100m, sal_0m, curr_0m, mld, surf_chl, prim_prod_0m, density_0m
                    FROM med_observations {where_sql}
                    ORDER BY date_iso DESC, id ASC LIMIT ? OFFSET ?""",
                params + [limit, offset],
            ).fetchall()
            self.send_json({"total": total, "limit": limit, "offset": offset, "items": rows_to_dicts(rows)})
            return

        if path == "/api/export":
            dataset = get_param(qs, "dataset") or "swio_dives"
            fmt = (get_param(qs, "format") or "csv").lower()
            cap = 10000

            if dataset == "swio_turtles":
                rows = cur.execute("SELECT * FROM swio_turtles ORDER BY location, name").fetchall()
                filename = "swio_turtles"
            elif dataset == "med_observations":
                where_sql, params = build_med_where(qs, default_status=None)
                rows = cur.execute(
                    f"""SELECT id, status, tag_id, date_iso, lat, lon, depth_m, habitat, season,
                               temp_0m, temp_30m, temp_100m, sal_0m, curr_0m, curr_u_0m, curr_v_0m,
                               mld, surf_chl, prim_prod_0m, nitrate_0m, phosphate_0m, density_0m, bvf
                        FROM med_observations {where_sql}
                        ORDER BY date_iso ASC LIMIT {cap}""",
                    params,
                ).fetchall()
                filename = "med_observations"
            else:
                where_sql, params = build_swio_dives_where(qs)
                rows = cur.execute(
                    f"""SELECT id, time_iso, hour_utc, turtle_name, dev_eui, location, dive_id, fcnt,
                               gateway_id, batt_v, rssi, snr, temp_c, tdive_s, tsurf_pre_s,
                               tsurf_post_s, profile_tstep_s, maxdepth_m, avgdepth_m,
                               dive_variability, dive_rate_of_change, dive_activity_phases,
                               time_of_day, date_month, maxdepth_cat, tdive_cat
                        FROM swio_dives {where_sql}
                        ORDER BY time_iso ASC LIMIT {cap}""",
                    params,
                ).fetchall()
                filename = "swio_dives"

            dicts = rows_to_dicts(rows)
            if fmt == "json":
                body = json.dumps(dicts, ensure_ascii=False, indent=2).encode("utf-8")
                self.send_bytes(
                    body,
                    "application/json; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.json"'},
                )
            else:
                buf = io.StringIO()
                if dicts:
                    writer = csv.DictWriter(buf, fieldnames=list(dicts[0].keys()))
                    writer.writeheader()
                    writer.writerows(dicts)
                body = buf.getvalue().encode("utf-8")
                self.send_bytes(
                    body,
                    "text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
                )
            return

        # --- Area 2: Project CETI ---
        if path == "/api/ceti/overview":
            self.send_json(ceti_loader.get_overview())
            return

        if path == "/api/ceti/codas":
            whale = get_param(qs, "whale")
            codatype = get_param(qs, "codatype")
            handv = get_param(qs, "handv")
            autov = get_param(qs, "autov")
            sort = get_param(qs, "sort") or "codanum_asc"
            limit = parse_int_param(qs, "limit", 100, 1, 500)
            offset = parse_int_param(qs, "offset", 0, 0, 1000000)
            self.send_json(
                ceti_loader.query_codas(
                    whale=whale,
                    codatype=codatype,
                    handv=handv,
                    autov=autov,
                    sort=sort,
                    limit=limit,
                    offset=offset,
                )
            )
            return

        if path == "/api/ceti/coarticulation":
            whale = get_param(qs, "whale")
            coart = get_param(qs, "coart")
            limit = parse_int_param(qs, "limit", 300, 1, 1200)
            self.send_json(
                ceti_loader.query_coarticulation(whale=whale, coart=coart, limit=limit)
            )
            return

        # --- Area 3: Bioacoustics PAM ---
        if path == "/api/bioacoustics/overview":
            self.send_json(bio_loader.get_overview())
            return

        if path == "/api/bioacoustics/wav-analysis":
            wav_id = get_param(qs, "id")
            if not wav_id:
                self.send_json({"error": "Missing required parameter: id"}, status=400)
                return
            offset_s = parse_float_param(qs, "offset_s", 0.0)
            window_s = parse_float_param(qs, "window_s", 12.0)
            nfft_raw = parse_int_param(qs, "nfft", 256, 256, 1024)
            nfft = nfft_raw if nfft_raw in (256, 512, 1024) else 256
            res = bio_loader.get_wav_analysis(wav_id, offset_s=offset_s, window_s=window_s, nfft=nfft)
            if res is None:
                self.send_json({"error": f"WAV recording not found: {wav_id}"}, status=404)
                return
            self.send_json(res)
            return

        if path == "/api/bioacoustics/audio":
            wav_id = get_param(qs, "id")
            if not wav_id:
                self.send_json({"error": "Missing required parameter: id"}, status=400)
                return
            rec = bio_loader.get_wav_record(wav_id)
            if rec is None or not os.path.isfile(rec["abs_path"]):
                self.send_json({"error": f"WAV recording not found: {wav_id}"}, status=404)
                return
            self.stream_file_range(rec["abs_path"], "audio/wav")
            return

        if path == "/api/bioacoustics/detections":
            dataset = get_param(qs, "dataset") or "yolo_20150328"
            min_score = parse_float_param(qs, "min_score", 0.0)
            limit = parse_int_param(qs, "limit", 200, 1, 1000)
            res = bio_loader.query_detections(dataset, min_score=min_score, limit=limit)
            if res is None:
                self.send_json({"error": f"Detection dataset not found: {dataset}"}, status=404)
                return
            self.send_json(res)
            return

        if path == "/api/bioacoustics/pgdf":
            pgdf_id = get_param(qs, "id")
            res = bio_loader.get_pgdf(pgdf_id if pgdf_id else None)
            if res is None:
                self.send_json({"error": f"PGDF file not found: {pgdf_id}"}, status=404)
                return
            self.send_json(res)
            return

        # --- Area 4: Marine Robotics ---
        if path == "/api/robotics/overview":
            self.send_json(robo_loader.get_overview())
            return

        if path == "/api/robotics/mesh":
            mesh_id = get_param(qs, "id")
            if not mesh_id:
                self.send_json({"error": "Missing required parameter: id"}, status=400)
                return
            max_faces = parse_int_param(qs, "max_faces", 1800, 100, 4000)
            res = robo_loader.get_mesh(mesh_id, max_faces=max_faces)
            if res is None:
                self.send_json({"error": f"Mesh not found: {mesh_id}"}, status=404)
                return
            self.send_json(res)
            return

        self.send_json({"error": f"Unknown API endpoint: {path}"}, status=404)


class OceanHTTPServer(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def main():
    parser = argparse.ArgumentParser(description="Project Ocean - Sea Turtle Observatory Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if not os.path.isfile(DB_PATH):
        raise SystemExit(f"Database not found at {DB_PATH}. Run: python3 app/build_db.py")

    server = OceanHTTPServer((args.host, args.port), OceanHandler)
    print(f"Project Ocean server running at http://{args.host}:{args.port} (DB: {DB_PATH})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
