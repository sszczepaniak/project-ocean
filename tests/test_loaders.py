#!/usr/bin/env python3
"""
Black-box data-loader & SQLite verification tests for all 4 Project Ocean areas:
1. Sea Turtles (app/data/ocean_turtles.db + app/server.py helpers)
2. Project CETI (app/loaders/ceti.py)
3. Bioacoustics PAM (app/loaders/bioacoustics.py)
4. Marine Robotics (app/loaders/robotics.py)

Pure Python 3.9 stdlib (unittest).
"""

import importlib
import math
import os
import sqlite3
import sys
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

DB_PATH = os.path.join(ROOT_DIR, "app", "data", "ocean_turtles.db")


def _resolve_callable(module, candidates):
    for name in candidates:
        fn = getattr(module, name, None)
        if callable(fn):
            return fn
    raise AssertionError(
        f"None of expected callables {candidates} found in {module.__name__}; "
        f"available: {[a for a in dir(module) if not a.startswith('_')]}"
    )


class TestModule1DatabaseAndHelpers(unittest.TestCase):
    """Verify Module 1 SQLite database integrity and app.server query helpers."""

    def test_sqlite_counts_and_meta_cache(self):
        self.assertTrue(os.path.isfile(DB_PATH), f"Missing DB: {DB_PATH}")
        conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        try:
            cur = conn.cursor()
            expected = {
                "swio_turtles": 37,
                "swio_dives": 98642,
                "swio_gateways": 14,
                "swio_sites": 4,
                "med_observations": 17702,
                "meta_cache": 2,
            }
            for table, count in expected.items():
                actual = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                self.assertEqual(actual, count, f"Unexpected row count in {table}")

            pres = cur.execute(
                "SELECT COUNT(*) FROM med_observations WHERE status = 'presence'"
            ).fetchone()[0]
            absc = cur.execute(
                "SELECT COUNT(*) FROM med_observations WHERE status = 'absence'"
            ).fetchone()[0]
            self.assertEqual(pres, 8851)
            self.assertEqual(absc, 8851)
        finally:
            conn.close()

    def test_server_query_helpers(self):
        from app import server

        self.assertEqual(server.quantile([10, 20, 30, 40], 0.5), 25.0)
        self.assertIsNone(server.quantile([], 0.5))
        self.assertEqual(server.parse_int_param({"limit": ["9999"]}, "limit", 100, 1, 500), 500)
        self.assertEqual(server.parse_int_param({"limit": ["bad"]}, "limit", 100, 1, 500), 100)
        self.assertEqual(server.parse_float_param({"min_score": ["0.75"]}, "min_score"), 0.75)

        where_sql, params = server.build_swio_dives_where(
            {"location": ["mayotte"], "time_of_day": ["night"], "min_depth": ["5.5"]}
        )
        self.assertIn("location = ?", where_sql)
        self.assertIn("time_of_day = ?", where_sql)
        self.assertIn("maxdepth_m >= ?", where_sql)
        self.assertEqual(params, ["mayotte", "night", 5.5])

        sampled = server.downsample_rows(list(range(100)), 10)
        self.assertEqual(len(sampled), 10)


class TestCetiLoader(unittest.TestCase):
    """Verify Area 2: Project CETI loader (repos/01-ceti-whale-ai)."""

    @classmethod
    def setUpClass(cls):
        cls.mod = importlib.import_module("app.loaders.ceti")

    def test_ceti_overview_counts_and_subrepos(self):
        fn = _resolve_callable(self.mod, ("get_overview", "load_overview", "ceti_overview"))
        ov = fn()
        summary = ov["summary"]
        self.assertEqual(summary["total_codas"], 1375)
        self.assertEqual(summary["coarticulation_pairs"], 1097)
        self.assertEqual(summary["unique_whales"], 14)
        self.assertEqual(summary["named_whales"], 13)
        self.assertEqual(summary["unique_codatypes"], 29)
        self.assertEqual(summary["vowel_counts"], {"a": 745, "i": 397, "unknown": 233})
        self.assertEqual(sum(summary["coart_counts"].values()), 1097)

        whale_names = {w["whale"] for w in ov["whales"]}
        self.assertEqual(len(whale_names), 14)
        self.assertIn("unknown", whale_names)
        self.assertNotIn("", whale_names)
        self.assertIn("ATWOOD", whale_names)

        self.assertEqual(len(ov["codatypes"]), 29)

        subrepos = ov["subrepos"]
        self.assertTrue(len(subrepos["wham"]["configs"]) > 0)
        self.assertIn("risso", {c["name"] for c in subrepos["wham"]["configs"]})
        self.assertEqual(subrepos["whale_tag_embedded"]["audio_channels"], 3)
        self.assertEqual(subrepos["whale_tag_embedded"]["audio_sample_rate_hz"], 96000)
        self.assertTrue(len(subrepos["data_ingest"]["commands"]) >= 4)

    def test_ceti_codas_filters_and_normalization(self):
        fn = _resolve_callable(self.mod, ("get_codas", "query_codas", "load_codas"))
        res_unknown = fn(handv="unknown", limit=500, offset=0)
        self.assertEqual(res_unknown["total"], 233)
        self.assertTrue(all(item["handv"] == "unknown" for item in res_unknown["items"]))

        res_q = fn(autov="?", limit=500, offset=0)
        self.assertEqual(res_q["total"], 298)
        self.assertTrue(all(item["autovbycoda"] == "?" for item in res_q["items"]))

        res_sorted = fn(sort="duration_desc", limit=20, offset=0)
        durs = [item["duration_s"] for item in res_sorted["items"]]
        self.assertEqual(durs, sorted(durs, reverse=True))

    def test_ceti_coarticulation(self):
        fn = _resolve_callable(
            self.mod, ("get_coarticulation", "query_coarticulation", "load_coarticulation")
        )
        all_res = fn(limit=1200)
        self.assertEqual(all_res["total"], 1097)
        ai_res = fn(coart="ai", limit=300)
        self.assertEqual(ai_res["total"], 45)
        self.assertTrue(all(item["coart"] == "ai" for item in ai_res["items"]))


class TestBioacousticsLoader(unittest.TestCase):
    """Verify Area 3: Bioacoustics PAM loader (repos/02-bioacoustics-pam)."""

    @classmethod
    def setUpClass(cls):
        cls.mod = importlib.import_module("app.loaders.bioacoustics")
        ov_fn = _resolve_callable(cls.mod, ("get_overview", "load_overview", "bioacoustics_overview"))
        cls.overview = ov_fn()

    def test_overview_catalog_counts_and_calcofi(self):
        summary = self.overview["summary"]
        self.assertEqual(summary["wav_count"], 44)
        self.assertEqual(summary["pgdf_count"], 40)
        self.assertEqual(summary["detection_csv_count"], 7)
        self.assertEqual(summary["calcofi_stations_count"], 113)
        self.assertGreater(summary["total_pgdf_objects"], 0)

        self.assertEqual(len(self.overview["wav_files"]), 44)
        self.assertEqual(len(self.overview["pgdf_files"]), 40)
        self.assertEqual(len(self.overview["detection_datasets"]), 7)
        self.assertEqual(len(self.overview["calcofi_stations"]), 113)

        for st in self.overview["calcofi_stations"]:
            self.assertGreater(st["lat"], 20.0)
            self.assertLess(st["lat"], 45.0)
            self.assertLess(st["lon"], -110.0)
            self.assertGreater(st["lon"], -135.0)

    def test_bounded_wav_analysis_across_sample_rates(self):
        fn = _resolve_callable(self.mod, ("get_wav_analysis", "analyze_wav", "wav_analysis"))
        wavs = self.overview["wav_files"]

        humpback = next(w for w in wavs if w["rel_path"].endswith("Triton/Extras/humpback.wav"))
        blue = next(w for w in wavs if w["name"] == "Blue_whale.wav")
        high_sr = max(wavs, key=lambda w: w["sample_rate_hz"])
        self.assertGreaterEqual(high_sr["sample_rate_hz"], 384000)

        for wav in (humpback, blue, high_sr):
            analysis = fn(wav["id"], offset_s=0.0, window_s=8.0)
            self.assertEqual(analysis["id"], wav["id"])
            self.assertGreater(len(analysis["waveform_bins"]), 0)
            self.assertLessEqual(len(analysis["waveform_bins"]), 240)

            spec = analysis["spectrogram"]
            self.assertGreater(len(spec["times_s"]), 0)
            self.assertLessEqual(len(spec["times_s"]), 80)
            self.assertGreater(len(spec["freqs_hz"]), 0)
            self.assertLessEqual(len(spec["freqs_hz"]), 128)
            self.assertEqual(len(spec["db_matrix"]), len(spec["times_s"]))
            for col in spec["db_matrix"]:
                self.assertEqual(len(col), len(spec["freqs_hz"]))
                for val in col:
                    self.assertTrue(math.isfinite(val))

    def test_pgdf_all_files_and_large_file_seek(self):
        fn = _resolve_callable(self.mod, ("get_pgdf", "inspect_pgdf", "load_pgdf"))
        pgdfs = self.overview["pgdf_files"]
        self.assertEqual(len(pgdfs), 40)
        for p in pgdfs:
            self.assertTrue(p["module_type"], f"Empty module_type for {p['rel_path']}")
            self.assertGreaterEqual(p["n_objects"], 0)

        largest = max(pgdfs, key=lambda p: p["size_bytes"])
        self.assertGreater(largest["size_bytes"], 50_000_000)
        detail = fn(largest["id"])
        self.assertIn("summary", detail)
        self.assertGreater(len(detail["samples"]), 0)
        self.assertLessEqual(len(detail["samples"]), 200)

    def test_all_seven_detection_datasets_normalized(self):
        fn = _resolve_callable(
            self.mod, ("get_detections", "query_detections", "load_detections")
        )
        datasets = self.overview["detection_datasets"]
        self.assertEqual(len(datasets), 7)

        for ds in datasets:
            res = fn(ds["id"], min_score=0.0, limit=50)
            self.assertEqual(res["dataset"], ds["id"])
            self.assertGreater(res["total_rows"], 0, f"Empty dataset {ds['id']}")
            self.assertGreater(len(res["items"]), 0)
            for item in res["items"]:
                self.assertIsInstance(item["label"], str)
                self.assertTrue(len(item["label"]) > 0)
                self.assertTrue(math.isfinite(item["score"]))
                self.assertTrue(math.isfinite(item["time_s"]))

        # Verify headerless Koogu CSV preserves row 0
        koogu = next(d for d in datasets if "koogu" in d["id"].lower())
        koogu_path = os.path.join(ROOT_DIR, "repos", "02-bioacoustics-pam", koogu["rel_path"])
        with open(koogu_path, "r", encoding="utf-8") as fh:
            raw_line_count = sum(1 for line in fh if line.strip())
        koogu_res = fn(koogu["id"], min_score=0.0, limit=10)
        self.assertEqual(koogu_res["total_rows"], raw_line_count)


class TestRoboticsLoader(unittest.TestCase):
    """Verify Area 4: Marine Robotics loader (repos/03-marine-robotics)."""

    @classmethod
    def setUpClass(cls):
        cls.mod = importlib.import_module("app.loaders.robotics")
        ov_fn = _resolve_callable(cls.mod, ("get_overview", "load_overview", "robotics_overview"))
        cls.overview = ov_fn()

    def test_overview_counts_and_catalog(self):
        summary = self.overview["summary"]
        self.assertEqual(summary["robots_count"], 3)
        self.assertEqual(summary["worlds_count"], 7)
        self.assertEqual(summary["objects_count"], 13)
        self.assertEqual(summary["meshes_obj_count"], 104)
        self.assertEqual(summary["meshes_stl_count"], 32)
        self.assertEqual(summary["meshes_dae_count"], 1)
        self.assertEqual(summary["selectable_meshes_count"], 136)
        self.assertEqual(summary["semantic_classes_count"], 19)
        self.assertGreater(summary["materials_count"], 0)
        self.assertGreater(summary["awesome_links_count"], 0)

        self.assertEqual(len(self.overview["robots"]), 3)
        self.assertEqual(len(self.overview["worlds"]), 7)
        self.assertEqual(len(self.overview["objects"]), 13)
        self.assertEqual(len(self.overview["meshes"]), 136)
        self.assertEqual(len(self.overview["semantic_classes"]), 19)
        self.assertTrue(len(self.overview["awesome_catalog"]) > 0)

        formats = {m["format"] for m in self.overview["meshes"]}
        self.assertEqual(formats, {"obj", "stl"})

    def test_obj_and_stl_mesh_parsing_and_decimation(self):
        fn = _resolve_callable(self.mod, ("get_mesh", "load_mesh", "parse_mesh"))
        meshes = self.overview["meshes"]
        sample_obj = next(m for m in meshes if m["format"] == "obj")
        sample_stl = next(m for m in meshes if m["format"] == "stl")

        for mesh_meta in (sample_obj, sample_stl):
            data = fn(mesh_meta["id"], max_faces=400)
            self.assertEqual(data["id"], mesh_meta["id"])
            self.assertGreater(data["total_vertices"], 0)
            self.assertGreater(data["total_faces"], 0)
            self.assertGreater(data["returned_vertices"], 0)
            self.assertGreater(data["returned_faces"], 0)
            self.assertLessEqual(data["returned_faces"], 400)
            self.assertEqual(len(data["vertices"]), data["returned_vertices"])
            self.assertEqual(len(data["faces"]), data["returned_faces"])

            n_verts = data["returned_vertices"]
            for tri in data["faces"]:
                self.assertEqual(len(tri), 3)
                for idx in tri:
                    self.assertGreaterEqual(idx, 0)
                    self.assertLess(idx, n_verts)

            bounds = data["bounds"]
            self.assertEqual(len(bounds["min"]), 3)
            self.assertEqual(len(bounds["max"]), 3)
            self.assertEqual(len(bounds["center"]), 3)
            self.assertGreater(bounds["radius"], 0.0)


if __name__ == "__main__":
    unittest.main()
