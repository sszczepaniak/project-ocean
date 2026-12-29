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
      const tagId = (params.get("tag_id") || "").trim();
      const baseData = await fetchJson("med_ocean_profile.json");
      const base = baseData[season] || baseData.all;
      if (!tagId || tagId.toLowerCase() === "all") return base;

      const tracks = await fetchJson("med_tracks.json");
      const depths = [0, 5, 10, 15, 20, 30, 60, 100];
      const pkeys = ["temp", "sal", "curr", "chl", "pp", "nitrate", "density"];
      const groups = { presence: [], coastal: [], pelagic: [] };
      (tracks.presence || []).forEach((r) => {
        if (r.tag_id !== tagId) return;
        if (season !== "all" && r.season !== season) return;
        if (!r.profile) return;
        groups.presence.push(r.profile);
        if (r.habitat === "coastal") groups.coastal.push(r.profile);
        else if (r.habitat === "pelagic") groups.pelagic.push(r.profile);
      });
      const qVal = (sorted, q) => {
        if (!sorted.length) return null;
        const pos = (sorted.length - 1) * q;
        const lo = Math.floor(pos);
        const hi = Math.ceil(pos);
        return lo === hi ? round(sorted[lo], 4) : round(sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo), 4);
      };
      const outGroups = { absence: base.groups.absence };
      ["presence", "coastal", "pelagic"].forEach((gn) => {
        const gdata = {};
        pkeys.forEach((pk) => {
          const means = [], p25s = [], p75s = [];
          for (let di = 0; di < depths.length; di++) {
            const vals = groups[gn]
              .map((p) => (p[pk] ? p[pk][di] : null))
              .filter((v) => v != null && !isNaN(v))
              .sort((a, b) => a - b);
            means.push(vals.length ? round(avg(vals), 4) : null);
            p25s.push(qVal(vals, 0.25));
            p75s.push(qVal(vals, 0.75));
          }
          gdata[pk] = { mean: means, p25: p25s, p75: p75s };
        });
        outGroups[gn] = gdata;
      });
      return {
        depths,
        counts: {
          presence: groups.presence.length,
          coastal: groups.coastal.length,
          pelagic: groups.pelagic.length,
          absence: (base.counts && base.counts.absence) || 0,
        },
        groups: outGroups,
      };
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
      const offsetS = Math.max(0, Number(params.get("offset_s") || 0));
      const windowS = Math.max(0.5, Math.min(30, Number(params.get("window_s") || 12)));
      const nfftRaw = Number(params.get("nfft") || 256);
      const nfft = nfftRaw === 512 || nfftRaw === 1024 ? nfftRaw : 256;
      if (Math.abs(offsetS) < 1e-6 && Math.abs(windowS - 12) < 1e-6 && nfft === 256) {
        return fetchJson(`wav/${encodeURIComponent(id)}.json`);
      }
      return computeDynamicWavAnalysis(id, offsetS, windowS, nfft);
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

  // -------------------- CLIENT-SIDE WAV DECODER & FFT/STFT --------------------
  const wavBufCache = new Map();
  const fftTables = new Map();

  function getFftTable(nfft) {
    if (fftTables.has(nfft)) return fftTables.get(nfft);
    const bits = Math.round(Math.log2(nfft));
    const hann = new Float64Array(nfft);
    const bitrev = new Uint16Array(nfft);
    for (let i = 0; i < nfft; i++) {
      hann[i] = 0.5 * (1.0 - Math.cos((2.0 * Math.PI * i) / (nfft - 1)));
      let rev = 0, x = i;
      for (let b = 0; b < bits; b++) {
        rev = (rev << 1) | (x & 1);
        x >>= 1;
      }
      bitrev[i] = rev;
    }
    const tbl = { hann, bitrev };
    fftTables.set(nfft, tbl);
    return tbl;
  }

  function fftMag(realBuf, nfft) {
    const { bitrev } = getFftTable(nfft);
    const re = new Float64Array(nfft);
    const im = new Float64Array(nfft);
    for (let i = 0; i < nfft; i++) re[i] = realBuf[bitrev[i]];
    for (let size = 2; size <= nfft; size <<= 1) {
      const half = size >> 1;
      const stepAng = (-2.0 * Math.PI) / size;
      const wStepRe = Math.cos(stepAng);
      const wStepIm = Math.sin(stepAng);
      for (let start = 0; start < nfft; start += size) {
        let wRe = 1.0, wIm = 0.0;
        for (let k = 0; k < half; k++) {
          const i1 = start + k;
          const i2 = i1 + half;
          const tRe = wRe * re[i2] - wIm * im[i2];
          const tIm = wRe * im[i2] + wIm * re[i2];
          re[i2] = re[i1] - tRe;
          im[i2] = im[i1] - tIm;
          re[i1] += tRe;
          im[i1] += tIm;
          const nextRe = wRe * wStepRe - wIm * wStepIm;
          wIm = wRe * wStepIm + wIm * wStepRe;
          wRe = nextRe;
        }
      }
    }
    const halfN = nfft >> 1;
    const scale = nfft * 0.5;
    const mags = new Float64Array(halfN);
    for (let k = 0; k < halfN; k++) mags[k] = Math.hypot(re[k], im[k]) / scale;
    return mags;
  }

  function decodeWavRiff(arrayBuffer) {
    const dv = new DataView(arrayBuffer);
    const readStr = (off, len) => {
      let s = "";
      for (let i = 0; i < len; i++) s += String.fromCharCode(dv.getUint8(off + i));
      return s;
    };
    if (dv.byteLength < 44 || readStr(0, 4) !== "RIFF" || readStr(8, 4) !== "WAVE") {
      throw new Error("Nieprawidłowy format WAV (brak nagłówka RIFF/WAVE)");
    }
    let off = 12;
    let audioFmt = 1, channels = 1, sr = 0, bits = 16;
    let dataOff = 0, dataSize = 0;
    while (off + 8 <= dv.byteLength) {
      const id = readStr(off, 4);
      const sz = dv.getUint32(off + 4, true);
      const payload = off + 8;
      if (id === "fmt " && sz >= 16) {
        audioFmt = dv.getUint16(payload, true);
        channels = dv.getUint16(payload + 2, true);
        sr = dv.getUint32(payload + 4, true);
        bits = dv.getUint16(payload + 14, true);
      } else if (id === "data") {
        dataOff = payload;
        dataSize = Math.min(sz, dv.byteLength - payload);
        break;
      }
      off = payload + sz + (sz % 2);
    }
    const bytesPerSample = bits / 8;
    const blockAlign = channels * bytesPerSample;
    const nFrames = blockAlign > 0 ? Math.floor(dataSize / blockAlign) : 0;
    return { dv, audioFmt, channels, sr, bits, bytesPerSample, blockAlign, dataOff, nFrames };
  }

  function readSampleNorm(info, frameIdx) {
    const off = info.dataOff + frameIdx * info.blockAlign;
    const dv = info.dv;
    if (info.audioFmt === 3 && info.bits === 32) return Math.max(-1, Math.min(1, dv.getFloat32(off, true)));
    if (info.bits === 16) return dv.getInt16(off, true) / 32768.0;
    if (info.bits === 8) return (dv.getUint8(off) - 128) / 128.0;
    if (info.bits === 24) {
      let v = dv.getUint8(off) | (dv.getUint8(off + 1) << 8) | (dv.getUint8(off + 2) << 16);
      if (v & 0x800000) v |= ~0xffffff;
      return v / 8388608.0;
    }
    if (info.bits === 32) return dv.getInt32(off, true) / 2147483648.0;
    return 0;
  }

  async function computeDynamicWavAnalysis(wavId, offsetS, windowS, nfft) {
    const rel = `audio/${encodeURIComponent(wavId)}.wav`;
    if (!wavBufCache.has(rel)) {
      wavBufCache.set(
        rel,
        fetch(`${DATA_ROOT}/${rel}`).then((r) => {
          if (!r.ok) throw new Error(`HTTP ${r.status}: ${DATA_ROOT}/${rel}`);
          return r.arrayBuffer();
        })
      );
    }
    const buf = await wavBufCache.get(rel);
    const info = decodeWavRiff(buf);
    const sr = info.sr;
    const nTotal = info.nFrames;
    const durS = sr > 0 ? round(nTotal / sr, 4) : 0;
    let offS = offsetS;
    if (offS >= durS && durS > 0) offS = Math.max(0, durS - windowS);
    const startFrame = nTotal > 0 ? Math.min(Math.max(0, Math.round(offS * sr)), Math.max(0, nTotal - 1)) : 0;
    const availFrames = Math.max(0, nTotal - startFrame);
    const targetFrames = Math.min(availFrames, Math.max(1, Math.round(windowS * sr)));
    const stride = targetFrames > 120000 ? Math.max(1, Math.ceil(targetFrames / 120000)) : 1;
    const nSamp = Math.floor(targetFrames / stride);
    const samples = new Float32Array(nSamp);
    for (let i = 0; i < nSamp; i++) samples[i] = readSampleNorm(info, startFrame + i * stride);

    const effSr = sr / stride;
    const winStartS = sr > 0 ? round(startFrame / sr, 4) : 0;
    const actualDur = sr > 0 ? Math.max(0, Math.min(durS - winStartS, targetFrames / sr)) : 0;

    let sumSq = 0, peak = 0;
    for (let i = 0; i < nSamp; i++) {
      const v = samples[i];
      const av = Math.abs(v);
      if (av > peak) peak = av;
      sumSq += v * v;
    }
    const rmsDb = nSamp ? round(20.0 * Math.log10(Math.max(Math.sqrt(sumSq / nSamp), 1e-6)), 2) : -120;

    const nBins = Math.min(240, nSamp);
    const binStep = nBins ? nSamp / nBins : 1;
    const waveformBins = [];
    for (let bi = 0; bi < nBins; bi++) {
      const s0 = Math.floor(bi * binStep);
      const s1 = Math.max(s0 + 1, Math.floor((bi + 1) * binStep));
      let mn = 1, mx = -1, sq = 0;
      for (let j = s0; j < s1 && j < nSamp; j++) {
        const v = samples[j];
        if (v < mn) mn = v;
        if (v > mx) mx = v;
        sq += v * v;
      }
      const cnt = Math.max(1, Math.min(s1, nSamp) - s0);
      waveformBins.push({
        t_s: round(winStartS + ((s0 + s1) * 0.5) / effSr, 5),
        min: round(mn, 4),
        max: round(mx, 4),
        rms: round(Math.sqrt(sq / cnt), 4),
      });
    }

    const { hann } = getFftTable(nfft);
    const nCols = nSamp >= nfft ? Math.min(80, Math.max(1, Math.floor((nSamp - nfft) / (nfft >> 1)) + 1)) : 1;
    const hop = nSamp > nfft && nCols > 1 ? Math.max(1, Math.floor((nSamp - nfft) / Math.max(1, nCols - 1))) : nfft;
    const timesS = [];
    const dbMatrix = [];
    let minDb = 0, maxDb = -120, first = true;
    const winBuf = new Float64Array(nfft);

    for (let col = 0; col < nCols; col++) {
      let sIdx = nSamp >= nfft ? col * hop : 0;
      if (nSamp >= nfft && sIdx + nfft > nSamp) sIdx = nSamp - nfft;
      winBuf.fill(0);
      const avail = Math.min(nfft, nSamp - sIdx);
      for (let j = 0; j < avail; j++) winBuf[j] = samples[sIdx + j] * hann[j];
      const mags = fftMag(winBuf, nfft);
      const dbCol = new Array(mags.length);
      for (let k = 0; k < mags.length; k++) {
        const db = round(20.0 * Math.log10(Math.max(mags[k], 1e-6)), 2);
        if (first) { minDb = db; maxDb = db; first = false; }
        else { if (db < minDb) minDb = db; if (db > maxDb) maxDb = db; }
        dbCol[k] = db;
      }
      timesS.push(round(winStartS + (sIdx + Math.min(nfft, avail) * 0.5) / effSr, 5));
      dbMatrix.push(dbCol);
    }

    const halfN = nfft >> 1;
    const freqsHz = new Array(halfN);
    for (let k = 0; k < halfN; k++) freqsHz[k] = round((k * effSr) / nfft, 2);

    return {
      id: wavId,
      name: `${wavId}.wav`,
      sample_rate_hz: sr,
      effective_sample_rate_hz: round(effSr, 2),
      channels: info.channels,
      duration_s: durS,
      window_start_s: winStartS,
      window_duration_s: round(actualDur, 4),
      nfft,
      freq_res_hz: round(effSr / nfft, 2),
      scale_unit: "dBFS (relative, JS FFT)",
      rms_db: rmsDb,
      peak_amp: round(peak, 4),
      waveform_bins: waveformBins,
      spectrogram: {
        times_s: timesS,
        freqs_hz: freqsHz,
        db_matrix: dbMatrix,
        min_db: round(minDb, 2),
        max_db: round(maxDb, 2),
      },
    };
  }

  window.PROJECT_OCEAN_STATIC_API = {
    get,
    audioUrl,
    exportData,
  };
})();
