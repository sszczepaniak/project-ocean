/* Project Ocean - Client-side static data adapter for GitHub Pages */
(() => {
  "use strict";

  const DATA_ROOT = "./static-data";
  const cache = new Map();

  async function fetchJson(relPath) {
    if (cache.has(relPath)) return cache.get(relPath);
    const promise = fetch(`${DATA_ROOT}/${relPath}`).then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${DATA_ROOT}/${relPath}`);
      return res.json();
    });
    cache.set(relPath, promise);
    return promise;
  }

  function parseUrl(rawUrl) {
    const idx = rawUrl.indexOf("?");
    const path = idx >= 0 ? rawUrl.slice(0, idx) : rawUrl;
    const params = new URLSearchParams(idx >= 0 ? rawUrl.slice(idx + 1) : "");
    return { path, params };
  }

  function avg(arr) {
    const valid = arr.filter((v) => v != null && !isNaN(v));
    if (!valid.length) return null;
    return valid.reduce((a, b) => a + Number(b), 0) / valid.length;
  }

  function maxOf(arr) {
    const valid = arr.filter((v) => v != null && !isNaN(v)).map(Number);
    return valid.length ? Math.max(...valid) : null;
  }

  function round(v, d = 2) {
    return v == null || isNaN(v) ? null : Number(Number(v).toFixed(d));
  }

  function safeMeshFile(id) {
    return String(id || "").replace(/[^a-zA-Z0-9._-]+/g, "_") + ".json";
  }

  function filterSwioDives(all, params) {
    const turtle = (params.get("turtle") || "").trim();
    const loc = (params.get("location") || "").trim().toLowerCase();
    const tod = (params.get("time_of_day") || "").trim().toLowerCase();
    const cat = (params.get("maxdepth_cat") || "").trim().toLowerCase();
    const minD = params.get("min_depth") ? Number(params.get("min_depth")) : null;
    const maxD = params.get("max_depth") ? Number(params.get("max_depth")) : null;

    return all.filter((d) => {
      if (turtle && turtle.toLowerCase() !== "all" && d.turtle_name !== turtle) return false;
      if (loc && loc !== "all" && String(d.location || "").toLowerCase() !== loc) return false;
      if (tod && tod !== "all" && String(d.time_of_day || "").toLowerCase() !== tod) return false;
      if (cat && cat !== "all" && String(d.maxdepth_cat || "").toLowerCase() !== cat) return false;
      if (minD != null && !isNaN(minD) && (d.maxdepth_m == null || d.maxdepth_m < minD)) return false;
      if (maxD != null && !isNaN(maxD) && (d.maxdepth_m == null || d.maxdepth_m > maxD)) return false;
      return true;
    });
  }

  function sortSwioDives(rows, sortKey) {
    const out = rows.slice();
    if (sortKey === "depth_desc") {
      out.sort((a, b) => (b.maxdepth_m || 0) - (a.maxdepth_m || 0) || String(a.time_iso).localeCompare(String(b.time_iso)));
    } else if (sortKey === "duration_desc") {
      out.sort((a, b) => (b.tdive_s || 0) - (a.tdive_s || 0) || String(a.time_iso).localeCompare(String(b.time_iso)));
    } else if (sortKey === "variability_desc") {
      out.sort((a, b) => (b.dive_variability || 0) - (a.dive_variability || 0) || String(a.time_iso).localeCompare(String(b.time_iso)));
    } else if (sortKey === "time_desc") {
      out.sort((a, b) => String(b.time_iso).localeCompare(String(a.time_iso)));
    } else {
      out.sort((a, b) => String(a.time_iso).localeCompare(String(b.time_iso)));
    }
    return out;
  }

  function filterMedRows(rows, params, defaultStatus) {
    const status = (params.get("status") || defaultStatus || "").trim().toLowerCase();
    const tagId = (params.get("tag_id") || "").trim();
    const season = (params.get("season") || "").trim().toLowerCase();
    const habitat = (params.get("habitat") || "").trim().toLowerCase();
    return rows.filter((r) => {
      if (status && status !== "all" && r.status !== status) return false;
      if (tagId && tagId.toLowerCase() !== "all" && r.tag_id !== tagId) return false;
      if (season && season !== "all" && String(r.season || "").toLowerCase() !== season) return false;
      if (habitat && habitat !== "all" && String(r.habitat || "").toLowerCase() !== habitat) return false;
      return true;
    });
  }

  function computeDiveSummary(rows) {
    const binMap = new Map();
    rows.forEach((d) => {
      if (d.maxdepth_m == null) return;
      const b = Math.floor(d.maxdepth_m / 2.0) * 2;
      if (b <= 28) binMap.set(b, (binMap.get(b) || 0) + 1);
    });
    const depth_hist = Array.from(binMap.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([bin_start, count]) => ({ bin_start, count }));
    return {
      count: rows.length,
      mean_depth_m: round(avg(rows.map((d) => d.maxdepth_m)), 2),
      max_depth_m: round(maxOf(rows.map((d) => d.maxdepth_m)), 2),
      mean_duration_s: round(avg(rows.map((d) => d.tdive_s)), 1),
      max_duration_s: round(maxOf(rows.map((d) => d.tdive_s)), 1),
      mean_temp_c: round(avg(rows.map((d) => d.temp_c)), 2),
      depth_hist,
    };
  }

  function computeCircadianFromDives(rows) {
    const hourly = Array.from({ length: 24 }, (_, h) => ({
      hour_utc: h,
      depths: [],
      durs: [],
      temps: [],
      count: 0,
    }));
    const todOrder = ["dawn", "morning", "afternoon", "dusk", "night"];
    const todMap = new Map();
    rows.forEach((d) => {
      const h = d.hour_utc;
      if (h != null && h >= 0 && h < 24) {
        hourly[h].count += 1;
        if (d.maxdepth_m != null) hourly[h].depths.push(d.maxdepth_m);
        if (d.tdive_s != null) hourly[h].durs.push(d.tdive_s);
        if (d.temp_c != null) hourly[h].temps.push(d.temp_c);
      }
      if (d.time_of_day) {
        if (!todMap.has(d.time_of_day)) {
          todMap.set(d.time_of_day, { time_of_day: d.time_of_day, count: 0, depths: [], durs: [], temps: [] });
        }
        const entry = todMap.get(d.time_of_day);
        entry.count += 1;
        if (d.maxdepth_m != null) entry.depths.push(d.maxdepth_m);
        if (d.tdive_s != null) entry.durs.push(d.tdive_s);
        if (d.temp_c != null) entry.temps.push(d.temp_c);
      }
    });
    return {
      hourly: hourly.map((b) => ({
        hour_utc: b.hour_utc,
        count: b.count,
        mean_depth: round(avg(b.depths), 2) || 0,
        mean_duration: round(avg(b.durs), 1) || 0,
        mean_temp: round(avg(b.temps), 2),
      })),
      time_of_day: todOrder
        .filter((k) => todMap.has(k))
        .map((k) => {
          const e = todMap.get(k);
          return {
            time_of_day: e.time_of_day,
            count: e.count,
            mean_depth: round(avg(e.depths), 2) || 0,
            mean_duration: round(avg(e.durs), 1) || 0,
            mean_temp: round(avg(e.temps), 2),
          };
        }),
    };
  }

  function downloadBlob(content, mime, filename) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function toCsv(rows) {
    if (!rows.length) return "";
    const keys = Object.keys(rows[0]).filter((k) => k !== "profile" && k !== "profile_m" && k !== "dive_deep_histo");
    const esc = (v) => {
      if (v == null) return "";
      const s = String(v);
      return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    return [keys.join(","), ...rows.map((r) => keys.map((k) => esc(r[k])).join(","))].join("\n");
  }

  async function get(rawUrl) {
    const { path, params } = parseUrl(rawUrl);

    if (path === "/api/overview") return fetchJson("overview.json");
    if (path === "/api/swio/turtles") return fetchJson("swio_turtles.json");

    if (path === "/api/swio/dives") {
      const bundle = await fetchJson("swio_dives_bundle.json");
      const filtered = sortSwioDives(filterSwioDives(bundle.dives || [], params), params.get("sort") || "time_asc");
      const limit = Math.max(1, Math.min(1500, Number(params.get("limit") || 300)));
      const offset = Math.max(0, Number(params.get("offset") || 0));
      const items = filtered.slice(offset, offset + limit).map((d) => {
        const copy = Object.assign({}, d);
        delete copy.profile_m;
        delete copy.dive_deep_histo;
        return copy;
      });
      return {
        total: filtered.length,
        limit,
        offset,
        items,
        summary: computeDiveSummary(filtered),
      };
    }

    const mDive = path.match(/^\/api\/swio\/dive\/(\d+)$/);
    if (mDive) {
      const id = Number(mDive[1]);
      const bundle = await fetchJson("swio_dives_bundle.json");
      const all = bundle.dives || [];
      const row = all.find((d) => d.id === id);
      if (!row) throw new Error(`Dive not found: ${id}`);
      const same = all
        .filter((d) => d.turtle_name === row.turtle_name)
        .sort((a, b) => String(a.time_iso).localeCompare(String(b.time_iso)) || a.id - b.id);
      const pos = same.findIndex((d) => d.id === id);
      return Object.assign({}, row, {
        prev_id: pos > 0 ? same[pos - 1].id : null,
        next_id: pos >= 0 && pos + 1 < same.length ? same[pos + 1].id : null,
      });
    }

    if (path === "/api/swio/circadian") {
      const turtle = (params.get("turtle") || "").trim();
      const loc = (params.get("location") || "").trim().toLowerCase() || "all";
      if (turtle && turtle.toLowerCase() !== "all") {
        const bundle = await fetchJson("swio_dives_bundle.json");
        return computeCircadianFromDives(filterSwioDives(bundle.dives || [], params));
      }
      const circ = await fetchJson("swio_circadian.json");
      return circ[loc] || circ.all;
    }

    if (path === "/api/swio/telemetry-health") {
      const data = await fetchJson("swio_telemetry_health.json");
      const loc = (params.get("location") || "").trim().toLowerCase();
      const turtle = (params.get("turtle") || "").trim();
      const hasLoc = loc && loc !== "all";
      const hasTurtle = turtle && turtle.toLowerCase() !== "all";
      if (!hasLoc && !hasTurtle) return data;

      const tLoss = (data.turtle_loss || []).filter((r) => {
        if (hasLoc && r.location !== loc) return false;
        if (hasTurtle && r.name !== turtle) return false;
        return true;
      });
      const allowedNames = new Set(tLoss.map((r) => r.name));
      return {
        battery_series: (data.battery_series || []).filter((s) => allowedNames.has(s.turtle_name)),
        rf_samples: (data.rf_samples || []).filter((p) => {
          if (hasLoc && p.location !== loc) return false;
          if (hasTurtle && p.turtle_name !== turtle) return false;
          return true;
        }),
        gateway_counts: (data.gateway_counts || []).filter((g) => !hasLoc || g.location === loc),
        turtle_loss: tLoss,
        sites: data.sites || [],
        gateways: data.gateways || [],
      };
    }

    if (path === "/api/med/tracks") {
      const data = await fetchJson("med_tracks.json");
      const tagId = (params.get("tag_id") || "").trim();
      const season = (params.get("season") || "").trim().toLowerCase();
      const habitat = (params.get("habitat") || "").trim().toLowerCase();
      const incAbs = params.get("include_absence") === "1";

      const presence = (data.presence || []).filter((p) => {
        if (tagId && tagId.toLowerCase() !== "all" && p.tag_id !== tagId) return false;
        if (season && season !== "all" && p.season !== season) return false;
        if (habitat && habitat !== "all" && p.habitat !== habitat) return false;
        return true;
      });
      const absence = incAbs
        ? (data.absence || []).filter((a) => !season || season === "all" || a.season === season)
        : [];
      return {
        total_presence: presence.length,
        returned_presence: presence.length,
        presence,
        absence,
        tags: data.tags || [],
      };
    }

    const mMed = path.match(/^\/api\/med\/observation\/(\d+)$/);
    if (mMed) {
      const id = Number(mMed[1]);
      const data = await fetchJson("med_tracks.json");
      const found = (data.presence || []).find((p) => p.id === id) || (data.absence || []).find((a) => a.id === id);
      if (!found) throw new Error(`Observation not found: ${id}`);
      return Object.assign({}, found, { depths: [0, 5, 10, 15, 20, 30, 60, 100] });
    }

    if (path === "/api/med/ocean-profile") {
      const season = (params.get("season") || "").trim().toLowerCase() || "all";
      const data = await fetchJson("med_ocean_profile.json");
      return data[season] || data.all;
    }

    if (path === "/api/med/habitat-stats") return fetchJson("med_habitat_stats.json");

    if (path === "/api/med/observations") {
      const data = await fetchJson("med_tracks.json");
      const all = [
        ...(data.presence || []).map((p) => Object.assign({ status: "presence" }, p)),
        ...(data.absence || []).map((a) => Object.assign({ status: "absence", tag_id: "", habitat: "" }, a)),
      ];
      const filtered = filterMedRows(all, params, null);
      const limit = Math.max(1, Math.min(500, Number(params.get("limit") || 100)));
      const offset = Math.max(0, Number(params.get("offset") || 0));
      return {
        total: filtered.length,
        limit,
        offset,
        items: filtered.slice(offset, offset + limit).map((r) => {
          const c = Object.assign({}, r);
          delete c.profile;
          return c;
        }),
      };
    }

    // Project CETI
    if (path === "/api/ceti/overview") return fetchJson("ceti_overview.json");
    if (path === "/api/ceti/codas") {
      const data = await fetchJson("ceti_codas.json");
      const whale = (params.get("whale") || "").trim();
      const codatype = (params.get("codatype") || "").trim();
      const handv = (params.get("handv") || "").trim();
      const autov = (params.get("autov") || "").trim();
      const sort = (params.get("sort") || "codanum_asc").trim();
      const limit = Math.max(1, Math.min(500, Number(params.get("limit") || 50)));
      const offset = Math.max(0, Number(params.get("offset") || 0));

      let rows = (data.items || []).filter((r) => {
        if (whale && whale.toLowerCase() !== "all" && r.whale !== whale) return false;
        if (codatype && codatype.toLowerCase() !== "all" && r.codatype !== codatype) return false;
        if (handv && handv.toLowerCase() !== "all" && r.handv !== handv) return false;
        if (autov && autov.toLowerCase() !== "all" && r.autovbycoda !== autov) return false;
        return true;
      });
      if (sort === "duration_desc") rows.sort((a, b) => (b.duration_s || 0) - (a.duration_s || 0));
      else if (sort === "mismatch_desc") rows.sort((a, b) => (b.mismatch_pct || 0) - (a.mismatch_pct || 0));
      else rows.sort((a, b) => (a.codanum || 0) - (b.codanum || 0));

      return {
        total: rows.length,
        limit,
        offset,
        summary: {
          mean_duration_s: round(avg(rows.map((r) => r.duration_s)), 3),
          mean_mismatch_pct: round(avg(rows.map((r) => r.mismatch_pct)), 2),
        },
        items: rows.slice(offset, offset + limit),
      };
    }
    if (path === "/api/ceti/coarticulation") {
      const data = await fetchJson("ceti_coarticulation.json");
      const whale = (params.get("whale") || "").trim();
      const coart = (params.get("coart") || "").trim();
      const limit = Math.max(1, Math.min(2000, Number(params.get("limit") || 1200)));
      const rows = (data.items || []).filter((r) => {
        if (whale && whale.toLowerCase() !== "all" && r.whale !== whale) return false;
        if (coart && coart.toLowerCase() !== "all" && r.coart !== coart) return false;
        return true;
      });
      const counts = {};
      rows.forEach((r) => {
        counts[r.coart] = (counts[r.coart] || 0) + 1;
      });
      return {
        total: rows.length,
        counts_by_coart: counts,
        mean_delta_sec_by_coart: data.mean_delta_sec_by_coart || {},
        items: rows.slice(0, limit),
      };
    }

    // Bioacoustics PAM
    if (path === "/api/bioacoustics/overview") return fetchJson("bio_overview.json");
    if (path === "/api/bioacoustics/wav-analysis") {
      const id = (params.get("id") || "").trim();
      return fetchJson(`wav/${encodeURIComponent(id)}.json`);
    }
    if (path === "/api/bioacoustics/detections") {
      const dataset = (params.get("dataset") || "").trim();
      const minScore = Number(params.get("min_score") || 0);
      const limit = Math.max(1, Math.min(500, Number(params.get("limit") || 250)));
      const all = await fetchJson("bio_detections.json");
      const entry = all[dataset];
      if (!entry) throw new Error(`Detection dataset not found: ${dataset}`);
      const filtered = (entry.items || []).filter((it) => Number(it.score || 0) >= minScore);
      return {
        id: entry.id,
        framework: entry.framework,
        title: entry.title,
        total_rows: entry.total_rows,
        filtered_rows: filtered.length,
        summary: {
          mean_score: round(avg(filtered.map((it) => it.score)), 3) || 0,
        },
        items: filtered.slice(0, limit),
      };
    }
    if (path === "/api/bioacoustics/pgdf") {
      const id = (params.get("id") || "").trim();
      const all = await fetchJson("bio_pgdf.json");
      if (!all[id]) throw new Error(`PGDF not found: ${id}`);
      return all[id];
    }

    // Marine Robotics
    if (path === "/api/robotics/overview") return fetchJson("robotics_overview.json");
    if (path === "/api/robotics/mesh") {
      const id = (params.get("id") || "").trim();
      return fetchJson(`meshes/${safeMeshFile(id)}`);
    }

    throw new Error(`Unsupported static API endpoint: ${path}`);
  }

  function audioUrl(wavId) {
    if (!wavId) return "";
    return `${DATA_ROOT}/audio/${encodeURIComponent(wavId)}.wav`;
  }

  async function exportData(dataset, queryParams, fmt) {
    let rows = [];
    if (dataset === "swio_turtles") {
      const d = await fetchJson("swio_turtles.json");
      rows = d.turtles || [];
    } else if (dataset === "med_observations") {
      const d = await fetchJson("med_tracks.json");
      const all = [
        ...(d.presence || []).map((p) => Object.assign({ status: "presence" }, p)),
        ...(d.absence || []).map((a) => Object.assign({ status: "absence", tag_id: "", habitat: "" }, a)),
      ];
      rows = filterMedRows(all, queryParams, null).map((r) => {
        const c = Object.assign({}, r);
        delete c.profile;
        return c;
      });
    } else {
      const d = await fetchJson("swio_dives_bundle.json");
      rows = filterSwioDives(d.dives || [], queryParams).map((r) => {
        const c = Object.assign({}, r);
        delete c.profile_m;
        delete c.dive_deep_histo;
        return c;
      });
    }
    if (fmt === "json") {
      downloadBlob(JSON.stringify(rows, null, 2), "application/json;charset=utf-8", `${dataset}.json`);
    } else {
      downloadBlob(toCsv(rows), "text/csv;charset=utf-8", `${dataset}.csv`);
    }
  }

  window.PROJECT_OCEAN_STATIC_API = {
    get,
    audioUrl,
    exportData,
  };
})();
