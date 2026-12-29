#!/usr/bin/env python3
"""
Regression tests for Gate 2 empirical bug discoveries in Project Ocean:
1. app/server.py uses default ThreadingHTTPServer (request_queue_size=5),
   causing ConnectionResetError under concurrent request bursts.
2. app/static/modules/ceti.js renders Whale Tag Embedded sensor objects
   in #ceti-subrepos as literal "[object Object]" chips.
"""

import concurrent.futures
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from tests.test_browser_e2e import CHROME_BIN, _CDPWebSocketClient


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = _free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.srv_proc = subprocess.Popen(
            [sys.executable, "app/server.py", "--host", "127.0.0.1", "--port", str(cls.port)],
            cwd=ROOT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline = time.monotonic() + 15.0
        ready = False
        while time.monotonic() < deadline:
            if cls.srv_proc.poll() is not None:
                break
            try:
                with cls.opener.open(f"{cls.base_url}/api/overview", timeout=2) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.1)
        if not ready:
            cls.tearDownClass()
            raise RuntimeError("app/server.py failed to start within timeout")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "srv_proc", None) is not None:
            cls.srv_proc.terminate()
            try:
                cls.srv_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.srv_proc.kill()
                cls.srv_proc.wait(timeout=5)
            for stream in (cls.srv_proc.stdout, cls.srv_proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            cls.srv_proc = None

    def test_concurrent_burst_does_not_drop_connections(self):
        """Server must accept concurrent bursts across all 4 areas without ECONNRESET."""
        urls = [
            "/api/ceti/overview",
            "/api/ceti/codas?whale=ATWOOD&limit=100",
            "/api/bioacoustics/wav-analysis?id=risso_click_clickwave_1&offset_s=0&window_s=12",
            "/api/bioacoustics/pgdf?id=pgdf_39",
            "/api/robotics/mesh?id=ocean_sim_botrynema_brucei&max_faces=1800",
            "/api/swio/dives?limit=100&sort=depth_desc",
            "/api/med/ocean-profile",
        ]

        barrier = threading.Barrier(16)

        def fetch(url):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            barrier.wait(timeout=10)
            with opener.open(f"{self.base_url}{url}", timeout=30) as resp:
                body = resp.read()
                return resp.status, len(body)

        failures = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            futs = [pool.submit(fetch, urls[i % len(urls)]) for i in range(16)]
            for idx, fut in enumerate(futs):
                try:
                    st, size = fut.result()
                    if st != 200 or size == 0:
                        failures.append(f"req#{idx}: status={st}, size={size}")
                except Exception as exc:
                    failures.append(f"req#{idx}: {type(exc).__name__}: {exc}")

        self.assertEqual(failures, [], f"Concurrent burst failures ({len(failures)}/16): {failures[:5]}")

    def test_ceti_subrepos_does_not_render_object_object(self):
        """CETI subrepo sensor chips must format sensor dicts rather than '[object Object]'."""
        if not os.path.isfile(CHROME_BIN):
            self.skipTest(f"Chrome binary not found at {CHROME_BIN}")

        user_data_dir = tempfile.mkdtemp(prefix="ocean_reg_chrome_")
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
        }
        chrome_proc = subprocess.Popen(
            [
                CHROME_BIN,
                "--headless=new",
                "--remote-debugging-port=0",
                "--no-sandbox",
                "--disable-gpu",
                "--disable-background-networking",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-dev-shm-usage",
                "--window-size=1440,900",
                f"--user-data-dir={user_data_dir}",
                "about:blank",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=clean_env,
            text=True,
        )
        cdp = None
        try:
            cdp_port = None
            deadline = time.monotonic() + 15.0
            while time.monotonic() < deadline:
                line = chrome_proc.stderr.readline()
                if not line:
                    if chrome_proc.poll() is not None:
                        break
                    time.sleep(0.05)
                    continue
                m = re.search(r"DevTools listening on ws://127\.0\.0\.1:(\d+)/", line)
                if m:
                    cdp_port = int(m.group(1))
                    break
            self.assertIsNotNone(cdp_port, "Chrome failed to expose CDP port")

            targets = json.loads(
                self.opener.open(f"http://127.0.0.1:{cdp_port}/json/list", timeout=5)
                .read()
                .decode("utf-8")
            )
            ws_url = next(t["webSocketDebuggerUrl"] for t in targets if t.get("type") == "page")
            cdp = _CDPWebSocketClient(ws_url, timeout=15.0)
            cdp.call("Page.enable")
            cdp.call("Runtime.enable")
            cdp.call("Page.navigate", {"url": f"{self.base_url}/"})

            cdp.wait_for(
                "document.querySelector('#kpi-dives') && document.querySelector('#kpi-dives').textContent.trim() !== '—'",
                desc="overview load",
            )
            cdp.eval_js(
                "document.querySelector('#area-switcher [data-area=\"ceti\"]').click()",
                await_promise=False,
            )
            cdp.wait_for(
                "document.querySelectorAll('#ceti-subrepos .subrepo-card').length === 3",
                desc="CETI subrepo cards",
            )
            subrepos_text = cdp.eval_js("document.querySelector('#ceti-subrepos').innerText", await_promise=False)
            self.assertNotIn("[object Object]", subrepos_text)
            self.assertIn("pressure", subrepos_text.lower())
        finally:
            if cdp is not None:
                cdp.close()
            chrome_proc.terminate()
            try:
                chrome_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                chrome_proc.kill()
                chrome_proc.wait(timeout=5)
            for stream in (chrome_proc.stdout, chrome_proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            shutil.rmtree(user_data_dir, ignore_errors=True)

    def test_static_robotics_meshes_unique_and_present(self):
        """Static GitHub Pages robotics snapshot must contain 24 unique, non-empty meshes."""
        ov_path = os.path.join(ROOT_DIR, "docs", "static-data", "robotics_overview.json")
        mesh_dir = os.path.join(ROOT_DIR, "docs", "static-data", "meshes")
        self.assertTrue(os.path.isfile(ov_path), "docs/static-data/robotics_overview.json missing")
        with open(ov_path, "r", encoding="utf-8") as fh:
            overview = json.load(fh)
        meshes = overview.get("meshes", [])
        self.assertEqual(len(meshes), 24, f"Expected 24 static meshes, got {len(meshes)}")

        sigs = {}
        for m in meshes:
            mid = m["id"]
            fname = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(mid)) + ".json"
            fpath = os.path.join(mesh_dir, fname)
            self.assertTrue(os.path.isfile(fpath), f"Missing mesh JSON for {mid}: {fname}")
            with open(fpath, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertGreater(len(data.get("vertices", [])), 0, f"Empty vertices in {mid}")
            self.assertGreater(len(data.get("faces", [])), 0, f"Empty faces in {mid}")
            b = data.get("bounds") or {}
            sig = (
                data.get("total_vertices"),
                data.get("total_faces"),
                tuple(b.get("min") or ()),
                tuple(b.get("max") or ()),
            )
            self.assertNotIn(sig, sigs, f"Duplicate mesh geometry: {mid} matches {sigs.get(sig)}")
            sigs[sig] = mid


if __name__ == "__main__":
    unittest.main()
