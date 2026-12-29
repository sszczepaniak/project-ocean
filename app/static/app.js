/* Project Ocean - Module 1: Sea Turtle Telemetry, Dive Profiler & Habitat Observatory */
(() => {
  "use strict";

  const SITE_LABELS = {
    aldabra: "Aldabra",
    europa: "Europa",
    mayotte: "Mayotte",
    reunion: "Réunion",
  };
  const SITE_COLORS = {
    aldabra: "#196d64",
    europa: "#26547c",
    mayotte: "#b88428",
    reunion: "#c85a32",
  };
  const TOD_COLORS = {
    dawn: "#d49a2a",
    morning: "#2f80a8",
    afternoon: "#196d64",
    dusk: "#c85a32",
    night: "#4c4c7a",
  };
  const TAG_PALETTE = [
    "#196d64", "#c85a32", "#26547c", "#b88428", "#6d597a", "#3d857d", "#d4764e",
  ];
  const SEASON_LABELS = {
    spring: "Wiosna",
    summer: "Lato",
    autumn: "Jesień",
    winter: "Zima",
  };
  const PROF_LABELS = {
    temp: "Temperatura [°C]",
    sal: "Zasolenie [PSU]",
    curr: "Prądy [m/s]",
    chl: "Chlorofil 3D [mg/m³]",
    pp: "Produkcja pierwotna",
    density: "Gęstość wody [kg/m³]",
  };

  // Global Chart.js defaults for warm Nautical Field Atlas paper
  if (window.Chart) {
    Chart.defaults.color = "#415663";
    Chart.defaults.borderColor = "rgba(16, 33, 43, 0.09)";
    Chart.defaults.font.family = '"Avenir Next", "Helvetica Neue", -apple-system, BlinkMacSystemFont, sans-serif';
    Chart.defaults.font.size = 11.5;
  }

  const AREA_LABELS = {
    turtles: { sub: "/ Żółwie morskie", desc: "Obserwatorium Telemetrii Żółwi Morskich, Profili Nurkowania i Siedlisk" },
    ceti: { sub: "/ Project CETI", desc: "Fonologia Kod Kaszalotów, Koartykulacja, WHAM & Sprzęt Tagów" },
    bioacoustics: { sub: "/ Bioakustyka PAM", desc: "Analiza Nagrań WAV/STFT, Inspekcja PGDF, Detekcje ML & Stacje CalCOFI" },
    robotics: { sub: "/ Robotyka morska", desc: "Symulacje Stonefish, Pojazdy MBARI, Siatki 3D & Katalog Robotyki" },
  };

  const state = {
    activeArea: "turtles",
    activeTab: "overview",
    areaLoaded: { turtles: true },
    areaLoading: {},
    overviewData: null,
    swioTurtles: [],
    swioGateways: [],
    swioSites: [],
    medTags: [],
    medHabitatStats: null,
    medSelectedPoint: null,
    medProfileData: null,
    medStatMode: "cp",
    ovRegion: "swio",
    currentDiveId: null,
    currentDiveSort: "time_asc",
    diveTimelineItems: [],
    telLossRows: [],
    telSort: { col: "msg_loss_pct", dir: "desc" },
    expOffset: 0,
    expLimit: 50,
    expTotal: 0,
    tabLoaded: {},
    maps: {},
    layers: {},
    charts: {},
  };

  // Helpers
  const $ = (id) => document.getElementById(id);
  const fmtInt = (v) => (v == null || isNaN(v) ? "—" : Number(v).toLocaleString("pl-PL"));
  const fmtNum = (v, d = 2) => (v == null || isNaN(v) ? "—" : Number(v).toFixed(d));
  const fmtPct = (v, d = 1) => (v == null || isNaN(v) ? "—" : `${Number(v).toFixed(d)}%`);
  const fmtP = (p) => {
    if (p == null) return "—";
    if (p < 0.0001) return p.toExponential(2);
    return p.toFixed(4);
  };

  async function apiGet(url) {
    if (window.PROJECT_OCEAN_STATIC_API) {
      return window.PROJECT_OCEAN_STATIC_API.get(url);
    }
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
    return res.json();
  }

  function resolveAudioUrl(wavId) {
    if (window.PROJECT_OCEAN_STATIC_API && window.PROJECT_OCEAN_STATIC_API.audioUrl) {
      return window.PROJECT_OCEAN_STATIC_API.audioUrl(wavId);
    }
    return `/api/bioacoustics/audio?id=${encodeURIComponent(wavId)}`;
  }

  function destroyChart(key) {
    if (state.charts[key]) {
      state.charts[key].destroy();
      delete state.charts[key];
    }
  }

  function setStatus(ok, text) {
    const el = $("global-status");
    el.classList.toggle("error", !ok);
    el.querySelector("span:last-child").textContent = text;
  }

  function createOfflineOceanGridLayer() {
    const OceanGrid = L.GridLayer.extend({
      createTile: function (coords) {
        const tile = document.createElement("canvas");
        const size = this.getTileSize();
        tile.width = size.x;
        tile.height = size.y;
        const ctx = tile.getContext("2d");

        // Deep Prussian-blue bathymetric ocean background (zero external HTTP requests)
        const grad = ctx.createLinearGradient(0, 0, size.x, size.y);
        grad.addColorStop(0, "#102c3f");
        grad.addColorStop(1, "#0b2030");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, size.x, size.y);

        // Subtle chart graticule boundary
        ctx.strokeStyle = "rgba(244, 239, 228, 0.05)";
        ctx.lineWidth = 1;
        ctx.strokeRect(0.5, 0.5, size.x - 1, size.y - 1);

        const map = this._map;
        if (map) {
          const nwPx = L.point(coords.x * size.x, coords.y * size.y);
          const sePx = L.point((coords.x + 1) * size.x, (coords.y + 1) * size.y);
          const nw = map.unproject(nwPx, coords.z);
          const se = map.unproject(sePx, coords.z);

          // Adaptive degree step based on zoom level
          let step = 10;
          if (coords.z >= 10) step = 0.25;
          else if (coords.z >= 8) step = 0.5;
          else if (coords.z >= 6) step = 1;
          else if (coords.z >= 4) step = 5;

          const minLat = Math.max(-85, Math.min(nw.lat, se.lat));
          const maxLat = Math.min(85, Math.max(nw.lat, se.lat));
          const minLon = Math.min(nw.lng, se.lng);
          const maxLon = Math.max(nw.lng, se.lng);

          ctx.strokeStyle = "rgba(244, 239, 228, 0.11)";
          ctx.fillStyle = "rgba(244, 239, 228, 0.45)";
          ctx.font = "10px 'SF Mono', ui-monospace, Menlo, monospace";

          const startLat = Math.ceil(minLat / step) * step;
          for (let lat = startLat; lat <= maxLat + 1e-9; lat += step) {
            const p = map.project(L.latLng(lat, nw.lng), coords.z);
            const y = p.y - nwPx.y;
            if (y >= 0 && y <= size.y) {
              ctx.beginPath();
              ctx.moveTo(0, y);
              ctx.lineTo(size.x, y);
              ctx.stroke();
              const dec = step < 1 ? 2 : 0;
              const lbl = `${Math.abs(lat).toFixed(dec)}°${lat >= 0 ? "N" : "S"}`;
              ctx.fillText(lbl, 4, Math.max(11, y - 3));
            }
          }

          const startLon = Math.ceil(minLon / step) * step;
          for (let lon = startLon; lon <= maxLon + 1e-9; lon += step) {
            const p = map.project(L.latLng(nw.lat, lon), coords.z);
            const x = p.x - nwPx.x;
            if (x >= 0 && x <= size.x) {
              ctx.beginPath();
              ctx.moveTo(x, 0);
              ctx.lineTo(x, size.y);
              ctx.stroke();
              const wrapped = ((((lon + 180) % 360) + 360) % 360) - 180;
              const dec = step < 1 ? 2 : 0;
              const lbl = `${Math.abs(wrapped).toFixed(dec)}°${wrapped >= 0 ? "E" : "W"}`;
              ctx.fillText(lbl, Math.min(size.x - 44, x + 3), size.y - 5);
            }
          }
        }
        return tile;
      },
    });
    return new OceanGrid({ maxZoom: 18, attribution: "Offline Ocean Graticule" });
  }

  let _coastPromise = null;
  function loadCoastlinesGeoJson() {
    if (!_coastPromise) {
      _coastPromise = fetch("./data/coastlines.geojson")
        .then((res) => (res.ok ? res.json() : null))
        .catch(() => null);
    }
    return _coastPromise;
  }

  const GEO_LABELS = [
    [42.9, 12.6, "Włochy", "land"],
    [43.1, 15.8, "Adriatyk", "sea"],
    [38.3, 18.6, "M. Jońskie", "sea"],
    [37.4, 14.2, "Sycylia", "land"],
    [-19.2, 46.7, "Madagaskar", "land"],
    [-9.42, 46.35, "Aldabra", "sea"],
    [-22.36, 40.36, "Europa", "sea"],
    [-12.82, 45.16, "Mayotte", "sea"],
    [-21.12, 55.53, "Réunion", "sea"],
    [-17.2, 35.4, "Mozambik", "land"],
    [36.3, -119.5, "Kalifornia", "land"],
    [30.2, -114.5, "Baja", "land"],
  ];

  function addOfflineBasemap(map) {
    createOfflineOceanGridLayer().addTo(map);
    if (!map.getPane("coastPane")) {
      const pane = map.createPane("coastPane");
      pane.style.zIndex = "250";
      pane.style.pointerEvents = "none";
    }
    loadCoastlinesGeoJson().then((geojson) => {
      if (!geojson || !geojson.features) return;
      L.geoJSON(geojson, {
        pane: "coastPane",
        interactive: false,
        style: () => ({
          color: "#8f7f63",
          weight: 1.2,
          fillColor: "#dfd6c1",
          fillOpacity: 0.94,
        }),
      }).addTo(map);
      GEO_LABELS.forEach(([lat, lon, text, kind]) => {
        L.marker([lat, lon], {
          pane: "coastPane",
          interactive: false,
          icon: L.divIcon({
            className: `coast-label ${kind || "sea"}`,
            html: text,
            iconSize: [0, 0],
            iconAnchor: kind === "sea" ? [-12, 7] : [-2, 6],
          }),
        }).addTo(map);
      });
    });
  }

  function initLeafletMap(key, elId, center, zoom) {
    if (state.maps[key]) return state.maps[key];
    const map = L.map(elId, {
      center,
      zoom,
      preferCanvas: true,
      attributionControl: true,
    });
    addOfflineBasemap(map);
    state.maps[key] = map;
    state.layers[key] = L.layerGroup().addTo(map);
    return map;
  }

  function colorRamp(val, vmin, vmax) {
    const t = Math.max(0, Math.min(1, (val - vmin) / Math.max(1e-9, vmax - vmin)));
    // Pelagic teal -> seafoam -> brass -> terracotta coral
    const stops = [
      [38, 84, 124],
      [42, 138, 130],
      [140, 179, 105],
      [216, 160, 56],
      [200, 90, 50],
    ];
    const x = t * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    const f = x - i;
    const r = Math.round(stops[i][0] + (stops[i + 1][0] - stops[i][0]) * f);
    const g = Math.round(stops[i][1] + (stops[i + 1][1] - stops[i][1]) * f);
    const b = Math.round(stops[i][2] + (stops[i + 1][2] - stops[i][2]) * f);
    return `rgb(${r},${g},${b})`;
  }

  function safeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // -------------------- AREA & TAB ROUTING --------------------
  function switchArea(area) {
    state.activeArea = area;
    document.querySelectorAll(".area-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.area === area);
    });
    document.querySelectorAll(".portal-card").forEach((b) => {
      b.classList.toggle("active", b.dataset.storyArea === area);
    });
    document.querySelectorAll(".area-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `area-${area}`);
    });
    const mainTabs = $("main-tabs");
    if (mainTabs) {
      mainTabs.classList.toggle("hidden", area !== "turtles");
    }
    const meta = AREA_LABELS[area] || AREA_LABELS.turtles;
    if ($("brand-area-sub")) $("brand-area-sub").textContent = meta.sub;
    if ($("brand-area-desc")) $("brand-area-desc").textContent = meta.desc;

    if (area === "turtles") {
      setTimeout(() => {
        if (state.activeTab === "overview" && state.maps.overview) state.maps.overview.invalidateSize();
        if (state.activeTab === "habitat" && state.maps.med) state.maps.med.invalidateSize();
        if (state.activeTab === "telemetry" && state.maps.tel) state.maps.tel.invalidateSize();
      }, 60);
      if (state.overviewData && state.overviewData.overview) {
        const ov = state.overviewData.overview;
        setStatus(true, `${fmtInt(ov.swio_dives)} nurk. · ${fmtInt(ov.med_presence)} fixów`);
      }
      return;
    }

    const mod = (window.ProjectOceanModules || {})[area];
    if (!mod) {
      setStatus(false, `Brak modułu: ${area}`);
      return;
    }
    if (!state.areaLoaded[area]) {
      if (state.areaLoading[area]) return;
      state.areaLoading[area] = true;
      setStatus(true, `Ładowanie obszaru: ${area}…`);
      Promise.resolve(mod.load())
        .then(() => {
          state.areaLoaded[area] = true;
          state.areaLoading[area] = false;
          if (typeof mod.onActivate === "function") setTimeout(() => mod.onActivate(), 60);
        })
        .catch((err) => {
          state.areaLoading[area] = false;
          console.error(err);
          setStatus(false, `Błąd: ${err.message}`);
        });
    } else if (typeof mod.onActivate === "function") {
      setTimeout(() => mod.onActivate(), 60);
    }
  }

  function switchTab(tab) {
    state.activeTab = tab;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tab);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("active", p.id === `tab-${tab}`);
    });
    setTimeout(() => {
      if (tab === "overview" && state.maps.overview) state.maps.overview.invalidateSize();
      if (tab === "habitat" && state.maps.med) state.maps.med.invalidateSize();
      if (tab === "telemetry" && state.maps.tel) state.maps.tel.invalidateSize();
    }, 60);
    ensureTabLoaded(tab);
  }

  async function ensureTabLoaded(tab) {
    if (state.tabLoaded[tab]) return;
    try {
      if (tab === "overview") await loadOverview();
      if (tab === "dives") await loadDivesTab();
      if (tab === "habitat") await loadHabitatTab();
      if (tab === "telemetry") await loadTelemetryTab();
      if (tab === "explorer") await loadExplorerTab();
      state.tabLoaded[tab] = true;
    } catch (err) {
      console.error(err);
      setStatus(false, `Błąd: ${err.message}`);
    }
  }

  // -------------------- TAB 1: OVERVIEW --------------------
  async function loadOverview() {
    const data = await apiGet("/api/overview");
    state.overviewData = data;
    state.swioSites = data.swio_sites || [];
    state.swioGateways = data.swio_gateways || [];
    const ov = data.overview || {};

    $("kpi-dives").textContent = fmtInt(ov.swio_dives);
    $("kpi-dives-meta").textContent = `${ov.swio_date_start || ""} → ${ov.swio_date_end || ""}`;
    $("kpi-turtles").textContent = fmtInt(ov.swio_turtles);
    const spText = (ov.species_counts || []).map((s) => `${s.species}: ${s.count}`).join(" · ");
    $("kpi-turtles-meta").textContent = spText || "SWIO";
    $("kpi-gateways").textContent = fmtInt(ov.swio_gateways);
    $("kpi-med-pres").textContent = fmtInt(ov.med_presence);
    $("kpi-med-meta").textContent = `${ov.med_tags || 0} żółwi · +${fmtInt(ov.med_absence)} absence`;
    $("kpi-max-depth").textContent = `${fmtNum(ov.swio_max_depth_m, 1)} m`;
    $("kpi-temp-meta").textContent = `Śr. głęb. ${fmtNum(ov.swio_mean_depth_m, 1)} m · Temp. ${fmtNum(ov.swio_mean_temp_c, 1)}°C`;

    setStatus(true, `${fmtInt(ov.swio_dives)} nurk. · ${fmtInt(ov.med_presence)} fixów`);

    // Map
    initLeafletMap("overview", "overview-map", [-16.8, 47.0], 5);
    await renderOverviewMap(state.ovRegion);

    // Chart 1: SWIO Sites dives + loss %
    destroyChart("ovSites");
    state.charts.ovSites = new Chart($("chart-ov-sites"), {
      type: "bar",
      data: {
        labels: state.swioSites.map((s) => SITE_LABELS[s.location] || s.location),
        datasets: [
          {
            label: "Liczba nurkowań",
            data: state.swioSites.map((s) => s.total_dives),
            backgroundColor: state.swioSites.map((s) => SITE_COLORS[s.location] || "#196d64"),
            borderRadius: 5,
            yAxisID: "y",
          },
          {
            label: "Śr. strata pakietów [%]",
            data: state.swioSites.map((s) => Number((s.avg_msg_loss_pct || 0).toFixed(1))),
            type: "line",
            borderColor: "#c85a32",
            backgroundColor: "#c85a32",
            tension: 0.3,
            yAxisID: "y1",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          y: { title: { display: true, text: "Nurkowania" } },
          y1: {
            position: "right",
            min: 0,
            max: 100,
            grid: { drawOnChartArea: false },
            title: { display: true, text: "Strata [%]" },
          },
        },
      },
    });

    // Chart 2: Biometrics scatter (Weight vs CCL)
    const brief = data.swio_turtles_brief || [];
    const green = brief.filter((t) => t.species === "Green" && t.weight_kg && t.length_curv_cm);
    const hawks = brief.filter((t) => t.species === "Hawksbill" && t.weight_kg && t.length_curv_cm);
    destroyChart("ovBio");
    state.charts.ovBio = new Chart($("chart-ov-bio"), {
      type: "scatter",
      data: {
        datasets: [
          {
            label: `Green (${green.length})`,
            data: green.map((t) => ({ x: t.length_curv_cm, y: t.weight_kg, name: t.name, loc: t.location })),
            backgroundColor: "rgba(25, 109, 100, 0.85)",
            pointRadius: 6,
          },
          {
            label: `Hawksbill (${hawks.length})`,
            data: hawks.map((t) => ({ x: t.length_curv_cm, y: t.weight_kg, name: t.name, loc: t.location })),
            backgroundColor: "rgba(200, 90, 50, 0.88)",
            pointRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom" },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.raw.name} (${SITE_LABELS[ctx.raw.loc] || ctx.raw.loc}): ${ctx.raw.x} cm, ${ctx.raw.y} kg`,
            },
          },
        },
        scales: {
          x: { title: { display: true, text: "Długość krzywoliniowa pancerza [cm]" } },
          y: { title: { display: true, text: "Masa ciała [kg]" } },
        },
      },
    });

    // Chart 3: Med seasonal habitat
    const seasons = ["spring", "summer", "autumn", "winter"];
    const msh = ov.med_season_habitat || [];
    const lookup = (s, h) => {
      const f = msh.find((r) => r.season === s && r.habitat === h);
      return f ? f.count : 0;
    };
    destroyChart("ovMedSeason");
    state.charts.ovMedSeason = new Chart($("chart-ov-med-season"), {
      type: "bar",
      data: {
        labels: seasons.map((s) => SEASON_LABELS[s]),
        datasets: [
          {
            label: "Przybrzeżne (coastal)",
            data: seasons.map((s) => lookup(s, "coastal")),
            backgroundColor: "rgba(25, 109, 100, 0.82)",
            borderRadius: 5,
          },
          {
            label: "Pelagiczne (pelagic)",
            data: seasons.map((s) => lookup(s, "pelagic")),
            backgroundColor: "rgba(38, 84, 124, 0.82)",
            borderRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { stacked: true },
          y: { stacked: true, title: { display: true, text: "Liczba obserwacji" } },
        },
      },
    });
  }

  async function renderOverviewMap(region) {
    state.ovRegion = region;
    $("ov-region-swio").classList.toggle("active", region === "swio");
    $("ov-region-med").classList.toggle("active", region === "med");

    const map = state.maps.overview;
    const layer = state.layers.overview;
    layer.clearLayers();

    if (region === "swio") {
      const bounds = [];
      (state.swioGateways || []).forEach((gw) => {
        if (gw.lat == null || gw.lng == null) return;
        bounds.push([gw.lat, gw.lng]);
        L.marker([gw.lat, gw.lng], {
          icon: L.divIcon({
            className: "",
            html: `<div style="width:11px;height:11px;background:#e09f3e;transform:rotate(45deg);border:1.5px solid #fff8e6;box-shadow:0 1px 4px rgba(0,0,0,0.4);"></div>`,
            iconSize: [11, 11],
            iconAnchor: [5, 5],
          }),
        })
          .bindPopup(`<strong>Bramka: ${safeHtml(gw.name)}</strong><br/>Sieć: ${safeHtml(SITE_LABELS[gw.network] || gw.network)}<br/>EUI: <code>${safeHtml(gw.eui)}</code>`)
          .addTo(layer);
      });

      const turtles = (state.overviewData && state.overviewData.swio_turtles_brief) || [];
      turtles.forEach((t) => {
        if (t.release_lat == null || t.release_lng == null) return;
        bounds.push([t.release_lat, t.release_lng]);
        const col = t.species === "Green" ? "#3ca37c" : "#e07a5f";
        L.circleMarker([t.release_lat, t.release_lng], {
          radius: 6,
          color: "#faf6ed",
          weight: 1.5,
          fillColor: col,
          fillOpacity: 0.92,
        })
          .bindPopup(`<strong>${safeHtml(t.name)}</strong> (${safeHtml(t.species)})<br/>Wyspa: ${safeHtml(SITE_LABELS[t.location] || t.location)}<br/>Nurkowań: ${fmtInt(t.dive_rows)}<br/>Maks. głęb.: ${fmtNum(t.max_maxdepth_m, 1)} m`)
          .addTo(layer);
      });

      if (bounds.length) map.fitBounds(bounds, { padding: [30, 30] });
      $("overview-map-legend").innerHTML = `
        <span class="legend-item"><span class="legend-diamond" style="background:#e09f3e"></span> Bramka LoRaWAN (14)</span>
        <span class="legend-item"><span class="legend-swatch" style="background:#3ca37c"></span> Green turtle (Chelonia mydas)</span>
        <span class="legend-item"><span class="legend-swatch" style="background:#e07a5f"></span> Hawksbill turtle (Eretmochelys imbricata)</span>
      `;
    } else {
      const data = await apiGet("/api/med/tracks?max_points=1400");
      const byTag = {};
      (data.presence || []).forEach((p) => {
        if (!byTag[p.tag_id]) byTag[p.tag_id] = [];
        byTag[p.tag_id].push(p);
      });
      const bounds = [];
      const tags = Object.keys(byTag).sort();
      tags.forEach((tag, idx) => {
        const col = TAG_PALETTE[idx % TAG_PALETTE.length];
        const coords = byTag[tag].map((p) => [p.lat, p.lon]);
        coords.forEach((c) => bounds.push(c));
        L.polyline(coords, { color: col, weight: 2, opacity: 0.78 }).bindPopup(`<strong>Tag ${safeHtml(tag)}</strong> (${coords.length} pkt w podglądzie)`).addTo(layer);
      });
      if (bounds.length) map.fitBounds(bounds, { padding: [26, 26] });
      $("overview-map-legend").innerHTML = tags
        .map((t, i) => `<span class="legend-item"><span class="legend-swatch" style="background:${TAG_PALETTE[i % TAG_PALETTE.length]}"></span> ${safeHtml(t)}</span>`)
        .join("");
    }
  }

  // -------------------- TAB 2: SWIO DIVE PROFILER --------------------
  async function ensureSwioTurtles() {
    if (state.swioTurtles.length > 0) return;
    const d = await apiGet("/api/swio/turtles");
    state.swioTurtles = d.turtles || [];
    state.swioGateways = d.gateways || [];
    state.swioSites = d.sites || [];
  }

  function populateTurtleSelect(selectId, locationFilter, includeAll) {
    const sel = $(selectId);
    const prev = sel.value;
    const filtered = state.swioTurtles.filter((t) => !locationFilter || locationFilter === "all" || t.location === locationFilter);
    let html = includeAll ? `<option value="all">Wszystkie osobniki (${filtered.length})</option>` : "";
    html += filtered
      .map((t) => `<option value="${safeHtml(t.name)}">${safeHtml(t.name)} · ${safeHtml(SITE_LABELS[t.location] || t.location)} · ${safeHtml(t.species)} (${fmtInt(t.dive_rows)} nurk.)</option>`)
      .join("");
    sel.innerHTML = html;
    if (prev && Array.from(sel.options).some((o) => o.value === prev)) {
      sel.value = prev;
    } else if (filtered.length > 0) {
      sel.value = includeAll ? "all" : filtered[0].name;
    }
  }

  async function loadDivesTab() {
    await ensureSwioTurtles();
    populateTurtleSelect("dive-turtle", "all", true);
    // Pick a turtle with lots of dives for a great first waveform
    const sortedByRows = [...state.swioTurtles].sort((a, b) => (b.dive_rows || 0) - (a.dive_rows || 0));
    if (sortedByRows.length) $("dive-turtle").value = sortedByRows[0].name;
    await refreshDivesView("time_asc");
  }

  function buildDiveQueryParams(sortOverride) {
    const params = new URLSearchParams();
    const loc = $("dive-loc").value;
    const turtle = $("dive-turtle").value;
    const tod = $("dive-tod").value;
    const cat = $("dive-cat").value;
    if (loc && loc !== "all") params.set("location", loc);
    if (turtle && turtle !== "all") params.set("turtle", turtle);
    if (tod && tod !== "all") params.set("time_of_day", tod);
    if (cat && cat !== "all") params.set("maxdepth_cat", cat);
    params.set("sort", sortOverride || state.currentDiveSort || "time_asc");
    return params;
  }

  async function refreshDivesView(sortOverride) {
    if (sortOverride) state.currentDiveSort = sortOverride;
    const qBase = buildDiveQueryParams(state.currentDiveSort);
    const qTimeline = new URLSearchParams(qBase.toString());
    qTimeline.set("limit", "350");

    const qCirc = new URLSearchParams();
    if ($("dive-loc").value !== "all") qCirc.set("location", $("dive-loc").value);
    if ($("dive-turtle").value !== "all") qCirc.set("turtle", $("dive-turtle").value);

    const [divesData, circData] = await Promise.all([
      apiGet(`/api/swio/dives?${qTimeline.toString()}`),
      apiGet(`/api/swio/circadian?${qCirc.toString()}`),
    ]);

    const s = divesData.summary || {};
    $("df-count").textContent = fmtInt(s.count);
    $("df-mean-d").textContent = s.mean_depth_m != null ? `${fmtNum(s.mean_depth_m, 2)} m` : "—";
    $("df-max-d").textContent = s.max_depth_m != null ? `${fmtNum(s.max_depth_m, 2)} m` : "—";
    $("df-mean-t").textContent = s.mean_duration_s != null ? `${fmtNum(s.mean_duration_s, 0)} s` : "—";
    $("df-max-t").textContent = s.max_duration_s != null ? `${fmtNum(s.max_duration_s, 0)} s` : "—";
    $("df-temp").textContent = s.mean_temp_c != null ? `${fmtNum(s.mean_temp_c, 2)} °C` : "—";

    const items = divesData.items || [];
    state.diveTimelineItems = items;

    renderDiveTimelineChart(items);
    renderCircadianChart(circData);
    renderDiveScatterChart(items);

    if (items.length > 0) {
      await loadSingleDive(items[0].id);
    } else {
      $("dive-svg-container").innerHTML = `<div style="color:#93adc6">Brak nurkowań dla wybranych filtrów.</div>`;
      $("dive-badges").innerHTML = "";
      $("dive-histo-bars").innerHTML = "";
    }
  }

  async function loadSingleDive(diveId) {
    const d = await apiGet(`/api/swio/dive/${diveId}`);
    state.currentDiveId = d.id;
    $("dive-prev-btn").disabled = !d.prev_id;
    $("dive-next-btn").disabled = !d.next_id;
    $("dive-prev-btn").dataset.target = d.prev_id || "";
    $("dive-next-btn").dataset.target = d.next_id || "";

    $("dive-wave-subtitle").textContent = `${d.turtle_name} (${SITE_LABELS[d.location] || d.location}) · Dive ID #${d.dive_id} · ${(d.time_iso || "").slice(0, 19).replace("T", " ")} UTC`;

    renderDiveSvg(d);

    const chips = [
      ["Maks. głębokość", `${fmtNum(d.maxdepth_m, 2)} m`],
      ["Śr. głębokość", `${fmtNum(d.avgdepth_m, 2)} m`],
      ["Czas nurkowania", `${fmtNum(d.tdive_s, 0)} s`],
      ["Temperatura", `${fmtNum(d.temp_c, 2)} °C`],
      ["Pora dnia", d.time_of_day || "—"],
      ["Kategoria", d.maxdepth_cat || "—"],
      ["Bateria", d.batt_v != null ? `${fmtNum(d.batt_v, 3)} V` : "—"],
      ["RSSI / SNR", `${fmtNum(d.rssi, 0)} dBm / ${fmtNum(d.snr, 1)}`],
      ["Przerwa przed", d.tsurf_pre_s != null ? `${fmtNum(d.tsurf_pre_s, 0)} s` : "—"],
      ["Przerwa po", d.tsurf_post_s != null ? `${fmtNum(d.tsurf_post_s, 0)} s` : "—"],
    ];
    $("dive-badges").innerHTML = chips
      .map(([k, v]) => `<div class="metric-chip"><div class="k">${safeHtml(k)}</div><div class="v">${safeHtml(v)}</div></div>`)
      .join("");

    // Histogram
    const histo = Array.isArray(d.dive_deep_histo) ? d.dive_deep_histo : [];
    const totalH = histo.reduce((acc, x) => acc + (Number(x) || 0), 0) || 1;
    const binLabels = ["0–5 m", "5–10 m", "10–15 m", "15–20 m", "20+ m"];
    $("dive-histo-bars").innerHTML = histo
      .map((val, i) => {
        const pct = ((Number(val) || 0) / totalH) * 100;
        return `<div class="histo-row"><span>${binLabels[i] || `Bin ${i}`}</span><div class="histo-track"><div class="histo-fill" style="width:${pct.toFixed(1)}%"></div></div><span>${Math.round(val || 0)} s</span></div>`;
      })
      .join("");
  }

  function renderDiveSvg(d) {
    const profile = (d.profile_m || []).map((v) => (v == null ? null : Number(v)));
    const valid = profile.filter((v) => v != null);
    if (valid.length === 0) {
      $("dive-svg-container").innerHTML = `<div style="color:#93adc6">Brak 20-punktowego profilu głębokości.</div>`;
      return;
    }

    const W = 720, H = 250;
    const padL = 48, padR = 24, padT = 26, padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const tstep = Number(d.profile_tstep_s) || 30;
    const maxD = Math.max(2, Number(d.maxdepth_m) || 0, ...valid) * 1.15;
    const n = profile.length;
    const totalT = (n - 1) * tstep;

    const xOf = (i) => padL + (i / Math.max(1, n - 1)) * plotW;
    const yOf = (depth) => padT + (depth / maxD) * plotH;

    let pathD = "";
    let areaD = "";
    let dots = "";
    let firstX = null, lastX = null;

    profile.forEach((v, i) => {
      if (v == null) return;
      const x = xOf(i);
      const y = yOf(v);
      if (firstX === null) {
        firstX = x;
        pathD += `M ${x.toFixed(1)} ${y.toFixed(1)}`;
        areaD += `M ${x.toFixed(1)} ${padT} L ${x.toFixed(1)} ${y.toFixed(1)}`;
      } else {
        pathD += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
        areaD += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
      }
      lastX = x;
      dots += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.6" fill="#e9b96a" stroke="#091823" stroke-width="1.3"><title>t=${i * tstep}s · ${v.toFixed(2)} m</title></circle>`;
    });
    areaD += ` L ${lastX.toFixed(1)} ${padT} Z`;

    // Horizontal depth gridlines
    const steps = 4;
    let grid = "";
    for (let s = 0; s <= steps; s++) {
      const dv = (maxD * s) / steps;
      const y = yOf(dv);
      grid += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="rgba(244,239,228,0.14)" stroke-dasharray="${s === 0 ? "" : "3,4"}" />`;
      grid += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="rgba(244,239,228,0.72)" font-size="11" font-family="'SF Mono',ui-monospace,monospace">${dv.toFixed(1)} m</text>`;
    }

    // X ticks
    let xTicks = "";
    for (let i = 0; i < n; i += 4) {
      const x = xOf(i);
      xTicks += `<text x="${x.toFixed(1)}" y="${H - 10}" text-anchor="middle" fill="rgba(244,239,228,0.58)" font-size="10.5" font-family="'SF Mono',ui-monospace,monospace">${Math.round(i * tstep)}s</text>`;
    }

    const avgY = d.avgdepth_m != null ? yOf(d.avgdepth_m) : null;
    const avgLine = avgY != null
      ? `<line x1="${padL}" y1="${avgY.toFixed(1)}" x2="${W - padR}" y2="${avgY.toFixed(1)}" stroke="#e9b96a" stroke-width="1.3" stroke-dasharray="6,4" />
         <text x="${W - padR - 4}" y="${(avgY - 4).toFixed(1)}" text-anchor="end" fill="#f4d39b" font-size="10.5" font-family="'SF Mono',ui-monospace,monospace">avg ${Number(d.avgdepth_m).toFixed(2)} m</text>`
      : "";

    const preLbl = d.tsurf_pre_s != null ? `powierzchnia przed: ${Math.round(d.tsurf_pre_s)}s` : "";
    const postLbl = d.tsurf_post_s != null ? `po: ${Math.round(d.tsurf_post_s)}s` : "";

    $("dive-svg-container").innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
        <defs>
          <linearGradient id="oceanFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#8ecae6" stop-opacity="0.34" />
            <stop offset="100%" stop-color="#196d64" stop-opacity="0.10" />
          </linearGradient>
        </defs>
        ${grid}
        <text x="${padL + 6}" y="${padT - 8}" fill="#e9b96a" font-size="10.5" font-family="'SF Mono',ui-monospace,monospace">0 m — powierzchnia wody ${preLbl ? "· " + preLbl : ""} ${postLbl ? "· " + postLbl : ""}</text>
        <path d="${areaD}" fill="url(#oceanFill)" />
        <path d="${pathD}" fill="none" stroke="#8ecae6" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round" />
        ${avgLine}
        ${dots}
        ${xTicks}
        <text x="${W / 2}" y="${H - 2}" text-anchor="middle" fill="rgba(244,239,228,0.5)" font-size="10" font-family="'SF Mono',ui-monospace,monospace"></text>
        <text x="${W - padR}" y="${padT - 8}" text-anchor="end" fill="rgba(244,239,228,0.62)" font-size="10.5" font-family="'SF Mono',ui-monospace,monospace">krok: ${tstep}s · profil ~${Math.round(totalT)}s</text>
      </svg>
    `;
  }

  function renderDiveTimelineChart(items) {
    destroyChart("diveTimeline");
    const labels = items.map((d) => (d.time_iso || "").slice(5, 16).replace("T", " "));
    state.charts.diveTimeline = new Chart($("chart-dive-timeline"), {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Maks. głębokość [m]",
            data: items.map((d) => d.maxdepth_m),
            borderColor: "#196d64",
            backgroundColor: "rgba(25, 109, 100, 0.12)",
            pointRadius: 3.5,
            pointHoverRadius: 6,
            pointBackgroundColor: items.map((d) => TOD_COLORS[d.time_of_day] || "#196d64"),
            fill: "start",
            tension: 0.2,
            yAxisID: "y",
          },
          {
            label: "Temperatura [°C]",
            data: items.map((d) => d.temp_c),
            borderColor: "#c85a32",
            pointRadius: 0,
            borderWidth: 1.6,
            tension: 0.25,
            yAxisID: "y1",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        onClick: (_evt, elements) => {
          if (elements && elements.length > 0) {
            const idx = elements[0].index;
            if (items[idx]) loadSingleDive(items[idx].id);
          }
        },
        plugins: {
          legend: { position: "bottom" },
          tooltip: {
            callbacks: {
              afterLabel: (ctx) => {
                const it = items[ctx.dataIndex];
                return it ? `${it.turtle_name} · ${it.tdive_s}s · ${it.time_of_day}` : "";
              },
            },
          },
        },
        scales: {
          x: { ticks: { maxTicksLimit: 12 } },
          y: {
            reverse: true,
            beginAtZero: true,
            title: { display: true, text: "Głębokość [m] (0 m góra)" },
          },
          y1: {
            position: "right",
            grid: { drawOnChartArea: false },
            title: { display: true, text: "Temp. [°C]" },
          },
        },
      },
    });
  }

  function renderCircadianChart(circData) {
    destroyChart("diveCirc");
    const hourly = circData.hourly || [];
    state.charts.diveCirc = new Chart($("chart-dive-circadian"), {
      type: "bar",
      data: {
        labels: hourly.map((h) => `${String(h.hour_utc).padStart(2, "0")}:00`),
        datasets: [
          {
            label: "Liczba nurkowań",
            data: hourly.map((h) => h.count),
            backgroundColor: "rgba(38, 84, 124, 0.28)",
            borderColor: "rgba(38, 84, 124, 0.78)",
            borderWidth: 1,
            yAxisID: "y",
          },
          {
            label: "Śr. głębokość [m]",
            type: "line",
            data: hourly.map((h) => h.mean_depth),
            borderColor: "#c85a32",
            backgroundColor: "#c85a32",
            tension: 0.35,
            yAxisID: "y1",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          y: { title: { display: true, text: "Nurkowania" } },
          y1: {
            position: "right",
            reverse: true,
            beginAtZero: true,
            grid: { drawOnChartArea: false },
            title: { display: true, text: "Śr. głębokość [m]" },
          },
        },
      },
    });
  }

  function renderDiveScatterChart(items) {
    destroyChart("diveScatter");
    const grouped = {};
    items.forEach((d) => {
      if (d.tdive_s == null || d.maxdepth_m == null) return;
      const k = d.time_of_day || "inne";
      if (!grouped[k]) grouped[k] = [];
      grouped[k].push({ x: d.tdive_s, y: d.maxdepth_m, id: d.id, name: d.turtle_name });
    });
    const datasets = Object.keys(grouped).map((k) => ({
      label: k,
      data: grouped[k],
      backgroundColor: TOD_COLORS[k] || "#94a3b8",
      pointRadius: 3.5,
      pointHoverRadius: 6,
    }));
    state.charts.diveScatter = new Chart($("chart-dive-scatter"), {
      type: "scatter",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        onClick: (_evt, els) => {
          if (els && els.length > 0) {
            const ds = datasets[els[0].datasetIndex];
            const pt = ds.data[els[0].index];
            if (pt && pt.id) loadSingleDive(pt.id);
          }
        },
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { title: { display: true, text: "Czas nurkowania [s]" } },
          y: { reverse: true, beginAtZero: true, title: { display: true, text: "Maks. głębokość [m]" } },
        },
      },
    });
  }

  // -------------------- TAB 3: MEDITERRANEAN HABITAT --------------------
  async function loadHabitatTab() {
    initLeafletMap("med", "med-map", [41.1, 17.5], 6);
    const [tracks, stats] = await Promise.all([
      apiGet("/api/med/tracks?max_points=2500"),
      apiGet("/api/med/habitat-stats"),
    ]);
    state.medTags = tracks.tags || [];
    state.medHabitatStats = stats;

    // Populate tag dropdown
    const sel = $("med-tag");
    sel.innerHTML =
      `<option value="all">Wszystkie żółwie (${state.medTags.length})</option>` +
      state.medTags
        .map((t) => `<option value="${safeHtml(t.tag_id)}">${safeHtml(t.tag_id)} (${fmtInt(t.count)} fixów · ${t.coastal_pct}% coastal)</option>`)
        .join("");

    renderMedStatsTable();
    buildMlSimulator(stats);
    await Promise.all([refreshMedMap(tracks), refreshMedOceanProfile()]);
  }

  async function refreshMedMap(prefetched) {
    const q = new URLSearchParams();
    const tag = $("med-tag").value;
    const season = $("med-season").value;
    const habitat = $("med-habitat").value;
    const incAbs = $("med-show-absence").checked;
    if (tag && tag !== "all") q.set("tag_id", tag);
    if (season && season !== "all") q.set("season", season);
    if (habitat && habitat !== "all") q.set("habitat", habitat);
    if (incAbs) q.set("include_absence", "1");
    q.set("max_points", "2500");

    const data = prefetched || (await apiGet(`/api/med/tracks?${q.toString()}`));
    const map = state.maps.med;
    const layer = state.layers.med;
    layer.clearLayers();

    const colorBy = $("med-color-by").value;
    const showLines = $("med-show-lines").checked;
    const presence = data.presence || [];
    const absence = data.absence || [];

    $("med-map-subtitle").textContent = `Widocznych ${fmtInt(data.returned_presence)} z ${fmtInt(data.total_presence)} fixów presence${incAbs ? ` + ${fmtInt(absence.length)} punktów absence` : ""} — kliknij punkt dla profilu 0–100 m`;

    // Absence cloud underneath
    absence.forEach((a) => {
      L.circleMarker([a.lat, a.lon], {
        radius: 2.5,
        stroke: false,
        fillColor: "#64748b",
        fillOpacity: 0.42,
      })
        .bindPopup(`<strong>Pseudo-absence</strong><br/>Data: ${safeHtml(a.date_iso)}<br/>Głębokość: ${fmtNum(a.depth_m, 1)} m<br/>Temp. 0m: ${fmtNum(a.temp_0m, 2)}°C`)
        .addTo(layer);
    });

    // Numeric color range if needed
    let vmin = 0, vmax = 1;
    const isNumeric = ["temp_0m", "sal_0m", "surf_chl", "curr_0m", "depth_m"].includes(colorBy);
    if (isNumeric) {
      const vals = presence.map((p) => p[colorBy]).filter((v) => v != null);
      if (vals.length) {
        vmin = Math.min(...vals);
        vmax = Math.max(...vals);
      }
    }
    const tagColorMap = {};
    state.medTags.forEach((t, i) => {
      tagColorMap[t.tag_id] = TAG_PALETTE[i % TAG_PALETTE.length];
    });

    // Lines per tag
    if (showLines) {
      const byTag = {};
      presence.forEach((p) => {
        if (!byTag[p.tag_id]) byTag[p.tag_id] = [];
        byTag[p.tag_id].push([p.lat, p.lon]);
      });
      Object.keys(byTag).forEach((t) => {
        L.polyline(byTag[t], {
          color: tagColorMap[t] || "#22d3ee",
          weight: 1.5,
          opacity: 0.45,
        }).addTo(layer);
      });
    }

    const bounds = [];
    presence.forEach((p) => {
      bounds.push([p.lat, p.lon]);
      let col = "#5ec2b7";
      if (colorBy === "habitat") col = p.habitat === "coastal" ? "#5ec2b7" : "#e9b96a";
      else if (colorBy === "tag_id") col = tagColorMap[p.tag_id] || "#5ec2b7";
      else if (isNumeric && p[colorBy] != null) col = colorRamp(p[colorBy], vmin, vmax);

      L.circleMarker([p.lat, p.lon], {
        radius: 3.8,
        stroke: false,
        fillColor: col,
        fillOpacity: 0.85,
      })
        .on("click", async () => {
          const full = await apiGet(`/api/med/observation/${p.id}`);
          state.medSelectedPoint = full;
          $("med-point-inspector").innerHTML = `Wybrano punkt <strong>${safeHtml(full.tag_id)}</strong> (${safeHtml((full.date_iso || "").slice(0, 10))}) · ${safeHtml(full.habitat)} · głęb. dna ${fmtNum(full.depth_m, 1)} m · temp 0m ${fmtNum(full.temp_0m, 2)}°C`;
          renderMedOceanProfileChart();
        })
        .bindPopup(
          `<strong>${safeHtml(p.tag_id)}</strong> (${safeHtml(p.habitat)})<br/>` +
          `Data: ${safeHtml((p.date_iso || "").slice(0, 16))}<br/>` +
          `Sezon: ${safeHtml(SEASON_LABELS[p.season] || p.season)}<br/>` +
          `Głębokość dna: ${fmtNum(p.depth_m, 1)} m<br/>` +
          `Temp 0m: ${fmtNum(p.temp_0m, 2)}°C · Sal: ${fmtNum(p.sal_0m, 2)} PSU<br/>` +
          `Chl: ${fmtNum(p.surf_chl, 3)} · Prądy: ${fmtNum(p.curr_0m, 3)} m/s`
        )
        .addTo(layer);
    });

    if (bounds.length) map.fitBounds(bounds, { padding: [24, 24] });

    // Legend
    if (colorBy === "habitat") {
      $("med-map-legend").innerHTML = `
        <span class="legend-item"><span class="legend-swatch" style="background:#5ec2b7"></span> Coastal (przybrzeżne)</span>
        <span class="legend-item"><span class="legend-swatch" style="background:#e9b96a"></span> Pelagic (pelagiczne)</span>
        ${incAbs ? `<span class="legend-item"><span class="legend-swatch" style="background:#64748b"></span> Absence (tło)</span>` : ""}
      `;
    } else if (colorBy === "tag_id") {
      $("med-map-legend").innerHTML = state.medTags
        .map((t) => `<span class="legend-item"><span class="legend-swatch" style="background:${tagColorMap[t.tag_id]}"></span> ${safeHtml(t.tag_id)}</span>`)
        .join("");
    } else {
      $("med-map-legend").innerHTML = `
        <span class="legend-item">Skala: <strong>${fmtNum(vmin, 2)}</strong></span>
        <span style="display:inline-block;width:140px;height:10px;border-radius:99px;background:linear-gradient(90deg,rgb(14,116,144),rgb(34,211,238),rgb(16,185,129),rgb(245,158,11),rgb(251,113,133));"></span>
        <span class="legend-item"><strong>${fmtNum(vmax, 2)}</strong></span>
      `;
    }
  }

  async function refreshMedOceanProfile() {
    const q = new URLSearchParams();
    if ($("med-tag").value !== "all") q.set("tag_id", $("med-tag").value);
    if ($("med-season").value !== "all") q.set("season", $("med-season").value);
    state.medProfileData = await apiGet(`/api/med/ocean-profile?${q.toString()}`);
    renderMedOceanProfileChart();
  }

  function renderMedOceanProfileChart() {
    if (!state.medProfileData) return;
    const vkey = $("med-prof-var").value;
    const depths = state.medProfileData.depths || [0, 5, 10, 15, 20, 30, 60, 100];
    const g = state.medProfileData.groups || {};

    const toPts = (arr) => depths.map((d, i) => ({ x: arr ? arr[i] : null, y: d })).filter((p) => p.x != null);
    const datasets = [
      {
        label: "Presence (śr.)",
        data: toPts(g.presence && g.presence[vkey] && g.presence[vkey].mean),
        borderColor: "#26547c",
        backgroundColor: "#26547c",
        borderWidth: 2.3,
        tension: 0.25,
      },
      {
        label: "Absence (śr.)",
        data: toPts(g.absence && g.absence[vkey] && g.absence[vkey].mean),
        borderColor: "#7c8c96",
        borderDash: [5, 4],
        borderWidth: 1.8,
        tension: 0.25,
      },
      {
        label: "Coastal (śr.)",
        data: toPts(g.coastal && g.coastal[vkey] && g.coastal[vkey].mean),
        borderColor: "#196d64",
        borderWidth: 1.9,
        tension: 0.25,
      },
      {
        label: "Pelagic (śr.)",
        data: toPts(g.pelagic && g.pelagic[vkey] && g.pelagic[vkey].mean),
        borderColor: "#6d597a",
        borderWidth: 1.9,
        tension: 0.25,
      },
    ];

    if (state.medSelectedPoint && state.medSelectedPoint.profile && state.medSelectedPoint.profile[vkey]) {
      datasets.push({
        label: `Wybrany punkt (${state.medSelectedPoint.tag_id})`,
        data: toPts(state.medSelectedPoint.profile[vkey]),
        borderColor: "#c85a32",
        backgroundColor: "#c85a32",
        borderWidth: 2.5,
        pointRadius: 4,
        tension: 0.2,
      });
    }

    destroyChart("medProfile");
    state.charts.medProfile = new Chart($("chart-med-profile"), {
      type: "line",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        parsing: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { type: "linear", title: { display: true, text: PROF_LABELS[vkey] || vkey } },
          y: {
            type: "linear",
            reverse: true,
            min: 0,
            max: 100,
            title: { display: true, text: "Głębokość [m]" },
          },
        },
      },
    });
  }

  function renderMedStatsTable() {
    if (!state.medHabitatStats) return;
    const isCp = state.medStatMode === "cp";
    $("stat-mode-cp").classList.toggle("active", isCp);
    $("stat-mode-pa").classList.toggle("active", !isCp);
    $("th-grp-a").textContent = isCp ? "Coastal (śr.)" : "Presence (śr.)";
    $("th-grp-b").textContent = isCp ? "Pelagic (śr.)" : "Absence (śr.)";

    const rows = isCp ? state.medHabitatStats.coastal_vs_pelagic : state.medHabitatStats.presence_vs_absence;
    const tbody = $("med-stats-table").querySelector("tbody");
    tbody.innerHTML = (rows || [])
      .map((r) => {
        const absD = Math.abs(r.cohens_d || 0);
        const cls = absD >= 0.8 ? "badge-bad" : absD >= 0.4 ? "badge-warn" : "badge-ok";
        const cp = r.cluster_p;
        const cpCls = cp == null ? "" : cp < 0.05 ? "badge-ok" : "badge-warn";
        const cpTxt = cp != null ? `<span class="badge-tag ${cpCls}" title="N=${r.n_turtles || 0} żółwi, t=${fmtNum(r.cluster_t, 2)}">${fmtP(cp)}</span>` : "—";
        return `<tr>
          <td style="font-family:inherit;color:#10212b;font-weight:600">${safeHtml(r.label)}</td>
          <td>${fmtNum(r.mean_a, 3)}</td>
          <td>${fmtNum(r.mean_b, 3)}</td>
          <td>${fmtNum(r.welch_t, 2)}</td>
          <td><span class="badge-tag ${cls}">${fmtNum(r.cohens_d, 3)}</span></td>
          <td>${fmtP(r.p_value)}</td>
          <td>${cpTxt}</td>
        </tr>`;
      })
      .join("");
  }

  function evalRandomForest(model, vals) {
    const trees = model.trees || [];
    if (!trees.length) return 0.5;
    let sum = 0;
    for (let ti = 0; ti < trees.length; ti++) {
      const tr = trees[ti];
      let node = 0;
      while (tr.f[node] >= 0) {
        node = vals[tr.f[node]] <= tr.t[node] ? tr.l[node] : tr.r[node];
      }
      sum += tr.p[node];
    }
    return sum / trees.length;
  }

  function buildMlSimulator(stats) {
    if (!stats) return;
    const lrModel = stats.logistic_model;
    const rfPres = stats.rf_presence_model;
    const rfHab = stats.rf_habitat_model;
    const baseModel = rfPres || lrModel;
    if (!baseModel) return;

    // Render CV comparison strip
    const cvComp = stats.cv_comparison || {};
    const paLr = cvComp.presence_vs_absence && cvComp.presence_vs_absence.logistic;
    const paRf = cvComp.presence_vs_absence && cvComp.presence_vs_absence.random_forest;
    const cpRf = cvComp.coastal_vs_pelagic && cvComp.coastal_vs_pelagic.random_forest;
    const badges = [];
    if (paLr) {
      badges.push(`<div class="cv-badge warn"><span>LR Pres/Abs · Random 5-fold AUC</span><strong>${paLr.random_cv_auc.toFixed(3)}</strong><span>GroupKFold</span><strong>${paLr.group_cv_auc.toFixed(3)}</strong></div>`);
    }
    if (paRf) {
      badges.push(`<div class="cv-badge warn"><span>RF Pres/Abs · Random 5-fold AUC</span><strong>${paRf.random_cv_auc.toFixed(3)}</strong><span>GroupKFold (LOTO)</span><strong>${paRf.group_cv_auc.toFixed(3)}</strong></div>`);
    }
    if (cpRf) {
      badges.push(`<div class="cv-badge good"><span>RF Coastal/Pelagic · GroupKFold AUC</span><strong>${cpRf.group_cv_auc.toFixed(3)}</strong><span>Acc</span><strong>${(cpRf.group_cv_acc * 100).toFixed(1)}%</strong></div>`);
    }
    if ($("ml-cv-compare")) $("ml-cv-compare").innerHTML = badges.join("");

    const modelSel = $("ml-model-select");
    if (modelSel && !rfPres) {
      modelSel.value = "logistic";
    }

    const slidersEl = $("ml-sliders");
    const feats = baseModel.numeric_features || [];
    const ranges = baseModel.feature_ranges || {};
    let html = feats
      .map((f) => {
        const rg = ranges[f.key];
        const min = rg ? rg.p5 : 0;
        const max = rg ? rg.p95 : 10;
        const med = rg ? rg.median : (min + max) / 2;
        const step = (max - min) / 100 || 0.01;
        return `<label class="slider-row">
          <div class="slider-head"><span>${safeHtml(f.label)}</span><strong id="ml-val-${f.key}">${med.toFixed(2)}</strong></div>
          <input type="range" id="ml-inp-${f.key}" min="${min}" max="${max}" step="${step}" value="${med}" />
        </label>`;
      })
      .join("");
    html += `<label class="slider-row">
      <div class="slider-head"><span>Pora roku (ref: zima)</span><strong id="ml-val-season">Lato</strong></div>
      <select id="ml-inp-season">
        <option value="spring">Wiosna</option>
        <option value="summer" selected>Lato</option>
        <option value="autumn">Jesień</option>
        <option value="winter">Zima</option>
      </select>
    </label>`;
    slidersEl.innerHTML = html;

    const recalc = () => {
      const mode = modelSel ? modelSel.value : "logistic";
      const vals = [];
      const labels = [];
      feats.forEach((f) => {
        const v = Number($(`ml-inp-${f.key}`).value);
        $(`ml-val-${f.key}`).textContent = v.toFixed(v > 10 ? 1 : 3);
        vals.push(v);
        labels.push(f.label.split("[")[0].trim());
      });
      const season = $("ml-inp-season").value;
      $("ml-val-season").textContent = SEASON_LABELS[season] || season;
      vals.push(season === "spring" ? 1 : 0, season === "summer" ? 1 : 0, season === "autumn" ? 1 : 0);
      labels.push("Wiosna", "Lato", "Jesień");

      let prob = 0.5;
      let chartVals = [];
      let chartColors = [];
      let chartLabel = "";

      if ((mode === "rf_presence" && rfPres) || (mode === "rf_habitat" && rfHab)) {
        const m = mode === "rf_presence" ? rfPres : rfHab;
        prob = evalRandomForest(m, vals);
        chartVals = (m.feature_importances || []).map((x) => Number((x * 100).toFixed(2)));
        chartColors = chartVals.map(() => (mode === "rf_habitat" ? "rgba(25,109,100,0.85)" : "rgba(38,84,124,0.85)"));
        chartLabel = "Ważność cechy [%]";
        $("ml-prob-label").textContent = `Szacowane P(${m.positive_label})`;
        $("ml-contrib-title").textContent = "Globalna ważność cech (Random Forest Gini [%])";
        $("ml-model-meta").textContent = `${m.model_type} · Random 5-fold AUC: ${m.cv.random_cv_auc.toFixed(3)} · Leave-One-Turtle-Out AUC: ${m.cv.group_cv_auc.toFixed(3)} (Acc ${(m.cv.group_cv_acc * 100).toFixed(1)}%)`;
      } else if (lrModel) {
        let z = lrModel.intercept;
        for (let j = 0; j < lrModel.weights.length; j++) {
          const zs = (vals[j] - lrModel.means[j]) / lrModel.stds[j];
          const c = lrModel.weights[j] * zs;
          z += c;
          chartVals.push(Number(c.toFixed(4)));
        }
        prob = 1 / (1 + Math.exp(-z));
        chartColors = chartVals.map((c) => (c >= 0 ? "rgba(25,109,100,0.84)" : "rgba(200,90,50,0.84)"));
        chartLabel = "Wkład (w · z)";
        $("ml-prob-label").textContent = "Szacowane P(Presence)";
        $("ml-contrib-title").textContent = "Wkład poszczególnych cech (w · z-score)";
        $("ml-model-meta").textContent = `${lrModel.model_type} · train=${fmtInt(lrModel.train_rows)}, test=${fmtInt(lrModel.test_rows)} · Accuracy: ${(lrModel.test_accuracy * 100).toFixed(1)}% · ROC-AUC: ${lrModel.test_roc_auc.toFixed(4)}`;
      }

      $("ml-prob-value").textContent = `${(prob * 100).toFixed(1)}%`;
      $("ml-prob-bar").style.width = `${(prob * 100).toFixed(1)}%`;

      destroyChart("mlContrib");
      state.charts.mlContrib = new Chart($("chart-ml-contrib"), {
        type: "bar",
        data: {
          labels,
          datasets: [{
            label: chartLabel,
            data: chartVals,
            backgroundColor: chartColors,
            borderRadius: 4,
          }],
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: { x: { title: { display: true, text: chartLabel } } },
        },
      });
    };

    slidersEl.querySelectorAll("input, select").forEach((el) => el.addEventListener("input", recalc));
    if (modelSel) modelSel.addEventListener("change", recalc);
    recalc();
  }

  // -------------------- TAB 4: IOT TELEMETRY & GATEWAYS --------------------
  async function loadTelemetryTab() {
    await ensureSwioTurtles();
    populateTurtleSelect("tel-turtle", "all", true);
    initLeafletMap("tel", "tel-map", [-16.8, 47.0], 5);
    await refreshTelemetry();
  }

  async function refreshTelemetry() {
    const q = new URLSearchParams();
    if ($("tel-loc").value !== "all") q.set("location", $("tel-loc").value);
    if ($("tel-turtle").value !== "all") q.set("turtle", $("tel-turtle").value);
    const data = await apiGet(`/api/swio/telemetry-health?${q.toString()}`);

    // Map
    const map = state.maps.tel;
    const layer = state.layers.tel;
    layer.clearLayers();
    const locFilter = $("tel-loc").value;
    const bounds = [];

    (data.gateways || []).forEach((gw) => {
      if (locFilter !== "all" && gw.network !== locFilter) return;
      if (gw.lat == null || gw.lng == null) return;
      bounds.push([gw.lat, gw.lng]);
      L.marker([gw.lat, gw.lng], {
        icon: L.divIcon({
          className: "",
          html: `<div style="width:12px;height:12px;background:#e09f3e;transform:rotate(45deg);border:1.5px solid #fff8e6;box-shadow:0 1px 4px rgba(0,0,0,0.4);"></div>`,
          iconSize: [12, 12],
          iconAnchor: [6, 6],
        }),
      })
        .bindPopup(`<strong>Bramka: ${safeHtml(gw.name)}</strong><br/>Wyspa: ${safeHtml(SITE_LABELS[gw.network] || gw.network)}<br/>EUI: <code>${safeHtml(gw.eui)}</code><br/>Short ID: ${safeHtml(gw.short_id)}`)
        .addTo(layer);
    });

    state.swioTurtles.forEach((t) => {
      if (locFilter !== "all" && t.location !== locFilter) return;
      if (t.release_lat == null || t.release_lng == null) return;
      bounds.push([t.release_lat, t.release_lng]);
      const col = t.species === "Green" ? "#3ca37c" : "#e07a5f";
      L.circleMarker([t.release_lat, t.release_lng], {
        radius: 5.5,
        color: "#faf6ed",
        weight: 1.5,
        fillColor: col,
        fillOpacity: 0.9,
      })
        .bindPopup(`<strong>${safeHtml(t.name)}</strong> (${safeHtml(t.species)})<br/>Wyspa: ${safeHtml(SITE_LABELS[t.location] || t.location)}<br/>Strata pakietów: ${fmtPct(t.msg_loss_pct)}<br/>Ost. bateria: ${fmtNum(t.last_batt_v, 3)} V`)
        .addTo(layer);
    });
    if (bounds.length) map.fitBounds(bounds, { padding: [28, 28] });

    // Battery decay chart
    const bSeries = data.battery_series || [];
    destroyChart("telBatt");
    const datasets = bSeries.map((s, idx) => ({
      label: s.turtle_name,
      data: (s.points || []).map((p, i) => ({ x: i, y: p.batt_v, t: p.time_iso })),
      borderColor: TAG_PALETTE[idx % TAG_PALETTE.length],
      borderWidth: 1.8,
      pointRadius: 0,
      tension: 0.2,
    }));
    const maxLen = Math.max(10, ...bSeries.map((s) => (s.points || []).length));
    datasets.push({
      label: "Próg awarii 3,60 V",
      data: [{ x: 0, y: 3.6 }, { x: maxLen, y: 3.6 }],
      borderColor: "#c85a32",
      borderDash: [6, 5],
      borderWidth: 1.5,
      pointRadius: 0,
    });
    state.charts.telBatt = new Chart($("chart-tel-batt"), {
      type: "line",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        parsing: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { type: "linear", title: { display: true, text: "Próbki w czasie (znormalizowane)" } },
          y: { min: 3.4, max: 4.3, title: { display: true, text: "Napięcie baterii [V]" } },
        },
      },
    });

    // RF RSSI vs SNR scatter
    const rf = data.rf_samples || [];
    const bySite = {};
    rf.forEach((p) => {
      const k = p.location || "inne";
      if (!bySite[k]) bySite[k] = [];
      bySite[k].push({ x: p.rssi, y: p.snr, name: p.turtle_name });
    });
    destroyChart("telRf");
    state.charts.telRf = new Chart($("chart-tel-rf"), {
      type: "scatter",
      data: {
        datasets: Object.keys(bySite).map((k) => ({
          label: SITE_LABELS[k] || k,
          data: bySite[k],
          backgroundColor: SITE_COLORS[k] || "#94a3b8",
          pointRadius: 3,
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
        scales: {
          x: { title: { display: true, text: "RSSI [dBm]" } },
          y: { title: { display: true, text: "SNR [dB]" } },
        },
      },
    });

    state.telLossRows = data.turtle_loss || [];
    renderTelLossTable();
  }

  function renderTelLossTable() {
    const { col, dir } = state.telSort;
    const rows = [...state.telLossRows].sort((a, b) => {
      const av = a[col], bv = b[col];
      if (av == null && bv == null) return 0;
      if (av == null) return 1;
      if (bv == null) return -1;
      const cmp = typeof av === "string" ? av.localeCompare(bv) : av - bv;
      return dir === "asc" ? cmp : -cmp;
    });
    const tbody = $("tel-loss-table").querySelector("tbody");
    tbody.innerHTML = rows
      .map((r) => {
        const pct = r.msg_loss_pct;
        const cls = pct == null ? "" : pct > 75 ? "badge-bad" : pct > 40 ? "badge-warn" : "badge-ok";
        return `<tr>
          <td style="color:#196d64;font-weight:600">${safeHtml(r.name)}</td>
          <td>${safeHtml(SITE_LABELS[r.location] || r.location)}</td>
          <td>${safeHtml(r.species)}</td>
          <td>${fmtInt(r.msg_count)}</td>
          <td>${fmtInt(r.total_dives_reported)}</td>
          <td>${pct != null ? `<span class="badge-tag ${cls}">${fmtPct(pct)}</span>` : "—"}</td>
          <td>${fmtNum(r.tx_period_days, 1)}</td>
          <td>${fmtNum(r.last_batt_v, 3)}</td>
          <td>${fmtNum(r.avg_msg_period_hrs, 2)}</td>
          <td>${fmtNum(r.failure_freq, 0)}</td>
        </tr>`;
      })
      .join("");
  }

  function zoomTelemetryIsland(island) {
    $("tel-loc").value = island;
    populateTurtleSelect("tel-turtle", island, true);
    refreshTelemetry();
  }

  // -------------------- TAB 5: DATA EXPLORER & EXPORT --------------------
  async function loadExplorerTab() {
    await ensureSwioTurtles();
    if (state.medTags.length === 0) {
      const tr = await apiGet("/api/med/tracks?max_points=100");
      state.medTags = tr.tags || [];
    }
    syncExplorerFilterOptions();
    await refreshExplorerTable();
  }

  function syncExplorerFilterOptions() {
    const ds = $("exp-dataset").value;
    const fa = $("exp-filter-a");
    const fb = $("exp-filter-b");
    if (ds === "swio_dives") {
      $("exp-loc-wrap").style.display = "";
      $("exp-b-wrap").style.display = "";
      $("exp-filter-b-label").textContent = "Osobnik";
      fa.innerHTML = `<option value="all">Wszystkie wyspy</option><option value="aldabra">Aldabra</option><option value="europa">Europa</option><option value="mayotte">Mayotte</option><option value="reunion">Réunion</option>`;
      populateTurtleSelect("exp-filter-b", "all", true);
    } else if (ds === "swio_turtles") {
      $("exp-loc-wrap").style.display = "none";
      $("exp-b-wrap").style.display = "none";
    } else {
      $("exp-loc-wrap").style.display = "";
      $("exp-b-wrap").style.display = "";
      $("exp-filter-b-label").textContent = "Sezon";
      fa.innerHTML = `<option value="all">Presence + Absence</option><option value="presence">Tylko presence</option><option value="absence">Tylko absence</option>`;
      fb.innerHTML = `<option value="all">Wszystkie sezony</option><option value="spring">Wiosna</option><option value="summer">Lato</option><option value="autumn">Jesień</option><option value="winter">Zima</option>`;
    }
  }

  function getExplorerQuery(forExport) {
    const ds = $("exp-dataset").value;
    const q = new URLSearchParams();
    if (forExport) q.set("dataset", ds);
    if (ds === "swio_dives") {
      if ($("exp-filter-a").value !== "all") q.set("location", $("exp-filter-a").value);
      if ($("exp-filter-b").value !== "all") q.set("turtle", $("exp-filter-b").value);
    } else if (ds === "med_observations") {
      if ($("exp-filter-a").value !== "all") q.set("status", $("exp-filter-a").value);
      if ($("exp-filter-b").value !== "all") q.set("season", $("exp-filter-b").value);
    }
    return { ds, q };
  }

  async function refreshExplorerTable() {
    const { ds, q } = getExplorerQuery(false);
    let cols = [], rows = [], total = 0;

    if (ds === "swio_turtles") {
      const data = await apiGet("/api/swio/turtles");
      rows = data.turtles || [];
      total = rows.length;
      cols = ["name", "location", "species", "weight_kg", "length_curv_cm", "dive_rows", "mean_maxdepth_m", "max_maxdepth_m", "msg_loss_pct", "last_batt_v"];
    } else if (ds === "med_observations") {
      q.set("limit", String(state.expLimit));
      q.set("offset", String(state.expOffset));
      const data = await apiGet(`/api/med/observations?${q.toString()}`);
      rows = data.items || [];
      total = data.total || 0;
      cols = ["id", "status", "tag_id", "date_iso", "lat", "lon", "depth_m", "habitat", "season", "temp_0m", "sal_0m", "surf_chl"];
    } else {
      q.set("limit", String(state.expLimit));
      q.set("offset", String(state.expOffset));
      const data = await apiGet(`/api/swio/dives?${q.toString()}`);
      rows = data.items || [];
      total = data.total || 0;
      cols = ["id", "time_iso", "turtle_name", "location", "dive_id", "maxdepth_m", "avgdepth_m", "tdive_s", "temp_c", "batt_v", "rssi", "snr", "time_of_day"];
    }

    state.expTotal = total;
    const page = Math.floor(state.expOffset / state.expLimit) + 1;
    const maxPage = Math.max(1, Math.ceil(total / state.expLimit));
    $("exp-meta").textContent = `Łącznie wierszy: ${fmtInt(total)} · Strona ${page} z ${maxPage} (eksport do 10 000 wierszy)`;
    $("exp-prev").disabled = state.expOffset <= 0;
    $("exp-next").disabled = state.expOffset + state.expLimit >= total;

    const tbl = $("exp-table");
    tbl.querySelector("thead").innerHTML = `<tr>${cols.map((c) => `<th>${safeHtml(c)}</th>`).join("")}</tr>`;
    tbl.querySelector("tbody").innerHTML = rows
      .map((r) => `<tr>${cols.map((c) => `<td>${safeHtml(r[c] == null ? "—" : r[c])}</td>`).join("")}</tr>`)
      .join("");
  }

  function triggerExport(fmt) {
    const { ds, q } = getExplorerQuery(true);
    if (window.PROJECT_OCEAN_STATIC_API && window.PROJECT_OCEAN_STATIC_API.exportData) {
      window.PROJECT_OCEAN_STATIC_API.exportData(ds, q, fmt);
      return;
    }
    q.set("format", fmt);
    window.location.href = `/api/export?${q.toString()}`;
  }

  // -------------------- EVENT BINDINGS --------------------
  function bindEvents() {
    document.querySelectorAll(".area-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchArea(btn.dataset.area));
    });
    document.querySelectorAll(".portal-card").forEach((btn) => {
      btn.addEventListener("click", () => {
        switchArea(btn.dataset.storyArea);
        const target = $("main-content");
        if (target && target.scrollIntoView) {
          target.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
    });
    const heroBtn = $("hero-whale-play");
    const heroAudio = $("hero-whale-audio");
    if (heroBtn && heroAudio) {
      heroBtn.addEventListener("click", () => {
        if (!heroAudio.getAttribute("src")) {
          heroAudio.setAttribute("src", resolveAudioUrl("triton_humpback"));
        }
        if (heroAudio.paused) {
          heroAudio.play().catch(() => {});
          heroBtn.classList.add("playing");
          $("hero-whale-icon").textContent = "❚❚";
          $("hero-whale-label").textContent = "Odtwarzanie pieśni…";
        } else {
          heroAudio.pause();
          heroBtn.classList.remove("playing");
          $("hero-whale-icon").textContent = "▶";
          $("hero-whale-label").textContent = "Posłuchaj humbaka";
        }
      });
      heroAudio.addEventListener("ended", () => {
        heroBtn.classList.remove("playing");
        $("hero-whale-icon").textContent = "▶";
        $("hero-whale-label").textContent = "Posłuchaj humbaka";
      });
    }
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    // Overview map toggle
    $("ov-region-swio").addEventListener("click", () => renderOverviewMap("swio"));
    $("ov-region-med").addEventListener("click", () => renderOverviewMap("med"));

    // Dive profiler filters
    $("dive-loc").addEventListener("change", () => {
      populateTurtleSelect("dive-turtle", $("dive-loc").value, true);
      refreshDivesView("time_asc");
    });
    ["dive-turtle", "dive-tod", "dive-cat"].forEach((id) => {
      $(id).addEventListener("change", () => refreshDivesView());
    });
    document.querySelectorAll("[data-jump]").forEach((btn) => {
      btn.addEventListener("click", () => refreshDivesView(btn.dataset.jump));
    });
    $("dive-prev-btn").addEventListener("click", () => {
      const id = $("dive-prev-btn").dataset.target;
      if (id) loadSingleDive(id);
    });
    $("dive-next-btn").addEventListener("click", () => {
      const id = $("dive-next-btn").dataset.target;
      if (id) loadSingleDive(id);
    });

    // Habitat filters
    ["med-tag", "med-season", "med-habitat", "med-color-by", "med-show-lines", "med-show-absence"].forEach((id) => {
      $(id).addEventListener("change", () => {
        refreshMedMap();
        if (id === "med-tag" || id === "med-season") refreshMedOceanProfile();
      });
    });
    $("med-prof-var").addEventListener("change", () => renderMedOceanProfileChart());
    $("stat-mode-cp").addEventListener("click", () => {
      state.medStatMode = "cp";
      renderMedStatsTable();
    });
    $("stat-mode-pa").addEventListener("click", () => {
      state.medStatMode = "pa";
      renderMedStatsTable();
    });

    // Telemetry filters
    $("tel-loc").addEventListener("change", () => {
      populateTurtleSelect("tel-turtle", $("tel-loc").value, true);
      refreshTelemetry();
    });
    $("tel-turtle").addEventListener("change", () => refreshTelemetry());
    document.querySelectorAll("[data-zoom-island]").forEach((b) => {
      b.addEventListener("click", () => zoomTelemetryIsland(b.dataset.zoomIsland));
    });
    document.querySelectorAll("#tel-loss-table th[data-col]").forEach((th) => {
      th.addEventListener("click", () => {
        const c = th.dataset.col;
        if (state.telSort.col === c) {
          state.telSort.dir = state.telSort.dir === "asc" ? "desc" : "asc";
        } else {
          state.telSort.col = c;
          state.telSort.dir = "desc";
        }
        renderTelLossTable();
      });
    });

    // Explorer
    $("exp-dataset").addEventListener("change", () => {
      state.expOffset = 0;
      syncExplorerFilterOptions();
      refreshExplorerTable();
    });
    $("exp-filter-a").addEventListener("change", () => {
      state.expOffset = 0;
      if ($("exp-dataset").value === "swio_dives") {
        populateTurtleSelect("exp-filter-b", $("exp-filter-a").value, true);
      }
      refreshExplorerTable();
    });
    $("exp-filter-b").addEventListener("change", () => {
      state.expOffset = 0;
      refreshExplorerTable();
    });
    $("exp-prev").addEventListener("click", () => {
      state.expOffset = Math.max(0, state.expOffset - state.expLimit);
      refreshExplorerTable();
    });
    $("exp-next").addEventListener("click", () => {
      state.expOffset += state.expLimit;
      refreshExplorerTable();
    });
    $("exp-dl-csv").addEventListener("click", () => triggerExport("csv"));
    $("exp-dl-json").addEventListener("click", () => triggerExport("json"));

    bindTermPopovers();
  }

  function bindTermPopovers() {
    let pop = document.getElementById("term-popover");
    if (!pop) {
      pop = document.createElement("div");
      pop.id = "term-popover";
      pop.className = "term-popover";
      pop.setAttribute("role", "tooltip");
      pop.hidden = true;
      document.body.appendChild(pop);
    }

    let activeEl = null;

    const showTip = (el) => {
      const text = el && el.getAttribute("data-tip");
      if (!text) return;
      activeEl = el;
      pop.textContent = text;
      pop.hidden = false;
      const r = el.getBoundingClientRect();
      const pr = pop.getBoundingClientRect();
      const vw = window.innerWidth || document.documentElement.clientWidth || 1024;
      const vh = window.innerHeight || document.documentElement.clientHeight || 768;
      let top = r.top - pr.height - 8;
      if (top < 10) top = Math.min(vh - pr.height - 10, r.bottom + 8);
      let left = r.left + r.width / 2 - pr.width / 2;
      left = Math.max(10, Math.min(vw - pr.width - 10, left));
      pop.style.top = `${Math.round(top)}px`;
      pop.style.left = `${Math.round(left)}px`;
    };

    const hideTip = () => {
      activeEl = null;
      pop.hidden = true;
    };

    document.addEventListener("mouseover", (e) => {
      const term = e.target.closest && e.target.closest(".term[data-tip]");
      if (term) showTip(term);
    });
    document.addEventListener("mouseout", (e) => {
      const term = e.target.closest && e.target.closest(".term[data-tip]");
      if (term && term === activeEl) hideTip();
    });
    document.addEventListener("focusin", (e) => {
      const term = e.target.closest && e.target.closest(".term[data-tip]");
      if (term) showTip(term);
    });
    document.addEventListener("focusout", (e) => {
      const term = e.target.closest && e.target.closest(".term[data-tip]");
      if (term && term === activeEl) hideTip();
    });
    document.addEventListener("click", (e) => {
      const term = e.target.closest && e.target.closest(".term[data-tip]");
      if (term) {
        if (activeEl === term && !pop.hidden) hideTip();
        else showTip(term);
      } else if (!pop.hidden) {
        hideTip();
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") hideTip();
    });
    window.addEventListener("scroll", hideTip, { passive: true });
  }

  // Expose shared utilities for area modules (ceti.js, bioacoustics.js, robotics.js)
  window.ProjectOceanModules = window.ProjectOceanModules || {};
  window.ProjectOcean = {
    $,
    apiGet,
    resolveAudioUrl,
    setStatus,
    createOfflineOceanGridLayer,
    addOfflineBasemap,
    colorRamp,
    fmtInt,
    fmtNum,
    fmtPct,
    safeHtml,
    switchArea,
  };

  document.addEventListener("DOMContentLoaded", () => {
    bindEvents();
    ensureTabLoaded("overview");
  });
})();
