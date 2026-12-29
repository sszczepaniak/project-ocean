/* Project Ocean - Area 3: Bioacoustics PAM (WAV/STFT, PGDF Binary, ML Detections, CalCOFI Map) */
(() => {
  "use strict";

  window.ProjectOceanModules = window.ProjectOceanModules || {};

  const LABEL_PALETTE = [
    "#196d64", "#c85a32", "#26547c", "#b88428", "#6d597a", "#3d857d", "#d4764e", "#4a6fa5",
  ];

  const state = {
    overview: null,
    lastWavAnalysis: null,
    selectedPgdfId: null,
    calcofiMap: null,
    calcofiLayer: null,
    charts: {},
    bound: false,
  };

  function PO() {
    return window.ProjectOcean;
  }

  function destroyChart(key) {
    if (state.charts[key]) {
      state.charts[key].destroy();
      delete state.charts[key];
    }
  }

  function formatBytes(b) {
    if (b == null || isNaN(b)) return "—";
    if (b < 1024) return `${b} B`;
    if (b < 1048576) return `${(b / 1024).toFixed(1)} KB`;
    return `${(b / 1048576).toFixed(2)} MB`;
  }

  async function load() {
    const { $, apiGet, setStatus, fmtInt } = PO();
    bindEvents();

    const overview = await apiGet("/api/bioacoustics/overview");
    state.overview = overview;
    const s = overview.summary || {};

    $("bio-kpi-wav").textContent = fmtInt(s.wav_count);
    $("bio-kpi-pgdf").textContent = fmtInt(s.pgdf_count);
    $("bio-kpi-det").textContent = fmtInt(s.detection_csv_count);
    $("bio-kpi-pgdf-obj").textContent = fmtInt(s.total_pgdf_objects);
    $("bio-kpi-calcofi").textContent = fmtInt(s.calcofi_stations_count);

    populateWavSelect(overview.wav_files || []);
    populateDetectionSelect(overview.detection_datasets || []);
    renderPgdfTable(overview.pgdf_files || []);
    renderCalcofiMap(overview.calcofi_stations || []);

    const tasks = [];
    if ((overview.wav_files || []).length > 0) {
      tasks.push(loadSelectedWav());
    }
    if ((overview.detection_datasets || []).length > 0) {
      tasks.push(loadDetections());
    }
    if ((overview.pgdf_files || []).length > 0) {
      tasks.push(loadPgdfDetail(overview.pgdf_files[0].id));
    }
    await Promise.all(tasks);

    setStatus(true, `Bioakustyka PAM: ${fmtInt(s.wav_count)} WAV · ${fmtInt(s.pgdf_count)} PGDF · ${fmtInt(s.calcofi_stations_count)} CalCOFI`);
  }

  function populateWavSelect(wavFiles) {
    const { $, safeHtml, fmtNum } = PO();
    const sel = $("bio-wav-select");
    sel.innerHTML = wavFiles
      .map(
        (w) =>
          `<option value="${safeHtml(w.id)}">${safeHtml(w.name)} (${safeHtml(w.source)} · ${(w.sample_rate_hz / 1000).toFixed(1)} kHz · ${fmtNum(w.duration_s, 2)}s)</option>`
      )
      .join("");
    const preferred = wavFiles.find((w) => w.id === "triton_humpback" || /humpback|blue_whale/i.test(w.name));
    if (preferred) {
      sel.value = preferred.id;
    }
  }

  function populateDetectionSelect(datasets) {
    const { $, safeHtml, fmtInt } = PO();
    const sel = $("bio-det-select");
    sel.innerHTML = datasets
      .map(
        (d) =>
          `<option value="${safeHtml(d.id)}">[${safeHtml(d.framework)}] ${safeHtml(d.title)} (${fmtInt(d.row_count)})</option>`
      )
      .join("");
  }

  async function loadSelectedWav() {
    const { $, apiGet, fmtNum } = PO();
    const wavId = $("bio-wav-select").value;
    if (!wavId) return;

    const player = $("bio-audio-player");
    const audioUrl = PO().resolveAudioUrl ? PO().resolveAudioUrl(wavId) : `/api/bioacoustics/audio?id=${encodeURIComponent(wavId)}`;
    if (audioUrl) {
      player.style.display = "";
      if (player.getAttribute("src") !== audioUrl) {
        player.setAttribute("src", audioUrl);
        player.load();
      }
    } else {
      player.removeAttribute("src");
      player.style.display = "none";
    }

    const offsetS = Math.max(0, Number($("bio-wav-offset").value) || 0);
    const windowS = Math.max(0.5, Math.min(30, Number($("bio-wav-window").value) || 12));
    const nfft = Number($("bio-wav-nfft") ? $("bio-wav-nfft").value : 256) || 256;
    const q = `id=${encodeURIComponent(wavId)}&offset_s=${encodeURIComponent(offsetS)}&window_s=${encodeURIComponent(windowS)}&nfft=${encodeURIComponent(nfft)}`;
    const analysis = await apiGet(`/api/bioacoustics/wav-analysis?${q}`);
    state.lastWavAnalysis = analysis;

    const actualNfft = analysis.nfft || nfft;
    const df = analysis.freq_res_hz != null ? ` (Δf=${fmtNum(analysis.freq_res_hz, 1)} Hz)` : "";
    if ($("bio-spec-title")) {
      $("bio-spec-title").textContent = `Spektrogram STFT (okno Hanna, NFFT=${actualNfft}${df}, dBFS względne — bez kalibracji hydrofonu)`;
    }
    $("bio-wav-meta").textContent =
      `${analysis.name} · SR ${analysis.sample_rate_hz} Hz · ${analysis.channels} ch · ${fmtNum(analysis.duration_s, 2)}s · ` +
      `okno [${fmtNum(analysis.window_start_s, 2)}s–${fmtNum(analysis.window_start_s + analysis.window_duration_s, 2)}s] · NFFT=${actualNfft} · RMS ${fmtNum(analysis.rms_db, 1)} dBFS`;

    drawWaveform(analysis);
    drawSpectrogram(analysis);
  }

  function prepareCanvas(canvas, defaultW, defaultH) {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.max(320, canvas.clientWidth || defaultW);
    const h = Math.max(100, canvas.clientHeight || defaultH);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  function drawWaveform(analysis) {
    const { $ } = PO();
    const canvas = $("bio-waveform-canvas");
    if (!canvas || !analysis) return;
    const { ctx, w, h } = prepareCanvas(canvas, 860, 140);

    ctx.fillStyle = "#04101d";
    ctx.fillRect(0, 0, w, h);

    const padL = 46, padR = 14, padT = 12, padB = 22;
    const pw = w - padL - padR;
    const ph = h - padT - padB;
    const midY = padT + ph / 2;

    // Grid & zero line
    ctx.strokeStyle = "rgba(56, 189, 248, 0.16)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padL, midY);
    ctx.lineTo(w - padR, midY);
    ctx.stroke();

    const bins = analysis.waveform_bins || [];
    if (bins.length === 0) {
      ctx.fillStyle = "#93adc6";
      ctx.font = "12px sans-serif";
      ctx.fillText("Brak próbek w oknie", padL + 12, midY - 6);
      return;
    }

    const peakMax = Math.max(0.01, ...bins.map((b) => Math.max(Math.abs(b.min || 0), Math.abs(b.max || 0))));
    const barW = Math.max(1.2, pw / bins.length);

    bins.forEach((b, i) => {
      const x = padL + (i / bins.length) * pw;
      const yTop = midY - ((b.max || 0) / peakMax) * (ph * 0.46);
      const yBot = midY - ((b.min || 0) / peakMax) * (ph * 0.46);
      ctx.fillStyle = "rgba(98, 182, 203, 0.42)";
      ctx.fillRect(x, yTop, barW, Math.max(1, yBot - yTop));

      const rmsH = ((b.rms || 0) / peakMax) * (ph * 0.46);
      ctx.fillStyle = "rgba(233, 185, 106, 0.9)";
      ctx.fillRect(x, midY - rmsH, barW, Math.max(1, rmsH * 2));
    });

    // Axes labels
    ctx.fillStyle = "rgba(244, 239, 228, 0.72)";
    ctx.font = "10.5px 'SF Mono', ui-monospace, monospace";
    ctx.fillText(`+${peakMax.toFixed(2)}`, 4, padT + 10);
    ctx.fillText("0.00", 10, midY + 4);
    ctx.fillText(`-${peakMax.toFixed(2)}`, 4, padT + ph);

    const t0 = analysis.window_start_s || 0;
    const tDur = analysis.window_duration_s || 1;
    for (let k = 0; k <= 4; k++) {
      const tx = padL + (k / 4) * pw;
      const tv = t0 + (k / 4) * tDur;
      ctx.fillText(`${tv.toFixed(1)}s`, Math.min(w - 38, tx), h - 6);
    }
  }

  function specColor(norm) {
    // 0..1 -> pelagic midnight -> slate blue -> muted teal -> warm amber gold -> cream
    const t = Math.max(0, Math.min(1, norm));
    const stops = [
      [11, 26, 38],
      [27, 73, 101],
      [61, 126, 166],
      [224, 159, 62],
      [255, 243, 176],
    ];
    const x = t * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    const f = x - i;
    const r = Math.round(stops[i][0] + (stops[i + 1][0] - stops[i][0]) * f);
    const g = Math.round(stops[i][1] + (stops[i + 1][1] - stops[i][1]) * f);
    const b = Math.round(stops[i][2] + (stops[i + 1][2] - stops[i][2]) * f);
    return `rgb(${r},${g},${b})`;
  }

  function drawSpectrogram(analysis) {
    const { $ } = PO();
    const canvas = $("bio-spec-canvas");
    if (!canvas || !analysis) return;
    const { ctx, w, h } = prepareCanvas(canvas, 860, 230);

    ctx.fillStyle = "#04101d";
    ctx.fillRect(0, 0, w, h);

    const spec = analysis.spectrogram || {};
    const times = spec.times_s || [];
    const freqs = spec.freqs_hz || [];
    const mat = spec.db_matrix || [];

    const padL = 54, padR = 24, padT = 10, padB = 24;
    const pw = w - padL - padR;
    const ph = h - padT - padB;

    if (times.length === 0 || freqs.length === 0 || mat.length === 0) {
      ctx.fillStyle = "#93adc6";
      ctx.font = "12px sans-serif";
      ctx.fillText("Brak danych spektrogramu", padL + 12, padT + ph / 2);
      return;
    }

    const nT = mat.length;
    const nF = mat[0].length;
    const minDb = spec.min_db != null ? spec.min_db : -90;
    const maxDb = spec.max_db != null ? spec.max_db : 0;
    const spanDb = Math.max(1e-6, maxDb - minDb);

    const cellW = pw / nT;
    const cellH = ph / nF;

    for (let ti = 0; ti < nT; ti++) {
      const col = mat[ti];
      const x = padL + ti * cellW;
      for (let fi = 0; fi < nF; fi++) {
        const db = col[fi];
        const norm = (db - minDb) / spanDb;
        ctx.fillStyle = specColor(norm);
        const y = padT + ph - (fi + 1) * cellH;
        ctx.fillRect(x, y, Math.ceil(cellW + 0.5), Math.ceil(cellH + 0.5));
      }
    }

    // Border & labels
    ctx.strokeStyle = "rgba(244, 239, 228, 0.25)";
    ctx.strokeRect(padL, padT, pw, ph);

    ctx.fillStyle = "rgba(244, 239, 228, 0.78)";
    ctx.font = "10.5px 'SF Mono', ui-monospace, monospace";
    const maxF = freqs[freqs.length - 1] || 0;
    for (let k = 0; k <= 4; k++) {
      const fHz = (k / 4) * maxF;
      const y = padT + ph - (k / 4) * ph;
      const fLbl = maxF >= 2000 ? `${(fHz / 1000).toFixed(1)}k` : `${Math.round(fHz)}Hz`;
      ctx.fillText(fLbl, 4, Math.min(padT + ph, Math.max(padT + 10, y + 3)));
    }
    const t0 = times[0] || 0;
    const t1 = times[times.length - 1] || t0 + 1;
    for (let k = 0; k <= 4; k++) {
      const tx = padL + (k / 4) * pw;
      const tv = t0 + (k / 4) * (t1 - t0);
      ctx.fillText(`${tv.toFixed(1)}s`, Math.min(w - 40, tx), h - 6);
    }
    ctx.fillText(`dBFS [${Math.round(minDb)}…${Math.round(maxDb)}]`, padL + 6, padT + 12);
  }

  async function loadDetections() {
    const { $, apiGet, fmtInt, fmtNum, safeHtml } = PO();
    const dataset = $("bio-det-select").value;
    if (!dataset) return;
    const minScore = Number($("bio-det-min-score").value) || 0;
    $("bio-det-min-val").textContent = minScore.toFixed(2);

    const data = await apiGet(
      `/api/bioacoustics/detections?dataset=${encodeURIComponent(dataset)}&min_score=${encodeURIComponent(minScore)}&limit=250`
    );

    const sm = data.summary || {};
    $("bio-det-meta").textContent =
      `[${data.framework}] ${data.title} · Pokazano ${fmtInt(data.filtered_rows)} z ${fmtInt(data.total_rows)} · śr. score ${fmtNum(sm.mean_score, 3)}`;

    const items = data.items || [];
    renderDetectionsChart(items);

    const tbody = $("bio-det-table").querySelector("tbody");
    tbody.innerHTML = items
      .slice(0, 150)
      .map((it) => {
        const sc = Number(it.score || 0);
        const cls = sc >= 0.8 ? "badge-ok" : sc >= 0.5 ? "badge-warn" : "badge-bad";
        return `<tr>
          <td>${fmtNum(it.time_s, 2)}</td>
          <td style="color:#196d64;font-weight:600">${safeHtml(it.label)}</td>
          <td><span class="badge-tag ${cls}">${fmtNum(sc, 3)}</span></td>
        </tr>`;
      })
      .join("");
  }

  function renderDetectionsChart(items) {
    const { $ } = PO();
    destroyChart("detections");
    const byLabel = {};
    items.forEach((it) => {
      const lbl = it.label || "unknown";
      if (!byLabel[lbl]) byLabel[lbl] = [];
      byLabel[lbl].push({ x: Number(it.time_s || 0), y: Number(it.score || 0) });
    });

    const datasets = Object.keys(byLabel).map((lbl, idx) => ({
      label: `${lbl} (${byLabel[lbl].length})`,
      data: byLabel[lbl],
      backgroundColor: LABEL_PALETTE[idx % LABEL_PALETTE.length],
      pointRadius: 4,
    }));

    state.charts.detections = new Chart($("chart-bio-detections"), {
      type: "scatter",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { title: { display: true, text: "Czas w nagraniu [s]" } },
          y: { min: 0, max: 1.05, title: { display: true, text: "Pewność detekcji (score)" } },
        },
      },
    });
  }

  function renderPgdfTable(pgdfFiles) {
    const { $, safeHtml, fmtInt } = PO();
    const tbody = $("bio-pgdf-table").querySelector("tbody");
    tbody.innerHTML = pgdfFiles
      .map(
        (f) => `<tr class="clickable-row" data-pgdf-id="${safeHtml(f.id)}">
          <td style="color:#196d64;font-weight:600">${safeHtml(f.name)}</td>
          <td>${safeHtml(f.module_type || "—")}</td>
          <td>${safeHtml(f.stream_name || "—")}</td>
          <td>${fmtInt(f.n_objects)}</td>
          <td>${formatBytes(f.size_bytes)}</td>
          <td>${safeHtml((f.data_date || "").slice(0, 19).replace("T", " "))}</td>
        </tr>`
      )
      .join("");

    tbody.querySelectorAll("tr[data-pgdf-id]").forEach((tr) => {
      tr.addEventListener("click", () => {
        loadPgdfDetail(tr.dataset.pgdfId).catch((err) => {
          console.error(err);
          PO().setStatus(false, `PGDF błąd: ${err.message}`);
        });
      });
    });
  }

  async function loadPgdfDetail(pgdfId) {
    const { $, apiGet, safeHtml, fmtInt } = PO();
    state.selectedPgdfId = pgdfId;
    $("bio-pgdf-table")
      .querySelectorAll("tr[data-pgdf-id]")
      .forEach((tr) => tr.classList.toggle("selected", tr.dataset.pgdfId === pgdfId));

    const detail = await apiGet(`/api/bioacoustics/pgdf?id=${encodeURIComponent(pgdfId)}`);
    const sm = detail.summary || {};
    const samples = detail.samples || [];

    const sampleRows = samples
      .slice(0, 40)
      .map(
        (s) => `<tr>
          <td>${fmtInt(s.index)}</td>
          <td>${safeHtml(s.identifier)}</td>
          <td>${formatBytes(s.byte_length)}</td>
          <td>${safeHtml((s.timestamp_iso || "").slice(0, 23).replace("T", " "))}</td>
        </tr>`
      )
      .join("");

    $("bio-pgdf-samples").innerHTML = `
      <div class="mini-title">Nagłówek &amp; Stopka PGDF: ${safeHtml(sm.name || pgdfId)}</div>
      <div class="kv-list" style="margin-bottom:12px;">
        <div class="kv-row"><span>Moduł</span><strong>${safeHtml(sm.module_type)} (${safeHtml(sm.module_name)})</strong></div>
        <div class="kv-row"><span>Strumień</span><strong>${safeHtml(sm.stream_name)}</strong></div>
        <div class="kv-row"><span>Wersja PAMGuard</span><strong>${safeHtml(sm.version)} (${safeHtml(sm.branch)})</strong></div>
        <div class="kv-row"><span>Obiekty (stopka)</span><strong>${fmtInt(sm.n_objects)} (+${fmtInt(sm.n_background)} tło)</strong></div>
      </div>
      <div class="mini-title">Próbki chunków (${samples.length} odczytanych przez seek)</div>
      <div class="table-wrap" style="max-height:270px;">
        <table class="data-table">
          <thead><tr><th>#</th><th>Ident</th><th>Rozmiar</th><th>Timestamp UTC</th></tr></thead>
          <tbody>${sampleRows || "<tr><td colspan='4'>Brak próbek chunków danych</td></tr>"}</tbody>
        </table>
      </div>
    `;
  }

  function renderCalcofiMap(stations) {
    const { $, addOfflineBasemap, createOfflineOceanGridLayer, colorRamp, safeHtml } = PO();
    if (!state.calcofiMap) {
      const map = L.map("bio-calcofi-map", {
        center: [32.5, -120.0],
        zoom: 6,
        preferCanvas: true,
        attributionControl: true,
      });
      if (addOfflineBasemap) addOfflineBasemap(map);
      else createOfflineOceanGridLayer().addTo(map);
      state.calcofiMap = map;
      state.calcofiLayer = L.layerGroup().addTo(map);
    }

    const layer = state.calcofiLayer;
    layer.clearLayers();
    if (!stations.length) return;

    const depths = stations.map((s) => Number(s.depth_m || 0));
    const minD = Math.min(...depths);
    const maxD = Math.max(...depths);
    const bounds = [];

    stations.forEach((s) => {
      if (s.lat == null || s.lon == null) return;
      bounds.push([s.lat, s.lon]);
      const col = colorRamp(Number(s.depth_m || 0), minD, maxD);
      L.circleMarker([s.lat, s.lon], {
        radius: 5,
        color: "#faf6ed",
        weight: 1.2,
        fillColor: col,
        fillOpacity: 0.9,
      })
        .bindPopup(
          `<strong>CalCOFI Line ${safeHtml(s.line)} / Sta ${safeHtml(s.station)}</strong><br/>` +
            `Głębokość: ${safeHtml(s.depth_m)} m<br/>` +
            `Pozycja: ${Number(s.lat).toFixed(4)}°, ${Number(s.lon).toFixed(4)}°`
        )
        .addTo(layer);
    });

    if (bounds.length) state.calcofiMap.fitBounds(bounds, { padding: [22, 22] });
    $("bio-calcofi-legend").innerHTML = `
      <span class="legend-item">Głębokość stacji: <strong>${Math.round(minD)} m</strong></span>
      <span style="display:inline-block;width:140px;height:10px;border-radius:99px;background:linear-gradient(90deg,rgb(14,116,144),rgb(34,211,238),rgb(16,185,129),rgb(245,158,11),rgb(251,113,133));"></span>
      <span class="legend-item"><strong>${Math.round(maxD)} m</strong> (113 stacji CalCOFI)</span>
    `;
  }

  function bindEvents() {
    if (state.bound) return;
    state.bound = true;
    const { $, setStatus } = PO();

    const safeRun = (fn) => {
      Promise.resolve(fn()).catch((err) => {
        console.error(err);
        setStatus(false, `Bioakustyka błąd: ${err.message}`);
      });
    };

    $("bio-wav-select").addEventListener("change", () => {
      $("bio-wav-offset").value = "0";
      safeRun(loadSelectedWav);
    });
    $("bio-wav-analyze-btn").addEventListener("click", () => safeRun(loadSelectedWav));
    $("bio-wav-window").addEventListener("change", () => safeRun(loadSelectedWav));
    if ($("bio-wav-nfft")) {
      $("bio-wav-nfft").addEventListener("change", () => safeRun(loadSelectedWav));
    }

    $("bio-det-select").addEventListener("change", () => safeRun(loadDetections));
    $("bio-det-min-score").addEventListener("input", () => {
      $("bio-det-min-val").textContent = Number($("bio-det-min-score").value).toFixed(2);
    });
    $("bio-det-min-score").addEventListener("change", () => safeRun(loadDetections));
  }

  function onActivate() {
    if (state.calcofiMap) state.calcofiMap.invalidateSize();
    if (state.lastWavAnalysis) {
      drawWaveform(state.lastWavAnalysis);
      drawSpectrogram(state.lastWavAnalysis);
    }
    Object.values(state.charts).forEach((ch) => {
      if (ch && typeof ch.resize === "function") ch.resize();
    });
  }

  window.ProjectOceanModules.bioacoustics = { load, onActivate };
})();
