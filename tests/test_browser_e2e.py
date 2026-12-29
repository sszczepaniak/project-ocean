#!/usr/bin/env python3
"""
Headless Chrome CDP WebSocket end-to-end verification for Project Ocean.
Pure Python 3.9 stdlib (socket, hashlib, base64, struct, json, subprocess).
Bypasses shell HTTP_PROXY for both Chrome and CDP HTTP/WebSocket control.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.server import OceanHandler

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class _CDPWebSocketClient:
    """Minimal RFC 6455 WebSocket client for Chrome DevTools Protocol."""

    def __init__(self, ws_url, timeout=15.0):
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path += f"?{parsed.query}"

        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(0.2)
        self._buf = bytearray()
        self._msg_id = 0
        self._responses = {}
        self.events = []

        key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
        self.sock.sendall(handshake)

        deadline = time.monotonic() + timeout
        while b"\r\n\r\n" not in self._buf:
            if time.monotonic() > deadline:
                raise TimeoutError("Timed out waiting for CDP WebSocket handshake")
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("Closed during CDP WebSocket handshake")
            self._buf.extend(chunk)

        sep = self._buf.index(b"\r\n\r\n")
        header_bytes = bytes(self._buf[:sep])
        del self._buf[: sep + 4]
        header_text = header_bytes.decode("latin1")
        if "101" not in header_text.splitlines()[0]:
            raise ConnectionError(f"Unexpected WebSocket handshake response: {header_text}")
        expected_accept = base64.b64encode(
            hashlib.sha1((key + WS_GUID).encode("ascii")).digest()
        ).decode("ascii")
        if expected_accept not in header_text:
            raise ConnectionError("Invalid Sec-WebSocket-Accept from Chrome CDP")

    def close(self):
        try:
            self._send_frame(0x8, b"")
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def _send_frame(self, opcode, payload):
        mask_key = os.urandom(4)
        length = len(payload)
        header = bytearray([0x80 | opcode])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _read_exact(self, n, deadline):
        while len(self._buf) < n:
            if time.monotonic() > deadline:
                raise TimeoutError("Timed out reading WebSocket frame")
            try:
                chunk = self.sock.recv(65536)
            except socket.timeout:
                continue
            if not chunk:
                raise ConnectionError("CDP WebSocket closed unexpectedly")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _read_message(self, timeout=0.25):
        deadline = time.monotonic() + timeout
        fragments = []
        while True:
            while len(self._buf) < 2:
                if time.monotonic() > deadline:
                    return None
                try:
                    chunk = self.sock.recv(65536)
                except socket.timeout:
                    if not fragments:
                        return None
                    continue
                if not chunk:
                    return None
                self._buf.extend(chunk)

            b1, b2 = self._buf[0], self._buf[1]
            del self._buf[:2]
            fin = (b1 & 0x80) != 0
            opcode = b1 & 0x0F
            masked = (b2 & 0x80) != 0
            length = b2 & 0x7F
            op_deadline = max(deadline, time.monotonic() + 5.0)
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2, op_deadline))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8, op_deadline))[0]
            mask_key = self._read_exact(4, op_deadline) if masked else None
            payload = self._read_exact(length, op_deadline)
            if mask_key:
                payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))

            if opcode == 0x8:  # Close
                return None
            if opcode == 0x9:  # Ping
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # Pong
                continue
            if opcode in (0x1, 0x0):
                fragments.append(payload)
                if fin:
                    return b"".join(fragments).decode("utf-8")

    def pump(self, duration=0.2):
        end = time.monotonic() + duration
        while time.monotonic() < end:
            raw = self._read_message(timeout=0.05)
            if raw is None:
                continue
            msg = json.loads(raw)
            if "id" in msg:
                self._responses[msg["id"]] = msg
            elif "method" in msg:
                self.events.append(msg)

    def call(self, method, params=None, timeout=15.0):
        self._msg_id += 1
        cid = self._msg_id
        req = {"id": cid, "method": method, "params": params or {}}
        self._send_frame(0x1, json.dumps(req).encode("utf-8"))
        deadline = time.monotonic() + timeout
        while cid not in self._responses:
            if time.monotonic() > deadline:
                raise TimeoutError(f"CDP call timed out: {method}")
            raw = self._read_message(timeout=0.2)
            if raw is None:
                continue
            msg = json.loads(raw)
            if "id" in msg:
                self._responses[msg["id"]] = msg
            elif "method" in msg:
                self.events.append(msg)
        resp = self._responses.pop(cid)
        if "error" in resp:
            raise RuntimeError(f"CDP error in {method}: {resp['error']}")
        return resp.get("result", {})

    def eval_js(self, expr, await_promise=True, timeout=15.0):
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expr,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
            timeout=timeout,
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS eval exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def wait_for(self, predicate_js, timeout=15.0, desc="condition"):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            ok = self.eval_js(f"Boolean({predicate_js})", await_promise=False)
            if ok:
                return
            self.pump(0.15)
        raise AssertionError(f"Timed out waiting for {desc}: {predicate_js}")


class TestProjectOceanBrowserE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(CHROME_BIN):
            raise unittest.SkipTest(f"Chrome binary not found at {CHROME_BIN}")

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), OceanHandler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.server_thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.server_thread.start()

        cls.user_data_dir = tempfile.mkdtemp(prefix="ocean_chrome_e2e_")
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "no_proxy")
        }
        cls.chrome_proc = subprocess.Popen(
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
                f"--user-data-dir={cls.user_data_dir}",
                "about:blank",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=clean_env,
            text=True,
        )

        cdp_port = None
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            line = cls.chrome_proc.stderr.readline()
            if not line:
                if cls.chrome_proc.poll() is not None:
                    break
                time.sleep(0.05)
                continue
            m = re.search(r"DevTools listening on ws://127\.0\.0\.1:(\d+)/", line)
            if m:
                cdp_port = int(m.group(1))
                break

        if not cdp_port:
            cls._cleanup_process()
            raise RuntimeError("Failed to launch headless Chrome with CDP port")

        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        ws_url = None
        for _ in range(20):
            targets = json.loads(
                opener.open(f"http://127.0.0.1:{cdp_port}/json/list", timeout=5)
                .read()
                .decode("utf-8")
            )
            page_targets = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
            if page_targets:
                ws_url = page_targets[0]["webSocketDebuggerUrl"]
                break
            time.sleep(0.1)

        if not ws_url:
            cls._cleanup_process()
            raise RuntimeError("No CDP page target found")

        cls.cdp = _CDPWebSocketClient(ws_url, timeout=15.0)

    @classmethod
    def _cleanup_process(cls):
        if getattr(cls, "cdp", None) is not None:
            cls.cdp.close()
            cls.cdp = None
        if getattr(cls, "chrome_proc", None) is not None:
            cls.chrome_proc.terminate()
            try:
                cls.chrome_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.chrome_proc.kill()
                cls.chrome_proc.wait(timeout=5)
            for stream in (cls.chrome_proc.stdout, cls.chrome_proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            cls.chrome_proc = None
        if getattr(cls, "user_data_dir", None):
            shutil.rmtree(cls.user_data_dir, ignore_errors=True)
            cls.user_data_dir = None

    @classmethod
    def tearDownClass(cls):
        cls._cleanup_process()
        if getattr(cls, "server", None) is not None:
            cls.server.shutdown()
            cls.server.server_close()

    def _click_and_wait(self, selector, predicate_js, desc):
        clicked = self.cdp.eval_js(
            f"""(() => {{
                const el = document.querySelector({json.dumps(selector)});
                if (!el) return false;
                el.click();
                return true;
            }})()""",
            await_promise=False,
        )
        self.assertTrue(clicked, f"Element not found for click: {selector}")
        self.cdp.wait_for(predicate_js, timeout=15.0, desc=desc)

    def test_all_four_areas_render_with_zero_console_and_network_errors(self):
        self.cdp.call("Page.enable")
        self.cdp.call("Runtime.enable")
        self.cdp.call("Network.enable")
        self.cdp.call("Log.enable")

        self.cdp.call("Page.navigate", {"url": f"{self.base_url}/"})

        # 1. Module 1 — Tab 1: Overview
        self.cdp.wait_for(
            """document.querySelector('#kpi-dives') &&
               document.querySelector('#kpi-dives').textContent.trim() !== '—' &&
               document.querySelector('#kpi-dives').textContent.trim().length > 0 &&
               document.querySelector('#overview-map .leaflet-pane') &&
               document.querySelector('#chart-ov-sites').width > 0""",
            desc="Module 1 Overview tab",
        )

        # 2. Module 1 — Tab 2: Dives
        self._click_and_wait(
            '.tab-btn[data-tab="dives"]',
            """document.querySelector('#tab-dives.active') &&
               document.querySelector('#df-count').textContent.trim() !== '—' &&
               document.querySelector('#dive-svg-container svg') &&
               document.querySelector('#chart-dive-timeline').width > 0""",
            "Module 1 Dives tab",
        )

        # 3. Module 1 — Tab 3: Habitat
        self._click_and_wait(
            '.tab-btn[data-tab="habitat"]',
            """document.querySelector('#tab-habitat.active') &&
               document.querySelector('#med-map .leaflet-pane') &&
               document.querySelectorAll('#med-stats-table tbody tr').length > 0 &&
               document.querySelector('#ml-prob-value').textContent.trim() !== '—%'""",
            "Module 1 Habitat tab",
        )

        # 4. Module 1 — Tab 4: Telemetry
        self._click_and_wait(
            '.tab-btn[data-tab="telemetry"]',
            """document.querySelector('#tab-telemetry.active') &&
               document.querySelector('#tel-map .leaflet-pane') &&
               document.querySelectorAll('#tel-loss-table tbody tr').length > 0""",
            "Module 1 Telemetry tab",
        )

        # 5. Module 1 — Tab 5: Explorer
        self._click_and_wait(
            '.tab-btn[data-tab="explorer"]',
            """document.querySelector('#tab-explorer.active') &&
               document.querySelectorAll('#exp-table tbody tr').length > 0""",
            "Module 1 Explorer tab",
        )

        # 6. Area 2 — Project CETI + regression assertions + filter interaction
        self._click_and_wait(
            '#area-switcher [data-area="ceti"]',
            """(() => {
                const area = document.querySelector('#area-ceti');
                if (!area || getComputedStyle(area).display === 'none') return false;
                const rows = area.querySelectorAll('table tbody tr').length;
                const sel = document.querySelector('#ceti-whale');
                const subrepos = document.querySelector('#ceti-subrepos');
                const coartChart = window.Chart && Chart.getChart('chart-ceti-coart');
                return rows > 0 && sel && sel.options.length > 1 &&
                       subrepos && subrepos.textContent.trim().length > 0 &&
                       coartChart && coartChart.data && coartChart.data.datasets.length >= 2;
            })()""",
            "Project CETI area",
        )
        ceti_checks = self.cdp.eval_js(
            """(() => {
                const subreposText = (document.querySelector('#ceti-subrepos') || {}).textContent || '';
                const bodyText = document.body ? document.body.innerText : '';
                const chart = window.Chart && Chart.getChart('chart-ceti-coart');
                const datasets = chart && chart.data ? chart.data.datasets : [];
                const classes = {};
                datasets.forEach((ds) => {
                    const m = String(ds.label || '').match(/^(aa|ii|ia|ai)\\b/i);
                    if (m && Array.isArray(ds.data) && ds.data.length > 0) {
                        classes[m[1].toLowerCase()] = ds.data.length;
                    }
                });
                return {
                    hasObjInSubrepos: subreposText.includes('[object Object]'),
                    hasObjInBody: bodyText.includes('[object Object]'),
                    classes,
                };
            })()""",
            await_promise=False,
        )
        self.assertFalse(ceti_checks["hasObjInSubrepos"], "#ceti-subrepos rendered '[object Object]'")
        self.assertFalse(ceti_checks["hasObjInBody"], "Page rendered '[object Object]'")
        for cls_name in ("aa", "ii", "ia", "ai"):
            self.assertGreater(
                ceti_checks["classes"].get(cls_name, 0),
                0,
                f"#chart-ceti-coart missing non-empty '{cls_name}' series on initial load: {ceti_checks['classes']}",
            )
        # Trigger whale filter interaction
        filter_changed = self.cdp.eval_js(
            """(() => {
                const sel = document.querySelector('#ceti-whale');
                if (!sel || sel.options.length < 2) return false;
                sel.value = sel.options[1].value;
                sel.dispatchEvent(new Event('change', { bubbles: true }));
                return sel.value;
            })()""",
            await_promise=False,
        )
        self.assertTrue(filter_changed)
        self.cdp.pump(0.4)
        self.cdp.wait_for(
            "document.querySelectorAll('#area-ceti table tbody tr').length > 0",
            desc="CETI filtered table rows",
        )

        # 7. Area 3 — Bioacoustics PAM
        self._click_and_wait(
            '#area-switcher [data-area="bioacoustics"]',
            """(() => {
                const area = document.querySelector('#area-bioacoustics');
                if (!area || getComputedStyle(area).display === 'none') return false;
                const wf = document.querySelector('#bio-waveform-canvas');
                const sp = document.querySelector('#bio-spec-canvas');
                const detSel = document.querySelector('#bio-det-select');
                const mapPane = document.querySelector('#bio-calcofi-map .leaflet-pane');
                const tables = area.querySelectorAll('table tbody tr').length;
                return wf && wf.width > 0 && sp && sp.width > 0 &&
                       detSel && detSel.options.length >= 7 && mapPane && tables > 0;
            })()""",
            "Bioacoustics PAM area",
        )

        # Verify spectrogram & waveform canvases have non-blank drawn pixels and CalCOFI markers exist
        bio_visuals = self.cdp.eval_js(
            """(() => {
                function hasDrawnPixels(canvasId) {
                    const c = document.getElementById(canvasId);
                    if (!c || !c.width || !c.height) return false;
                    const ctx = c.getContext('2d');
                    const data = ctx.getImageData(0, 0, c.width, c.height).data;
                    let nonZero = 0;
                    for (let i = 3; i < data.length; i += 16) {
                        if (data[i] > 0 && (data[i - 3] > 0 || data[i - 2] > 0 || data[i - 1] > 0)) {
                            nonZero++;
                            if (nonZero > 20) return true;
                        }
                    }
                    return false;
                }
                const mapEl = document.getElementById('bio-calcofi-map');
                const hasMarkers = mapEl && (
                    mapEl.querySelectorAll('.leaflet-interactive').length > 0 ||
                    mapEl.querySelectorAll('canvas').length > 0 ||
                    mapEl.querySelectorAll('svg path').length > 0
                );
                return {
                    wf: hasDrawnPixels('bio-waveform-canvas'),
                    sp: hasDrawnPixels('bio-spec-canvas'),
                    markers: Boolean(hasMarkers)
                };
            })()""",
            await_promise=False,
        )
        self.assertTrue(bio_visuals["wf"], "Waveform canvas appears blank")
        self.assertTrue(bio_visuals["sp"], "Spectrogram canvas appears blank")
        self.assertTrue(bio_visuals["markers"], "CalCOFI Leaflet map has no markers/layers")

        # Switch detection dataset (e.g. to another option like koogu/ketos)
        det_switched = self.cdp.eval_js(
            """(() => {
                const sel = document.querySelector('#bio-det-select');
                if (!sel || sel.options.length < 2) return false;
                const nextIdx = sel.selectedIndex === 0 ? 1 : 0;
                sel.selectedIndex = nextIdx;
                sel.dispatchEvent(new Event('change', { bubbles: true }));
                return sel.value;
            })()""",
            await_promise=False,
        )
        self.assertTrue(det_switched)
        self.cdp.pump(0.5)

        # 8. Area 4 — Marine Robotics
        self._click_and_wait(
            '#area-switcher [data-area="robotics"]',
            """(() => {
                const area = document.querySelector('#area-robotics');
                if (!area || getComputedStyle(area).display === 'none') return false;
                const mc = document.querySelector('#rob-mesh-canvas');
                const sel = document.querySelector('#rob-mesh-select');
                const links = area.querySelectorAll('a[href]').length;
                return mc && mc.width > 0 && sel && sel.options.length > 0 && links > 0;
            })()""",
            "Marine Robotics area",
        )

        rob_drawn = self.cdp.eval_js(
            """(() => {
                const c = document.getElementById('rob-mesh-canvas');
                if (!c || !c.width || !c.height) return false;
                const ctx = c.getContext('2d');
                const data = ctx.getImageData(0, 0, c.width, c.height).data;
                const firstR = data[0], firstG = data[1], firstB = data[2];
                for (let i = 0; i < data.length; i += 16) {
                    if (Math.abs(data[i] - firstR) > 8 ||
                        Math.abs(data[i + 1] - firstG) > 8 ||
                        Math.abs(data[i + 2] - firstB) > 8) {
                        return true;
                    }
                }
                return false;
            })()""",
            await_promise=False,
        )
        self.assertTrue(rob_drawn, "Robotics 3D mesh canvas appears uniform/blank")

        # Verify switching #rob-mesh-select updates stats, metadata, and redraws canvas
        rob_before = self.cdp.eval_js(
            """(() => {
                const sel = document.getElementById('rob-mesh-select');
                const c = document.getElementById('rob-mesh-canvas');
                return {
                    val: sel.value,
                    idx: sel.selectedIndex,
                    verts: document.getElementById('rob-st-verts').textContent,
                    faces: document.getElementById('rob-st-faces').textContent,
                    meta: document.getElementById('rob-mesh-meta').textContent,
                    png: c.toDataURL(),
                };
            })()""",
            await_promise=False,
        )
        rob_switched = self.cdp.eval_js(
            f"""(async () => {{
                const prevMeta = {json.dumps(rob_before["meta"])};
                const sel = document.getElementById('rob-mesh-select');
                const targetOpt = Array.from(sel.options).find(
                    (o) => o.value !== sel.value && /jelly|lrauv_body|mola_auv_dome|docking/i.test(o.value)
                ) || Array.from(sel.options).find((o) => o.value !== sel.value);
                sel.value = targetOpt.value;
                sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
                const deadline = Date.now() + 5000;
                while (Date.now() < deadline) {{
                    const meta = document.getElementById('rob-mesh-meta').textContent;
                    if (meta && meta.indexOf('Ładowanie') === -1 && meta !== prevMeta) break;
                    await new Promise((r) => setTimeout(r, 80));
                }}
                const c = document.getElementById('rob-mesh-canvas');
                return {{
                    val: sel.value,
                    idx: sel.selectedIndex,
                    verts: document.getElementById('rob-st-verts').textContent,
                    faces: document.getElementById('rob-st-faces').textContent,
                    meta: document.getElementById('rob-mesh-meta').textContent,
                    png: c.toDataURL(),
                }};
            }})()""",
            await_promise=True,
        )
        self.assertNotEqual(rob_switched["val"], rob_before["val"], "Robotics dropdown did not change value")
        self.assertNotIn("Ładowanie", rob_switched["meta"])
        self.assertNotIn("(OBJ) (OBJ)", rob_switched["meta"])
        self.assertNotIn("(STL) (STL)", rob_switched["meta"])
        self.assertNotEqual(rob_switched["meta"], rob_before["meta"], "Robotics mesh metadata did not update")
        self.assertNotEqual(rob_switched["png"], rob_before["png"], "Robotics canvas did not redraw after dropdown switch")

        # Verify #rob-mesh-next button advances selection cleanly
        idx_before_next = self.cdp.eval_js("document.getElementById('rob-mesh-select').selectedIndex", await_promise=False)
        meta_before_next = self.cdp.eval_js("document.getElementById('rob-mesh-meta').textContent", await_promise=False)
        self.cdp.eval_js("document.getElementById('rob-mesh-next').click()", await_promise=False)
        self.cdp.wait_for(
            f"document.getElementById('rob-mesh-select').selectedIndex !== {idx_before_next} && "
            "document.getElementById('rob-mesh-meta').textContent.indexOf('Ładowanie') === -1",
            desc="robotics next mesh button",
        )
        meta_after_next = self.cdp.eval_js("document.getElementById('rob-mesh-meta').textContent", await_promise=False)
        self.assertNotEqual(meta_after_next, meta_before_next, "Robotics next button did not load a new mesh")

        # Drain trailing async events
        self.cdp.pump(0.6)

        exceptions = []
        console_errors = []
        log_errors = []
        http_failures = []
        network_failures = []

        for ev in self.cdp.events:
            method = ev.get("method")
            params = ev.get("params", {})
            if method == "Runtime.exceptionThrown":
                exceptions.append(params.get("exceptionDetails", {}))
            elif method == "Runtime.consoleAPICalled" and params.get("type") == "error":
                console_errors.append(params.get("args", []))
            elif method == "Log.entryAdded":
                entry = params.get("entry", {})
                if entry.get("level") == "error":
                    log_errors.append(entry)
            elif method == "Network.responseReceived":
                resp = params.get("response", {})
                if resp.get("status", 0) >= 400:
                    http_failures.append((resp.get("status"), resp.get("url")))
            elif method == "Network.loadingFailed":
                if not params.get("canceled"):
                    network_failures.append(params)

        self.assertEqual(exceptions, [], f"Unhandled JS exceptions: {exceptions}")
        self.assertEqual(console_errors, [], f"Console errors: {console_errors}")
        self.assertEqual(log_errors, [], f"Browser log errors: {log_errors}")
        self.assertEqual(http_failures, [], f"HTTP >= 400 responses: {http_failures}")
        self.assertEqual(network_failures, [], f"Network loading failures: {network_failures}")


if __name__ == "__main__":
    unittest.main()
