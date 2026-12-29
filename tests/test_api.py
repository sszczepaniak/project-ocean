#!/usr/bin/env python3
"""
Live HTTP integration tests for all Project Ocean static & REST API endpoints.
Uses ThreadingHTTPServer on an ephemeral port and bypasses shell HTTP_PROXY via
urllib.request.ProxyHandler({}). Pure Python 3.9 stdlib (unittest).
"""

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.server import OceanHandler


class _NoRedirectErrorHandler(urllib.request.HTTPErrorProcessor):
    def http_response(self, request, response):
        return response

    https_response = http_response


class TestProjectOceanAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), OceanHandler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirectErrorHandler(),
        )

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get_raw(self, path, headers=None):
        req = urllib.request.Request(f"{self.base_url}{path}", headers=headers or {})
        with self.opener.open(req, timeout=20) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()

    def get_json(self, path):
        status, headers, body = self.get_raw(path)
        ctype = headers.get("Content-Type", "")
        self.assertIn("application/json", ctype)
        return status, headers, json.loads(body.decode("utf-8"))

    # -------------------- STATIC, FAVICON & SECURITY --------------------

    def test_static_assets_favicon_and_traversal_protection(self):
        status, headers, body = self.get_raw("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        html = body.decode("utf-8")
        self.assertIn("Project Ocean", html)

        fav_status, _, _ = self.get_raw("/favicon.ico")
        self.assertIn(fav_status, (200, 204))

        for asset in (
            "/vendor/chart.umd.min.js",
            "/vendor/leaflet.js",
            "/vendor/leaflet.css",
            "/styles.css",
            "/app.js",
        ):
            st, _, payload = self.get_raw(asset)
            self.assertEqual(st, 200, f"Expected 200 for {asset}")
            self.assertGreater(len(payload), 0)

        for bad_path in ("/../server.py", "/..%2Fserver.py", "/static_evil/test"):
            st, _, _ = self.get_raw(bad_path)
            self.assertIn(st, (403, 404), f"Traversal path {bad_path} returned {st}")

        st_unk, _, err_json = self.get_json("/api/nonexistent_endpoint")
        self.assertEqual(st_unk, 404)
        self.assertIn("error", err_json)

    # -------------------- MODULE 1: SEA TURTLES --------------------

    def test_module1_overview_and_swio_endpoints(self):
        st, _, ov = self.get_json("/api/overview")
        self.assertEqual(st, 200)
        self.assertEqual(ov["overview"]["swio_dives"], 98642)
        self.assertEqual(ov["overview"]["swio_turtles"], 37)
        self.assertEqual(ov["overview"]["med_presence"], 8851)
        self.assertEqual(len(ov["swio_sites"]), 4)
        self.assertEqual(len(ov["swio_gateways"]), 14)

        st, _, turt = self.get_json("/api/swio/turtles")
        self.assertEqual(st, 200)
        self.assertEqual(len(turt["turtles"]), 37)

        st, _, dives = self.get_json("/api/swio/dives?limit=5&sort=depth_desc")
        self.assertEqual(st, 200)
        self.assertEqual(dives["total"], 98642)
        self.assertEqual(len(dives["items"]), 5)
        depths = [d["maxdepth_m"] for d in dives["items"]]
        self.assertEqual(depths, sorted(depths, reverse=True))

        dive_id = dives["items"][0]["id"]
        st, _, dive_detail = self.get_json(f"/api/swio/dive/{dive_id}")
        self.assertEqual(st, 200)
        self.assertIsInstance(dive_detail["profile_m"], list)
        self.assertIsInstance(dive_detail["dive_deep_histo"], list)

        st_404, _, _ = self.get_json("/api/swio/dive/999999999")
        self.assertEqual(st_404, 404)

        st, _, circ = self.get_json("/api/swio/circadian")
        self.assertEqual(st, 200)
        self.assertEqual(len(circ["hourly"]), 24)
        self.assertGreater(len(circ["time_of_day"]), 0)

        st, _, tel = self.get_json("/api/swio/telemetry-health")
        self.assertEqual(st, 200)
        self.assertGreater(len(tel["battery_series"]), 0)
        self.assertGreater(len(tel["rf_samples"]), 0)
        self.assertEqual(len(tel["turtle_loss"]), 37)

    def test_module1_med_and_export_endpoints(self):
        st, _, tracks = self.get_json("/api/med/tracks?include_absence=1&max_points=200")
        self.assertEqual(st, 200)
        self.assertEqual(tracks["total_presence"], 8851)
        self.assertGreater(len(tracks["presence"]), 0)
        self.assertGreater(len(tracks["absence"]), 0)
        self.assertEqual(len(tracks["tags"]), 7)

        obs_id = tracks["presence"][0]["id"]
        st, _, obs = self.get_json(f"/api/med/observation/{obs_id}")
        self.assertEqual(st, 200)
        self.assertEqual(obs["depths"], [0, 5, 10, 15, 20, 30, 60, 100])
        self.assertIn("temp", obs["profile"])

        st_404, _, _ = self.get_json("/api/med/observation/999999999")
        self.assertEqual(st_404, 404)

        st, _, prof = self.get_json("/api/med/ocean-profile")
        self.assertEqual(st, 200)
        self.assertEqual(prof["depths"], [0, 5, 10, 15, 20, 30, 60, 100])
        self.assertIn("presence", prof["groups"])

        st, _, hstats = self.get_json("/api/med/habitat-stats")
        self.assertEqual(st, 200)
        self.assertTrue(len(hstats) > 0)

        st, _, obs_list = self.get_json("/api/med/observations?limit=10")
        self.assertEqual(st, 200)
        self.assertEqual(obs_list["total"], 17702)
        self.assertEqual(len(obs_list["items"]), 10)

        st, hdrs, csv_bytes = self.get_raw("/api/export?dataset=swio_turtles&format=csv")
        self.assertEqual(st, 200)
        self.assertIn("text/csv", hdrs.get("Content-Type", ""))
        lines = [ln for ln in csv_bytes.decode("utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lines), 38)

        st, hdrs, json_bytes = self.get_raw("/api/export?dataset=swio_turtles&format=json")
        self.assertEqual(st, 200)
        exported = json.loads(json_bytes.decode("utf-8"))
        self.assertEqual(len(exported), 37)

    # -------------------- AREA 2: PROJECT CETI --------------------

    def test_ceti_endpoints(self):
        st, _, ov = self.get_json("/api/ceti/overview")
        self.assertEqual(st, 200)
        s = ov["summary"]
        self.assertEqual(s["total_codas"], 1375)
        self.assertEqual(s["coarticulation_pairs"], 1097)
        self.assertEqual(s["unique_whales"], 14)
        self.assertEqual(s["named_whales"], 13)
        self.assertEqual(s["unique_codatypes"], 29)
        self.assertEqual(s["vowel_counts"], {"a": 745, "i": 397, "unknown": 233})

        st, _, codas = self.get_json("/api/ceti/codas?handv=unknown&limit=50")
        self.assertEqual(st, 200)
        self.assertEqual(codas["total"], 233)
        self.assertEqual(len(codas["items"]), 50)
        self.assertTrue(all(x["handv"] == "unknown" for x in codas["items"]))

        st, _, codas_q = self.get_json("/api/ceti/codas?autov=%3F&limit=20")
        self.assertEqual(st, 200)
        self.assertEqual(codas_q["total"], 298)
        self.assertTrue(all(x["autovbycoda"] == "?" for x in codas_q["items"]))

        st, _, coart = self.get_json("/api/ceti/coarticulation?coart=ai&limit=100")
        self.assertEqual(st, 200)
        self.assertEqual(coart["total"], 45)
        self.assertEqual(len(coart["items"]), 45)

    # -------------------- AREA 3: BIOACOUSTICS PAM --------------------

    def test_bioacoustics_overview_wav_and_audio_range(self):
        st, _, ov = self.get_json("/api/bioacoustics/overview")
        self.assertEqual(st, 200)
        self.assertEqual(ov["summary"]["wav_count"], 44)
        self.assertEqual(ov["summary"]["pgdf_count"], 40)
        self.assertEqual(ov["summary"]["detection_csv_count"], 7)
        self.assertEqual(ov["summary"]["calcofi_stations_count"], 113)

        wavs = ov["wav_files"]
        humpback = next(w for w in wavs if w["rel_path"].endswith("Triton/Extras/humpback.wav"))
        blue = next(w for w in wavs if w["name"] == "Blue_whale.wav")
        high_sr = max(wavs, key=lambda w: w["sample_rate_hz"])

        for w in (humpback, blue, high_sr):
            q = urllib.parse.urlencode({"id": w["id"], "offset_s": 0, "window_s": 6})
            st, _, analysis = self.get_json(f"/api/bioacoustics/wav-analysis?{q}")
            self.assertEqual(st, 200)
            self.assertGreater(len(analysis["waveform_bins"]), 0)
            self.assertGreater(len(analysis["spectrogram"]["db_matrix"]), 0)

        st_404, _, _ = self.get_json("/api/bioacoustics/wav-analysis?id=nonexistent_wav_id")
        self.assertEqual(st_404, 404)

        # Full audio 200
        wid = urllib.parse.quote(humpback["id"])
        st, hdrs, full_audio = self.get_raw(f"/api/bioacoustics/audio?id={wid}")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get("Accept-Ranges"), "bytes")
        self.assertTrue(full_audio.startswith(b"RIFF"))
        total_size = len(full_audio)

        # Valid partial Range 206
        st, hdrs, part = self.get_raw(
            f"/api/bioacoustics/audio?id={wid}",
            headers={"Range": "bytes=0-1023"},
        )
        self.assertEqual(st, 206)
        self.assertEqual(len(part), 1024)
        self.assertEqual(hdrs.get("Content-Range"), f"bytes 0-1023/{total_size}")

        # Out-of-bounds & malformed Range 416
        for bad_range in ("bytes=999999999-", "bytes=not-a-range", "bytes=500-100"):
            st, hdrs, _ = self.get_raw(
                f"/api/bioacoustics/audio?id={wid}",
                headers={"Range": bad_range},
            )
            self.assertEqual(st, 416, f"Expected 416 for Range={bad_range}, got {st}")
            self.assertEqual(hdrs.get("Content-Range"), f"bytes */{total_size}")

        st_audio_404, _, _ = self.get_raw("/api/bioacoustics/audio?id=nonexistent_wav_id")
        self.assertEqual(st_audio_404, 404)

    def test_bioacoustics_detections_and_pgdf(self):
        _, _, ov = self.get_json("/api/bioacoustics/overview")
        for ds in ov["detection_datasets"]:
            q = urllib.parse.urlencode({"dataset": ds["id"], "min_score": 0.0, "limit": 25})
            st, _, det = self.get_json(f"/api/bioacoustics/detections?{q}")
            self.assertEqual(st, 200)
            self.assertGreater(det["total_rows"], 0)
            self.assertGreater(len(det["items"]), 0)
            for item in det["items"]:
                self.assertIn("label", item)
                self.assertIn("score", item)
                self.assertIn("time_s", item)

        st_404, _, _ = self.get_json("/api/bioacoustics/detections?dataset=unknown_ds")
        self.assertEqual(st_404, 404)

        st, _, pgdf_list = self.get_json("/api/bioacoustics/pgdf")
        self.assertEqual(st, 200)
        self.assertEqual(pgdf_list["total"], 40)
        self.assertEqual(len(pgdf_list["items"]), 40)

        largest = max(pgdf_list["items"], key=lambda x: x["size_bytes"])
        q = urllib.parse.urlencode({"id": largest["id"]})
        st, _, pgdf_detail = self.get_json(f"/api/bioacoustics/pgdf?{q}")
        self.assertEqual(st, 200)
        self.assertGreater(len(pgdf_detail["samples"]), 0)
        self.assertLessEqual(len(pgdf_detail["samples"]), 200)

        st_pgdf_404, _, _ = self.get_json("/api/bioacoustics/pgdf?id=missing_pgdf")
        self.assertEqual(st_pgdf_404, 404)

    # -------------------- AREA 4: MARINE ROBOTICS --------------------

    def test_robotics_endpoints(self):
        st, _, ov = self.get_json("/api/robotics/overview")
        self.assertEqual(st, 200)
        s = ov["summary"]
        self.assertEqual(s["robots_count"], 3)
        self.assertEqual(s["worlds_count"], 7)
        self.assertEqual(s["objects_count"], 13)
        self.assertEqual(s["selectable_meshes_count"], 136)
        self.assertEqual(s["semantic_classes_count"], 19)
        self.assertGreater(s["materials_count"], 0)
        self.assertGreater(s["awesome_links_count"], 0)

        sample_obj = next(m for m in ov["meshes"] if m["format"] == "obj")
        sample_stl = next(m for m in ov["meshes"] if m["format"] == "stl")

        for m in (sample_obj, sample_stl):
            q = urllib.parse.urlencode({"id": m["id"], "max_faces": 400})
            st, _, mesh = self.get_json(f"/api/robotics/mesh?{q}")
            self.assertEqual(st, 200)
            self.assertGreater(mesh["total_vertices"], 0)
            self.assertGreater(mesh["total_faces"], 0)
            self.assertLessEqual(mesh["returned_faces"], 400)
            self.assertEqual(len(mesh["vertices"]), mesh["returned_vertices"])
            self.assertEqual(len(mesh["faces"]), mesh["returned_faces"])
            self.assertGreater(mesh["bounds"]["radius"], 0.0)

        st_404, _, _ = self.get_json("/api/robotics/mesh?id=unknown_mesh_id")
        self.assertEqual(st_404, 404)

    def test_reliability_upgrades_coastlines_nfft_and_rf(self):
        # 1. Offline vector coastlines GeoJSON
        st, _, geo = self.get_json("/data/coastlines.geojson")
        self.assertEqual(st, 200)
        self.assertEqual(geo.get("type"), "FeatureCollection")
        self.assertGreater(len(geo.get("features", [])), 50)

        # 2. Configurable NFFT on WAV analysis
        st, _, wav = self.get_json(
            "/api/bioacoustics/wav-analysis?id=triton_humpback&offset_s=1&window_s=6&nfft=512"
        )
        self.assertEqual(st, 200)
        self.assertEqual(wav.get("nfft"), 512)
        self.assertGreater(wav.get("freq_res_hz", 0), 0)
        self.assertEqual(len(wav["spectrogram"]["freqs_hz"]), 256)

        # 3. Random Forest GroupKFold models + cluster-robust stats
        st, _, stats = self.get_json("/api/med/habitat-stats")
        self.assertEqual(st, 200)
        self.assertIn("rf_presence_model", stats)
        self.assertIn("rf_habitat_model", stats)
        self.assertIn("cv_comparison", stats)
        self.assertEqual(len(stats["rf_presence_model"]["trees"]), 25)
        self.assertEqual(len(stats["rf_habitat_model"]["trees"]), 25)
        for row in stats.get("coastal_vs_pelagic", []):
            self.assertIn("cluster_p", row)
            self.assertIn("n_turtles", row)


if __name__ == "__main__":
    unittest.main()
