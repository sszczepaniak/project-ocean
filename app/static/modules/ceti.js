/* Project Ocean - Area 2: Project CETI (Coda Vowel Phonology, Coarticulation, WHAM & Hardware) */
(() => {
  "use strict";

  window.ProjectOceanModules = window.ProjectOceanModules || {};

  const COART_COLORS = {
    aa: "#196d64",
    ai: "#b88428",
    ia: "#c85a32",
    ii: "#26547c",
  };

  const state = {
    overview: null,
    offset: 0,
    limit: 50,
    total: 0,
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

  function buildQuery(paramsObj) {
    const parts = [];
    Object.keys(paramsObj).forEach((k) => {
      const v = paramsObj[k];
      if (v !== undefined && v !== null && v !== "") {
        parts.push(`${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
      }
    });
    return parts.join("&");
  }

  async function load() {
    const { $, apiGet, setStatus, fmtInt, fmtNum, fmtPct } = PO();
    bindEvents();

    const overview = await apiGet("/api/ceti/overview");
    state.overview = overview;
    const s = overview.summary || {};

    $("ceti-kpi-codas").textContent = fmtInt(s.total_codas);
    $("ceti-kpi-codas-meta").textContent = `a: ${fmtInt(s.vowel_counts && s.vowel_counts.a)} · i: ${fmtInt(s.vowel_counts && s.vowel_counts.i)} · unk: ${fmtInt(s.vowel_counts && s.vowel_counts.unknown)}`;
    $("ceti-kpi-coart").textContent = fmtInt(s.coarticulation_pairs);
    const cc = s.coart_counts || {};
    $("ceti-kpi-coart-meta").textContent = `aa:${cc.aa || 0} · ii:${cc.ii || 0} · ia:${cc.ia || 0} · ai:${cc.ai || 0}`;
    $("ceti-kpi-whales").textContent = fmtInt(s.unique_whales);
    $("ceti-kpi-whales-meta").textContent = `${fmtInt(s.named_whales)} nazwanych + unknown`;
    $("ceti-kpi-types").textContent = fmtInt(s.unique_codatypes);
    $("ceti-kpi-mismatch").textContent = fmtPct(s.mean_mismatch_pct, 1);
    $("ceti-kpi-dur-meta").textContent = `Śr. czas trwania: ${fmtNum(s.mean_duration_s, 3)} s`;

    populateFilters(overview);
    renderWhalesChart(overview.whales || []);
    renderCodatypesChart(overview.codatypes || []);
    renderSubrepos(overview.subrepos || {});

    await Promise.all([refreshCodas(), refreshCoarticulation()]);
    setStatus(true, `CETI: ${fmtInt(s.total_codas)} kod · ${fmtInt(s.coarticulation_pairs)} par koart.`);
  }

  function populateFilters(overview) {
    const { $, safeHtml, fmtInt } = PO();
    const whaleSel = $("ceti-whale");
    const whales = overview.whales || [];
    whaleSel.innerHTML =
      `<option value="all">Wszystkie osobniki (${whales.length})</option>` +
      whales
        .map((w) => `<option value="${safeHtml(w.whale)}">${safeHtml(w.whale)} (${fmtInt(w.coda_count)})</option>`)
        .join("");

    const typeSel = $("ceti-codatype");
    const types = overview.codatypes || [];
    typeSel.innerHTML =
      `<option value="all">Wszystkie typy (${types.length})</option>` +
      types
        .map((t) => `<option value="${safeHtml(t.codatype)}">${safeHtml(t.codatype)} (${fmtInt(t.count)})</option>`)
        .join("");
  }

  function renderWhalesChart(whales) {
    const { $ } = PO();
    destroyChart("whales");
    const sorted = [...whales].sort((a, b) => (b.coda_count || 0) - (a.coda_count || 0));
    state.charts.whales = new Chart($("chart-ceti-whales"), {
      type: "bar",
      data: {
        labels: sorted.map((w) => w.whale),
        datasets: [
          {
            label: "a-vowel",
            data: sorted.map((w) => w.a_count || 0),
            backgroundColor: "rgba(25, 109, 100, 0.85)",
            borderRadius: 3,
          },
          {
            label: "i-vowel",
            data: sorted.map((w) => w.i_count || 0),
            backgroundColor: "rgba(200, 90, 50, 0.85)",
            borderRadius: 3,
          },
          {
            label: "unknown",
            data: sorted.map((w) => w.unknown_count || 0),
            backgroundColor: "rgba(138, 130, 118, 0.55)",
            borderRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { stacked: true, ticks: { maxRotation: 45, minRotation: 0 } },
          y: { stacked: true, title: { display: true, text: "Liczba kod" } },
        },
      },
    });
  }

  function renderCodatypesChart(codatypes) {
    const { $ } = PO();
    destroyChart("codatypes");
    const top = [...codatypes].slice(0, 12);
    state.charts.codatypes = new Chart($("chart-ceti-codatypes"), {
      type: "bar",
      data: {
        labels: top.map((t) => t.codatype),
        datasets: [
          {
            label: "a-vowel",
            data: top.map((t) => t.a_count || 0),
            backgroundColor: "rgba(38, 84, 124, 0.85)",
          },
          {
            label: "i-vowel",
            data: top.map((t) => t.i_count || 0),
            backgroundColor: "rgba(184, 132, 40, 0.85)",
          },
          {
            label: "Pozostałe / unknown",
            data: top.map((t) => Math.max(0, (t.count || 0) - (t.a_count || 0) - (t.i_count || 0))),
            backgroundColor: "rgba(138, 130, 118, 0.45)",
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { stacked: true, title: { display: true, text: "Liczba kod" } },
          y: { stacked: true },
        },
      },
    });
  }

  function renderCoartChart(items) {
    const { $ } = PO();
    destroyChart("coart");
    const grouped = { aa: [], ii: [], ia: [], ai: [] };
    items.forEach((it) => {
      const k = it.coart || "other";
      if (!grouped[k]) grouped[k] = [];
      if (it.f1pk_hz != null && it.f2pk_hz != null) {
        grouped[k].push({
          x: it.f1pk_hz,
          y: it.f2pk_hz,
          whale: it.whale,
          delta: it.deltasec,
          codanum: it.codanum,
        });
      }
    });

    const datasets = Object.keys(grouped)
      .filter((k) => grouped[k].length > 0)
      .map((k) => ({
        label: `${k} (${grouped[k].length})`,
        data: grouped[k],
        backgroundColor: COART_COLORS[k] || "#a78bfa",
        pointRadius: k === "aa" || k === "ii" ? 3.2 : 4.8,
      }));

    state.charts.coart = new Chart($("chart-ceti-coart"), {
      type: "scatter",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom" },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const r = ctx.raw;
                return `${r.whale} #${r.codanum}: F1=${r.x} Hz, F2=${r.y} Hz (Δt=${r.delta}s)`;
              },
            },
          },
        },
        scales: {
          x: { title: { display: true, text: "F1 peak [Hz]" } },
          y: { title: { display: true, text: "F2 peak [Hz]" } },
        },
      },
    });
  }

  function formatSensorChip(s) {
    const { safeHtml } = PO();
    if (s == null) return "";
    if (typeof s !== "object") return safeHtml(s);
    const parts = [];
    if (s.type) parts.push(safeHtml(s.type));
    const hw = [s.brand, s.model].filter(Boolean).map((x) => safeHtml(x)).join(" ");
    if (hw) parts.push(hw);
    if (s.sample_rate != null && s.sample_rate !== "") {
      parts.push(`${safeHtml(s.sample_rate)} Hz`);
    } else if (s.sample_rates && typeof s.sample_rates === "object") {
      const sr = Object.keys(s.sample_rates)
        .map((k) => `${safeHtml(k)}:${safeHtml(s.sample_rates[k])}Hz`)
        .join("/");
      if (sr) parts.push(sr);
    }
    if (parts.length === 0) {
      return Object.keys(s)
        .map((k) => `${safeHtml(k)}=${safeHtml(s[k])}`)
        .join(" ");
    }
    return parts.join(" · ");
  }

  function renderSubrepos(subrepos) {
    const { $, safeHtml, fmtInt } = PO();
    const wham = subrepos.wham || {};
    const tag = subrepos.whale_tag_embedded || {};
    const ingest = subrepos.data_ingest || {};

    const whamRows = (wham.configs || [])
      .map(
        (c) => `<div class="kv-row">
          <span>${safeHtml(c.name)}</span>
          <strong>steps=${safeHtml(c.num_steps)} · codebooks=${safeHtml(c.n_mask_codebooks)} · cutoff=${safeHtml(c.sample_cutoff)}</strong>
        </div>`
      )
      .join("");

    const sensorChips = (tag.sensors || [])
      .map((s) => `<span class="info-chip">${formatSensorChip(s)}</span>`)
      .filter(Boolean)
      .join("");

    const cmdChips = (ingest.commands || [])
      .map((c) => `<span class="info-chip">${safeHtml(c)}</span>`)
      .join("");

    const cfg = tag.config || {};
    const cfgRows = Object.keys(cfg)
      .slice(0, 5)
      .map((k) => `<div class="kv-row"><span>${safeHtml(k)}</span><strong>${safeHtml(cfg[k])}</strong></div>`)
      .join("");

    $("ceti-subrepos").innerHTML = `
      <div class="subrepo-card">
        <h3>WHAM / VampNet (Generowanie dźwięku AI)</h3>
        <p class="card-sub">Model AI uczący się „mowy” kaszalotów — potrafi uzupełniać i generować realistyczne sekwencje kliknięć. Konfiguracje z <code>wham/generation/prompt_configs.py</code></p>
        <div class="kv-list">${whamRows || "<div class='card-sub'>Brak konfiguracji</div>"}</div>
        <div class="chip-list">${(wham.modules || []).map((m) => `<span class="info-chip">${safeHtml(m)}</span>`).join("")}</div>
      </div>

      <div class="subrepo-card">
        <h3>Whale Tag Embedded (${safeHtml(tag.tag_id || "CETI Tag")})</h3>
        <p class="card-sub">Wodoszczelny komputer mocowany przyssawkami na grzbiecie wieloryba — nagrywa dźwięk w 3 kanałach (do ${fmtInt(tag.audio_sample_rate_hz || 96000)} Hz) oraz ruch i głębokość.</p>
        <div class="kv-list">${cfgRows}</div>
        <div class="chip-list">${sensorChips}</div>
      </div>

      <div class="subrepo-card">
        <h3>Data Ingest Pipeline (Przesył danych)</h3>
        <p class="card-sub">Automatyczny potok pobierający nagrania ze znaczników na oceanie i porządkujący je w bazie badawczej (<code>data-ingest/ceti/cli.py</code>).</p>
        <div class="chip-list">${cmdChips || "<span class='info-chip'>ingest</span>"}</div>
      </div>
    `;
  }

  async function refreshCodas() {
    const { $, apiGet, safeHtml, fmtInt, fmtNum, fmtPct } = PO();
    const qs = buildQuery({
      whale: $("ceti-whale").value,
      codatype: $("ceti-codatype").value,
      handv: $("ceti-handv").value,
      autov: $("ceti-autov").value,
      sort: $("ceti-sort").value,
      limit: state.limit,
      offset: state.offset,
    });
    const data = await apiGet(`/api/ceti/codas?${qs}`);
    state.total = data.total || 0;
    const items = data.items || [];

    const page = Math.floor(state.offset / state.limit) + 1;
    const maxPage = Math.max(1, Math.ceil(state.total / state.limit));
    const sm = data.summary || {};
    $("ceti-page-meta").textContent =
      `Wyników: ${fmtInt(state.total)} · Strona ${page} z ${maxPage} · Śr. czas: ${fmtNum(sm.mean_duration_s, 3)} s · Śr. niezgodność: ${fmtPct(sm.mean_mismatch_pct, 1)}`;
    $("ceti-prev").disabled = state.offset <= 0;
    $("ceti-next").disabled = state.offset + state.limit >= state.total;

    const tbody = $("ceti-codas-table").querySelector("tbody");
    tbody.innerHTML = items
      .map((r) => {
        const mm = r.mismatch_pct;
        const mmCls = mm == null ? "" : mm > 40 ? "badge-bad" : mm > 0 ? "badge-warn" : "badge-ok";
        return `<tr>
          <td>${safeHtml(r.codanum)}</td>
          <td style="color:#196d64;font-weight:600">${safeHtml(r.whale)}</td>
          <td>${r.focal ? "tak" : "nie"}</td>
          <td>${safeHtml(r.codatype)}</td>
          <td>${fmtNum(r.duration_s, 3)}</td>
          <td>${safeHtml(r.handv)}</td>
          <td>${safeHtml(r.autovbycoda)}</td>
          <td><code>${safeHtml(r.autovpkcodastr || "—")}</code></td>
          <td>${mm != null ? `<span class="badge-tag ${mmCls}">${fmtPct(mm, 1)}</span>` : "—"}</td>
          <td>${fmtNum(r.meandist_pk1, 1)}</td>
          <td>${fmtNum(r.meandist_pk2, 1)}</td>
        </tr>`;
      })
      .join("");
  }

  async function refreshCoarticulation() {
    const { $, apiGet } = PO();
    const qs = buildQuery({
      whale: $("ceti-whale").value,
      coart: $("ceti-coart").value,
      limit: 1200,
    });
    const data = await apiGet(`/api/ceti/coarticulation?${qs}`);
    renderCoartChart(data.items || []);
  }

  function bindEvents() {
    if (state.bound) return;
    state.bound = true;
    const { $, setStatus } = PO();

    const safeRun = (fn) => {
      Promise.resolve(fn()).catch((err) => {
        console.error(err);
        setStatus(false, `CETI błąd: ${err.message}`);
      });
    };

    ["ceti-whale", "ceti-codatype", "ceti-handv", "ceti-autov", "ceti-sort"].forEach((id) => {
      $(id).addEventListener("change", () => {
        state.offset = 0;
        safeRun(refreshCodas);
        if (id === "ceti-whale") safeRun(refreshCoarticulation);
      });
    });

    $("ceti-coart").addEventListener("change", () => {
      safeRun(refreshCoarticulation);
    });

    $("ceti-prev").addEventListener("click", () => {
      state.offset = Math.max(0, state.offset - state.limit);
      safeRun(refreshCodas);
    });

    $("ceti-next").addEventListener("click", () => {
      state.offset += state.limit;
      safeRun(refreshCodas);
    });
  }

  function onActivate() {
    Object.values(state.charts).forEach((ch) => {
      if (ch && typeof ch.resize === "function") ch.resize();
    });
  }

  window.ProjectOceanModules.ceti = { load, onActivate };
})();
