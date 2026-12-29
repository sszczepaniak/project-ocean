/* Project Ocean - Area 4: Marine Robotics (3D Mesh Canvas Viewer, Stonefish Worlds, MBARI Vehicles, Awesome Catalog) */
(() => {
  "use strict";

  window.ProjectOceanModules = window.ProjectOceanModules || {};

  const state = {
    overview: null,
    mesh: null,
    yaw: 0.65,
    pitch: 0.38,
    zoom: 1.0,
    wireframe: false,
    autoRotate: true,
    rafId: null,
    selectOpen: false,
    loadSeq: 0,
    lastFrameMs: 0,
    canvasW: 0,
    canvasH: 0,
    dragging: false,
    lastX: 0,
    lastY: 0,
    bound: false,
  };

  function cleanMeshName(name) {
    return String(name || "").replace(/\s*\((OBJ|STL)\)\s*$/i, "");
  }

  function PO() {
    return window.ProjectOcean;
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

    const overview = await apiGet("/api/robotics/overview");
    state.overview = overview;
    const s = overview.summary || {};

    $("rob-kpi-robots").textContent = fmtInt(s.robots_count);
    $("rob-kpi-worlds").textContent = fmtInt(s.worlds_count);
    $("rob-kpi-objects").textContent = fmtInt(s.objects_count);
    $("rob-kpi-meshes").textContent = fmtInt(s.selectable_meshes_count);
    $("rob-kpi-meshes-meta").textContent = `${fmtInt(s.meshes_obj_count)} OBJ · ${fmtInt(s.meshes_stl_count)} STL (+${fmtInt(s.meshes_dae_count)} DAE)`;
    $("rob-kpi-classes").textContent = fmtInt(s.semantic_classes_count);

    populateMeshSelect(overview.meshes || []);
    renderRobots(overview.robots || []);
    renderWorlds(overview.worlds || []);
    renderSemanticClasses(overview.semantic_classes || []);
    renderMaterials(overview.materials || []);
    renderAwesomeCatalog(overview.awesome_catalog || [], s.awesome_links_count);

    if ((overview.meshes || []).length > 0) {
      await loadSelectedMesh();
    }

    setStatus(true, `Robotyka: ${fmtInt(s.robots_count)} pojazdy · ${fmtInt(s.worlds_count)} światy · ${fmtInt(s.selectable_meshes_count)} siatek 3D`);
  }

  function populateMeshSelect(meshes) {
    const { $, safeHtml } = PO();
    const sel = $("rob-mesh-select");
    const byCat = {};
    meshes.forEach((m) => {
      const c = m.category || "Inne";
      if (!byCat[c]) byCat[c] = [];
      byCat[c].push(m);
    });

    sel.innerHTML = Object.keys(byCat)
      .sort()
      .map(
        (cat) =>
          `<optgroup label="${safeHtml(cat)} (${byCat[cat].length})">${byCat[cat]
            .map(
              (m) =>
                `<option value="${safeHtml(m.id)}">[${safeHtml(String(m.format || "").toUpperCase())}] ${safeHtml(cleanMeshName(m.name))} (${formatBytes(m.size_bytes)})</option>`
            )
            .join("")}</optgroup>`
      )
      .join("");

    // Prefer an impressive recognizable visual vehicle frame/hull by default
    const preferred =
      meshes.find((m) => m.id === "ricketts_ricketts_frame" || m.id === "ricketts_frame") ||
      meshes.find((m) => m.id === "mola_auv_frame") ||
      meshes.find((m) => m.id === "lrauv_body") ||
      meshes.find((m) => !/_phy/i.test(m.id) && /(frame|body|float|dome|jelly|coral|docking)/i.test(m.id)) ||
      meshes[0];
    if (preferred) {
      sel.value = preferred.id;
    }
  }

  async function loadSelectedMesh() {
    const { $, apiGet, fmtInt, fmtNum } = PO();
    const meshId = $("rob-mesh-select").value;
    if (!meshId) return;

    const seq = ++state.loadSeq;
    $("rob-mesh-meta").textContent = "Ładowanie modelu 3D…";

    const mesh = await apiGet(`/api/robotics/mesh?id=${encodeURIComponent(meshId)}&max_faces=1800`);
    if (seq !== state.loadSeq) return;

    state.mesh = mesh;
    state.zoom = 1.0;

    $("rob-st-fmt").textContent = String(mesh.format || "—").toUpperCase();
    $("rob-st-verts").textContent = `${fmtInt(mesh.returned_vertices)} / ${fmtInt(mesh.total_vertices)}`;
    $("rob-st-faces").textContent = `${fmtInt(mesh.returned_faces)} / ${fmtInt(mesh.total_faces)}`;

    const b = mesh.bounds || {};
    if (b.min && b.max) {
      const dx = Math.abs(b.max[0] - b.min[0]);
      const dy = Math.abs(b.max[1] - b.min[1]);
      const dz = Math.abs(b.max[2] - b.min[2]);
      $("rob-st-bbox").textContent = `${fmtNum(dx, 2)} × ${fmtNum(dy, 2)} × ${fmtNum(dz, 2)} (r=${fmtNum(b.radius, 2)})`;
    } else {
      $("rob-st-bbox").textContent = "—";
    }
    $("rob-mesh-meta").textContent = `${cleanMeshName(mesh.name)} (${String(mesh.format || "").toUpperCase()}) · Przeciągnij myszką aby obracać · kółko przybliża`;

    renderMeshCanvas();
    if (state.autoRotate && !state.selectOpen) startAutoRotate();
  }

  function renderMeshCanvas() {
    const { $ } = PO();
    const canvas = $("rob-mesh-canvas");
    if (!canvas) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (!state.canvasW || !state.canvasH) {
      state.canvasW = Math.max(360, canvas.clientWidth || 860);
      state.canvasH = Math.max(260, canvas.clientHeight || 420);
    }
    const w = state.canvasW;
    const h = state.canvasH;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Pelagic studio background gradient + delicate brass reticle
    const bg = ctx.createRadialGradient(w * 0.5, h * 0.45, 20, w * 0.5, h * 0.5, Math.max(w, h) * 0.65);
    bg.addColorStop(0, "#173c54");
    bg.addColorStop(1, "#091823");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    ctx.strokeStyle = "rgba(233, 185, 106, 0.14)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(w / 2, h / 2, Math.min(w, h) * 0.39, 0, Math.PI * 2);
    ctx.stroke();

    const mesh = state.mesh;
    if (!mesh || !mesh.vertices || !mesh.vertices.length || !mesh.faces || !mesh.faces.length) {
      ctx.fillStyle = "#93adc6";
      ctx.font = "13px sans-serif";
      ctx.fillText("Brak geometrii 3D do wyświetlenia.", 24, 40);
      return;
    }

    const verts = mesh.vertices;
    const faces = mesh.faces;
    const bounds = mesh.bounds || {};
    const center = bounds.center || [0, 0, 0];
    const radius = Math.max(1e-5, Number(bounds.radius || 1));

    const cy = Math.cos(state.yaw);
    const sy = Math.sin(state.yaw);
    const cp = Math.cos(state.pitch);
    const sp = Math.sin(state.pitch);

    const camDist = 3.2;
    const scale = Math.min(w, h) * 0.42 * state.zoom;
    const cxScreen = w / 2;
    const cyScreen = h / 2;

    // Transform all vertices once
    const nV = verts.length;
    const tx = new Float32Array(nV);
    const ty = new Float32Array(nV);
    const tz = new Float32Array(nV);
    const px = new Float32Array(nV);
    const py = new Float32Array(nV);

    const invR = 1.0 / radius;
    const c0 = center[0], c1 = center[1], c2 = center[2];

    for (let i = 0; i < nV; i++) {
      const vx = (verts[i][0] - c0) * invR;
      const vy = (verts[i][1] - c1) * invR;
      const vz = (verts[i][2] - c2) * invR;

      // Rotate around Y (yaw) then X (pitch)
      const x1 = vx * cy + vz * sy;
      const z1 = -vx * sy + vz * cy;
      const y2 = vy * cp - z1 * sp;
      const z2 = vy * sp + z1 * cp;

      tx[i] = x1;
      ty[i] = y2;
      tz[i] = z2;

      const persp = camDist / Math.max(0.4, camDist + z2);
      px[i] = cxScreen + x1 * scale * persp;
      py[i] = cyScreen - y2 * scale * persp;
    }

    // Light direction (normalized)
    const lx = 0.45, ly = 0.72, lz = -0.53;

    // Build sortable face list
    const tris = [];
    for (let f = 0; f < faces.length; f++) {
      const tri = faces[f];
      const i0 = tri[0], i1 = tri[1], i2 = tri[2];
      if (i0 >= nV || i1 >= nV || i2 >= nV) continue;

      const ax = tx[i1] - tx[i0], ay = ty[i1] - ty[i0], az = tz[i1] - tz[i0];
      const bx = tx[i2] - tx[i0], by = ty[i2] - ty[i0], bz = tz[i2] - tz[i0];

      const nx = ay * bz - az * by;
      const ny = az * bx - ax * bz;
      const nz = ax * by - ay * bx;
      const nLen = Math.hypot(nx, ny, nz);
      if (nLen < 1e-9) continue;

      // Two-sided Lambertian shading so flipped STL/OBJ windings stay well-lit
      const ndotl = Math.abs((nx * lx + ny * ly + nz * lz) / nLen);
      const zAvg = (tz[i0] + tz[i1] + tz[i2]) / 3;
      tris.push({ i0, i1, i2, zAvg, shade: 0.24 + 0.76 * ndotl });
    }

    // Painter's algorithm (far -> near)
    tris.sort((a, b) => b.zAvg - a.zAvg);

    ctx.lineJoin = "round";
    for (let t = 0; t < tris.length; t++) {
      const tr = tris[t];
      ctx.beginPath();
      ctx.moveTo(px[tr.i0], py[tr.i0]);
      ctx.lineTo(px[tr.i1], py[tr.i1]);
      ctx.lineTo(px[tr.i2], py[tr.i2]);
      ctx.closePath();

      if (state.wireframe) {
        ctx.strokeStyle = `rgba(233, 185, 106, ${(0.28 + 0.6 * tr.shade).toFixed(2)})`;
        ctx.lineWidth = 0.85;
        ctx.stroke();
      } else {
        const s = tr.shade;
        const r = Math.round(92 + 132 * s);
        const g = Math.round(132 + 102 * s);
        const b = Math.round(148 + 86 * s);
        ctx.fillStyle = `rgb(${r},${g},${b})`;
        ctx.fill();
        ctx.strokeStyle = "rgba(11, 30, 44, 0.25)";
        ctx.lineWidth = 0.45;
        ctx.stroke();
      }
    }

    // Subtle HUD orientation hint
    ctx.fillStyle = "rgba(244, 239, 228, 0.68)";
    ctx.font = "11px 'SF Mono', ui-monospace, monospace";
    ctx.fillText(
      `yaw ${(state.yaw * 57.3).toFixed(0)}° · pitch ${(state.pitch * 57.3).toFixed(0)}° · zoom ${state.zoom.toFixed(2)}x`,
      12,
      h - 10
    );
  }

  function renderRobots(robots) {
    const { $, safeHtml, fmtInt } = PO();
    $("rob-robots").innerHTML = robots
      .map(
        (r) => `<div class="rob-item-card">
          <div class="rob-item-head">
            <span class="rob-item-title">${safeHtml(r.name)}</span>
            <span class="badge-tag badge-ok">${safeHtml(r.semantic_class || "robot")}</span>
          </div>
          <div class="rob-item-meta">
            Części: ${fmtInt(r.parts_count)} · Pędniki: ${fmtInt(r.thruster_count)} · Sensory: ${fmtInt(r.sensor_count)} · Siatki: ${fmtInt((r.mesh_refs || []).length)}
          </div>
          <div class="chip-list">
            ${(r.materials_used || []).map((m) => `<span class="info-chip">${safeHtml(m)}</span>`).join("")}
          </div>
        </div>`
      )
      .join("");
  }

  function renderWorlds(worlds) {
    const { $, safeHtml, fmtNum } = PO();
    $("rob-worlds").innerHTML = worlds
      .map(
        (w) => `<div class="rob-item-card">
          <div class="rob-item-head">
            <span class="rob-item-title">${safeHtml(w.name)}</span>
            <span class="badge-tag badge-warn">Jerlov ${safeHtml(w.jerlov)}</span>
          </div>
          <div class="rob-item-meta">
            Pozycja (NED): ${fmtNum(w.ned_lat, 4)}°, ${fmtNum(w.ned_lon, 4)}° · gęstość wody: ${fmtNum(w.water_density, 1)} kg/m³ · przejrzystość (Jerlov ${safeHtml(w.jerlov)}) · fale: ${fmtNum(w.waves_height, 2)} m · refleksy światła (caustics): ${w.caustics ? "tak" : "nie"}
          </div>
          <div class="chip-list">
            ${(w.included_objects || []).map((o) => `<span class="info-chip">${safeHtml(o)}</span>`).join("")}
            ${(w.currents || []).length ? `<span class="info-chip">prądy: ${w.currents.length}</span>` : ""}
          </div>
        </div>`
      )
      .join("");
  }

  function renderSemanticClasses(classes) {
    const { $, safeHtml } = PO();
    $("rob-semantic-classes").innerHTML = classes
      .map((c) => {
        const rgb = Array.isArray(c.rgb) && c.rgb.length === 3 ? c.rgb : [128, 128, 128];
        return `<div class="sem-chip">
          <span class="sem-swatch" style="background:rgb(${rgb[0]},${rgb[1]},${rgb[2]})"></span>
          <span>#${safeHtml(c.id)} ${safeHtml(c.name)}</span>
        </div>`;
      })
      .join("");
  }

  function renderMaterials(materials) {
    const { $, safeHtml, fmtNum } = PO();
    const tbody = $("rob-materials-table").querySelector("tbody");
    tbody.innerHTML = materials
      .map(
        (m) => `<tr>
          <td style="color:#196d64;font-weight:600">${safeHtml(m.name)}</td>
          <td>${fmtNum(m.density, 1)}</td>
          <td>${fmtNum(m.restitution, 2)}</td>
        </tr>`
      )
      .join("");
  }

  function renderAwesomeCatalog(catalog, totalLinks) {
    const { $, safeHtml, fmtInt } = PO();
    $("rob-awesome-meta").textContent = `Wyselekcjonowane linki (${fmtInt(totalLinks || 0)}) z repos/03-marine-robotics/Awesome_Marine_Robots/README.md`;
    $("rob-awesome-catalog").innerHTML = catalog
      .map(
        (cat) => `<div class="awesome-cat">
          <h4>${safeHtml(cat.category)} (${(cat.items || []).length})</h4>
          <ul class="awesome-list">
            ${(cat.items || [])
              .slice(0, 25)
              .map(
                (it) => `<li>
                  <a href="${safeHtml(it.url)}" target="_blank" rel="noopener noreferrer">${safeHtml(it.title)}</a>
                  ${it.description ? `<span class="awesome-desc">${safeHtml(it.description)}</span>` : ""}
                </li>`
              )
              .join("")}
          </ul>
        </div>`
      )
      .join("");
  }

  function bindEvents() {
    if (state.bound) return;
    state.bound = true;
    const { $, setStatus } = PO();

    const sel = $("rob-mesh-select");
    const pauseForSelect = () => {
      state.selectOpen = true;
    };
    sel.addEventListener("focus", pauseForSelect);
    sel.addEventListener("pointerdown", pauseForSelect);
    sel.addEventListener("mousedown", pauseForSelect);
    sel.addEventListener("blur", () => {
      state.selectOpen = false;
      if (state.autoRotate) startAutoRotate();
    });
    sel.addEventListener("change", () => {
      state.selectOpen = false;
      loadSelectedMesh().catch((err) => {
        console.error(err);
        setStatus(false, `Mesh błąd: ${err.message}`);
      });
    });

    const stepMesh = (delta) => {
      if (!sel.options.length) return;
      const cur = sel.selectedIndex >= 0 ? sel.selectedIndex : 0;
      sel.selectedIndex = (cur + delta + sel.options.length) % sel.options.length;
      state.selectOpen = false;
      loadSelectedMesh().catch((err) => {
        console.error(err);
        setStatus(false, `Mesh błąd: ${err.message}`);
      });
    };
    const prevBtn = $("rob-mesh-prev");
    const nextBtn = $("rob-mesh-next");
    if (prevBtn) prevBtn.addEventListener("click", () => stepMesh(-1));
    if (nextBtn) nextBtn.addEventListener("click", () => stepMesh(1));

    window.addEventListener("resize", () => {
      state.canvasW = 0;
      state.canvasH = 0;
      const panel = document.getElementById("area-robotics");
      if (panel && panel.classList.contains("active") && state.mesh) {
        renderMeshCanvas();
      }
    });

    $("rob-zoom-in").addEventListener("click", () => {
      state.zoom = Math.min(6.0, state.zoom * 1.25);
      renderMeshCanvas();
    });

    $("rob-zoom-out").addEventListener("click", () => {
      state.zoom = Math.max(0.25, state.zoom / 1.25);
      renderMeshCanvas();
    });

    $("rob-wireframe-btn").addEventListener("click", () => {
      state.wireframe = !state.wireframe;
      $("rob-wireframe-btn").classList.toggle("active", state.wireframe);
      renderMeshCanvas();
    });

    const arBtn = $("rob-autorotate-btn");
    if (arBtn) {
      arBtn.addEventListener("click", () => {
        state.autoRotate = !state.autoRotate;
        arBtn.classList.toggle("active", state.autoRotate);
        if (state.autoRotate) startAutoRotate();
      });
    }

    $("rob-reset-view").addEventListener("click", () => {
      state.yaw = 0.65;
      state.pitch = 0.38;
      state.zoom = 1.0;
      renderMeshCanvas();
    });

    const canvas = $("rob-mesh-canvas");
    canvas.addEventListener("pointerdown", (e) => {
      state.dragging = true;
      state.autoRotate = false;
      if (arBtn) arBtn.classList.remove("active");
      state.lastX = e.clientX;
      state.lastY = e.clientY;
      if (canvas.setPointerCapture) {
        try {
          canvas.setPointerCapture(e.pointerId);
        } catch (_err) {
          // Ignore if synthetic event lacks pointerId
        }
      }
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!state.dragging) return;
      const dx = e.clientX - state.lastX;
      const dy = e.clientY - state.lastY;
      state.lastX = e.clientX;
      state.lastY = e.clientY;
      state.yaw += dx * 0.012;
      state.pitch = Math.max(-1.45, Math.min(1.45, state.pitch + dy * 0.012));
      renderMeshCanvas();
    });
    const endDrag = () => {
      state.dragging = false;
    };
    canvas.addEventListener("pointerup", endDrag);
    canvas.addEventListener("pointercancel", endDrag);
    canvas.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.12 : 0.89;
        state.zoom = Math.max(0.25, Math.min(6.0, state.zoom * factor));
        renderMeshCanvas();
      },
      { passive: false }
    );
  }

  function startAutoRotate() {
    if (state.rafId != null) return;
    const tick = (now) => {
      state.rafId = null;
      const panel = document.getElementById("area-robotics");
      const visible = panel && panel.classList.contains("active");
      if (state.selectOpen || !state.autoRotate || state.dragging || !visible || !state.mesh) {
        return;
      }
      if (now - state.lastFrameMs >= 32) {
        state.lastFrameMs = now;
        state.yaw += 0.011;
        renderMeshCanvas();
      }
      state.rafId = window.requestAnimationFrame(tick);
    };
    state.rafId = window.requestAnimationFrame(tick);
  }

  function onActivate() {
    state.canvasW = 0;
    state.canvasH = 0;
    if (state.mesh) renderMeshCanvas();
    if (state.autoRotate && !state.selectOpen) startAutoRotate();
  }

  window.ProjectOceanModules.robotics = { load, onActivate };
})();
