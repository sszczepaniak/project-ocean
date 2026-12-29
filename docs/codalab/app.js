"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const glyphs = {
  wave: "M2 10v4m4-8v12m4-16v20m4-14v8m4-11v14m4-9v4",
  scatter:
    "M3 3v18h18 M8 14a1 1 0 1 0 2 0a1 1 0 1 0-2 0 M13 8a1 1 0 1 0 2 0a1 1 0 1 0-2 0 M17 13a1 1 0 1 0 2 0a1 1 0 1 0-2 0 M7 6h.1 M14 16h.1 M20 4h.1",
  chart: "M4 20v-7m8 7V4m8 16V9",
  help: "M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.7 2.5Q12 12 12 14m0 3h.01",
  info: "M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0 M12 11v5m0-9h.01",
  upload: "M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M7 8l5-5 5 5m-5-5v12",
  download: "M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M7 10l5 5 5-5m-5 5V3",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0a7.5 7.5 0 1 1 15 0 M16 16l5 5",
  down: "m6 9 6 6 6-6",
  right: "m9 6 6 6-6 6",
  sliders:
    "M3 7h3m5 0h10M3 17h10m5 0h3 M6 7a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M13 17a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0",
  clock: "M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0 M12 6v6l4 2",
  database:
    "M4 6a8 3 0 1 0 16 0a8 3 0 1 0-16 0 M4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0",
  plus: "M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0 M15 15l6 6 M7 10h6m-3-3v6",
  minus: "M17 10a7 7 0 1 1-14 0a7 7 0 1 1 14 0 M15 15l6 6 M7 10h6",
  expand: "M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5",
  close: "m6 6 12 12M6 18 18 6",
  play: "M6 4Q6 2 8 3L21 11Q22 12 21 13L8 21Q6 22 6 20Z",
  pause: "M6 4h4v16H6zM14 4h4v16h-4z",
  back: "M5 5h2v14H5zM19 5v14L8 12z",
  volume: "M3 9h4l5-4v14l-5-4H3z M16 8q4 4 0 8m3-11q7 7 0 14",
  mute: "M3 9h4l5-4v14l-5-4H3z M16 10l5 5m0-5-5 5",
  library: "M4 4v16M9 4v16m5-15 6 14",
};
function icon(name) {
  const fill = ["play", "pause", "back"].includes(name);
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="' +
    (fill ? "currentColor" : "none") +
    '" stroke="currentColor" stroke-width="' +
    (fill ? 0 : 1.85) +
    '" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    glyphs[name] +
    '"/></svg>'
  );
}
$$("[data-i]").forEach((x) => (x.outerHTML = icon(x.dataset.i)));
const fmt = (n, d = 2) => Number(n).toFixed(d).replace(".", ","),
  clamp = (n, a, b) => Math.max(a, Math.min(n, b));
const clock = (t) => "0:" + fmt(t).padStart(5, "0");
const collection = { watkins: "Watkins", dswp: "DSWP", local: "Własne" };
let library = [],
  data,
  selected,
  mode = "filtered",
  view = "codas",
  image = null,
  zoom = 1,
  start = 0,
  expanded = -1;
let pos = 0,
  playing = false,
  stopAt = 0,
  clip = -1,
  ctx,
  gain,
  node,
  buffer = null,
  base,
  rate = 1,
  muted = false,
  serial = 0;
let messageTimer,
  mediaId = 0;
function toast(msg, timeout = 4200) {
  clearTimeout(messageTimer);
  $("#toast").textContent = msg;
  $("#toast").hidden = false;
  messageTimer = setTimeout(() => ($("#toast").hidden = true), timeout);
}
const isStatic = document.documentElement.hasAttribute("data-static");
function asset(url, ext = "json") {
  return isStatic ? "." + url + "." + ext : url;
}
async function get(url, opts) {
  const res = await fetch(asset(url), opts);
  const json = await res.json();
  if (!res.ok) throw Error(json.error || "Dane są niedostępne.");
  return json;
}
function modal(title, html) {
  $("#modalTitle").textContent = title;
  $("#modalBody").innerHTML = html;
  $("#modal").showModal();
}
$("#dismiss").onclick = () => $("#modal").close();
$("#modal").onclick = (e) => {
  if (e.target === $("#modal")) $("#modal").close();
};
$("#help").onclick = () =>
  modal(
    "Jak korzystać z CodaLab?",
    `<p>Wybierz nagranie z biblioteki. Wykres pokazuje częstotliwości w czasie. Jasne pionowe ślady to krótkie impulsy.</p><p><b>Kliknij wykres</b>, aby przewinąć nagranie. Kliknij znacznik kody lub przycisk odtwarzania w tabeli, aby odsłuchać serię. Spacja wstrzymuje i wznawia odsłuch.</p><p><b>ICI</b> to odstęp między kolejnymi kliknięciami. W zakładce Rytmy porównasz wzorce z Dominiki. W zakładce Badania znajdziesz wyniki testów.</p><p>${isStatic ? 'Nagrania z <a href="https://huggingface.co/datasets/orrp/DSWP">Dominica Sperm Whale Project</a>, Paradise i in. (2025), <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Odsłuch wykorzystuje kopie 16-bitowe oraz wersje po filtracji.' : "Aplikacja działa lokalnie. Dane z plików WAV pozostają na tym komputerze."}</p>`,
  );
$("#specHelp").onclick = () =>
  modal(
    "Czytanie spektrogramu",
    `<p>Oś pozioma pokazuje czas, a pionowa częstotliwość. Kolor oznacza poziom widma w dB względem amplitudy 1. Obie wersje mają tę samą skalę.</p><p><b>Po filtracji</b> słyszysz sygnał w paśmie ${data ? fmt(data.meta.low_hz / 1000, 1) + "–" + fmt(data.meta.upper_hz / 1000, 1) : "2–15"} kHz. Oryginał pozwala ocenić wpływ filtra.</p><p>Pomarańczowe trójkąty oznaczają kliknięcia wykryte po filtracji. Turkusowe przedziały łączą je w potencjalne kody. Możesz ukryć każdą warstwę w legendzie.</p>`,
  );
function libraryView() {
  const q = $("#query").value.toLowerCase().trim(),
    source = $("#collection").value,
    sort = $("#sort").value;
  const found = library.filter(
    (r) =>
      (!source || r.collection === source) &&
      (!$("#only").checked || r.candidates) &&
      (!$("#classified").checked || r.classified) &&
      [r.file, collection[r.collection]].join(" ").toLowerCase().includes(q),
  );
  if (sort)
    found.sort((a, b) =>
      sort === "name"
        ? a.file.localeCompare(b.file, "pl", { numeric: true })
        : sort === "length"
          ? b.duration_s - a.duration_s
          : b.candidates - a.candidates,
    );
  $("#filter").classList.toggle(
    "on",
    !!(sort || $("#only").checked || $("#classified").checked),
  );
  $("#total").textContent = found.length;
  const list = $("#list");
  list.replaceChildren();
  for (const r of found) {
    const btn = document.createElement("button");
    btn.className = "record";
    btn.dataset.id = r.id;
    btn.innerHTML = `<img loading="lazy" src="${asset("/api/thumb/" + r.id, "png")}" alt=""><span class="file"><b></b><small>${collection[r.collection]} · ${fmt(r.duration_s)} s</small></span><span class="currentIcon"></span>`;
    btn.querySelector("b").textContent = r.file;
    btn.title = r.file + " · " + r.candidates + " wykrytych serii";
    btn.onclick = () => load(r.id);
    list.append(btn);
  }
  if (!found.length)
    list.innerHTML = '<div class="empty">Brak pasujących nagrań.</div>';
  markRecord();
}
function markRecord() {
  $$(".record").forEach((b) => {
    let active = b.dataset.id === selected;
    b.classList.toggle("active", active);
    b.setAttribute("aria-current", active);
    b.lastChild.innerHTML = active ? icon("wave") : "";
  });
}
["query", "collection", "sort", "only", "classified"].forEach(
  (id) => ($("#" + id).oninput = libraryView),
);
$("#filter").onclick = () => {
  $("#options").hidden = !$("#options").hidden;
  $("#filter").setAttribute("aria-expanded", !$("#options").hidden);
};
$("#drawer").onclick = () => document.body.classList.add("drawer");
$("#close-drawer").onclick = $("#veil").onclick = () =>
  document.body.classList.remove("drawer");
function refreshButtons() {
  for (const b of $$("[data-mode]")) {
    b.classList.toggle("selected", b.dataset.mode === mode);
    b.setAttribute("aria-pressed", b.dataset.mode === mode);
  }
}
async function load(id) {
  document.body.classList.remove("drawer");
  pause();
  selected = id;
  markRecord();
  image = null;
  data = null;
  serial++;
  buffer = null;
  mediaId++;
  const key = serial;
  zoom = 1;
  start = 0;
  pos = 0;
  clip = -1;
  expanded = -1;
  view = "codas";
  $("#analiza").classList.add("loading");
  $("#play").disabled = true;
  $("#export").disabled = true;
  try {
    const d = await get("/api/detail/" + id);
    if (key !== serial) return;
    data = d;
    const m = d.meta;
    stopAt = m.duration_s;
    $("#filename").textContent = m.file;
    document.title = m.file + " · CodaLab";
    $("#metadata").innerHTML =
      `<span>${icon("database")}${collection[m.collection]}</span><span>${icon("clock")}${fmt(m.duration_s)} s</span><span>${icon("wave")}${fmt(m.sample_rate / 1000, 2).replace(/,?0+$/, "")} kHz</span><span>${m.channels === 1 ? "Mono" : "Kanał 1 z 2"}</span>`;
    $("#windowNote").hidden = m.source_duration_s <= m.duration_s + 0.001;
    $("#windowNote").textContent =
      "Analiza obejmuje pierwsze 30 s nagrania o długości " +
      fmt(m.source_duration_s) +
      " s.";
    $("#nclick").textContent = m.clicks;
    $("#ncoda").textContent = m.candidates;
    $("#length").textContent = clock(m.duration_s);
    $("#lo").textContent = d.top - 60 + " dB";
    $("#hi").textContent = d.top + " dB";
    for (const canvas of [$("#wave"), $("#heat")])
      canvas.setAttribute("aria-valuemax", m.duration_s);
    $("#export").disabled = false;
    renderTable();
    window.scrollTo(0, 0);
    draw();
    await media(false);
  } catch (e) {
    if (key === serial) toast(e.message);
  } finally {
    if (key === serial) $("#analiza").classList.remove("loading");
  }
}
async function media(resume) {
  const token = ++mediaId;
  buffer = null;
  image = null;
  $("#play").disabled = true;
  refreshButtons();
  draw();
  const path = selected + "/" + mode;
  const img = new Image();
  img.src = asset("/api/spectrum/" + path, "png");
  const loaded = img.decode().then(() => {
    if (token === mediaId) {
      image = img;
      drawHeat();
    }
  });
  try {
    const res = await fetch(asset("/api/audio/" + path, "wav"));
    if (!res.ok) throw Error("Brak pliku audio.");
    const bytes = await res.arrayBuffer();
    if (token !== mediaId) return;
    buffer = bytes;
    $("#play").disabled = false;
    if (resume) await play();
    await loaded;
  } catch (e) {
    if (token === mediaId) toast("Nie udało się wczytać dźwięku lub widma.");
  }
}
$$("[data-mode]").forEach(
  (b) =>
    (b.onclick = () => {
      if (!data || mode === b.dataset.mode) return;
      const resume = playing;
      pause();
      mode = b.dataset.mode;
      media(resume);
    }),
);
const duration = () => data?.meta.duration_s || 1;
function position() {
  return playing
    ? Math.min(stopAt, base.pos + (ctx.currentTime - base.time) * rate)
    : pos;
}
function detach() {
  if (node) {
    node.onended = null;
    node.stop();
    node.disconnect();
    node = null;
  }
}
function pause() {
  playRequest++;
  pos = position();
  playing = false;
  detach();
  controls();
}
function controls() {
  $("#play").innerHTML = icon(playing ? "pause" : "play");
  $("#play").setAttribute("aria-label", playing ? "Pauza" : "Odtwórz");
  for (const b of $$(".mini")) {
    const on = playing && +b.dataset.clip === clip;
    b.innerHTML = icon(on ? "pause" : "play");
    b.setAttribute(
      "aria-label",
      (on ? "Wstrzymaj" : "Odtwórz") + " kodę " + (+b.dataset.clip + 1),
    );
  }
}
let playRequest = 0;
async function play() {
  if (!buffer) return;
  const req = ++playRequest,
    token = mediaId;
  try {
    if (!ctx) {
      ctx = new AudioContext();
      gain = ctx.createGain();
      gain.connect(ctx.destination);
      gain.gain.value = muted ? 0 : 1;
    }
    await ctx.resume();
    const audio =
      buffer instanceof ArrayBuffer
        ? await ctx.decodeAudioData(buffer.slice(0))
        : buffer;
    if (req !== playRequest || token !== mediaId || !audio) return;
    buffer = audio;
    detach();
    if (pos >= stopAt - 0.002) {
      pos = 0;
      stopAt = duration();
      clip = -1;
    }
    node = ctx.createBufferSource();
    node.buffer = audio;
    node.connect(gain);
    node.playbackRate.value = rate;
    base = { pos, time: ctx.currentTime };
    node.onended = () => {
      node = null;
      pos = stopAt;
      playing = false;
      stopAt = duration();
      clip = -1;
      controls();
      draw();
    };
    node.start(0, pos, stopAt - pos);
    playing = true;
    controls();
    tick();
  } catch (e) {
    playing = false;
    toast("Nie udało się uruchomić odtwarzacza.");
    controls();
  }
}
let timer;
function tick() {
  cancelAnimationFrame(timer);
  if (!playing) return;
  const t = position();
  if (t > start + duration() / zoom || t < start)
    start = clamp(
      t - (0.05 * duration()) / zoom,
      0,
      duration() * (1 - 1 / zoom),
    );
  draw();
  timer = requestAnimationFrame(tick);
}
function seek(t) {
  const resume = playing;
  pause();
  pos = clamp(t, 0, duration());
  stopAt = duration();
  clip = -1;
  if (pos < start || pos > start + duration() / zoom)
    start = clamp(pos - duration() / zoom / 2, 0, duration() * (1 - 1 / zoom));
  draw();
  if (resume && pos < duration()) play();
}
function listen(i) {
  if (!buffer) return;
  const c = data.codas[i];
  if (playing && clip === i) {
    pause();
    return;
  }
  pause();
  clip = i;
  pos = Math.max(0, c.start_s - 0.1);
  stopAt = Math.min(duration(), c.end_s + 0.14);
  if (stopAt - pos > duration() / zoom) zoom = 1;
  start = clamp(
    (pos + stopAt - duration() / zoom) / 2,
    0,
    duration() * (1 - 1 / zoom),
  );
  draw();
  play();
}
$("#play").onclick = () => (playing ? pause() : play());
$("#rewind").onclick = () => seek(0);
$("#volume").onclick = () => {
  muted = !muted;
  if (gain) gain.gain.value = muted ? 0 : 1;
  $("#volume").innerHTML = icon(muted ? "mute" : "volume");
  $("#volume").title = muted ? "Włącz dźwięk" : "Wycisz";
  $("#volume").setAttribute("aria-label", $("#volume").title);
};
$("#speed").onchange = (e) => {
  const resume = playing;
  pause();
  rate = +e.target.value;
  if (resume) play();
};
function setup(canvas) {
  const { width: w, height: h } = canvas.getBoundingClientRect();
  const scale = Math.min(2, window.devicePixelRatio || 1);
  if (!w || !h) return null;
  if (
    canvas.width !== Math.round(w * scale) ||
    canvas.height !== Math.round(h * scale)
  ) {
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
  }
  const c = canvas.getContext("2d");
  c.setTransform(scale, 0, 0, scale, 0, 0);
  c.clearRect(0, 0, w, h);
  return { c, w, h };
}
function line(c, x, y, x2, y2, color, width = 1) {
  c.beginPath();
  c.moveTo(x, y);
  c.lineTo(x2, y2);
  c.strokeStyle = color;
  c.lineWidth = width;
  c.stroke();
}
function text(c, s, x, y, color, align = "center", size = 12, weight = 450) {
  c.fillStyle = color;
  c.textAlign = align;
  c.textBaseline = "middle";
  c.font = weight + " " + size + "px system-ui";
  c.fillText(s, x, y);
}
function shape(w, h) {
  return {
    l: w < 520 ? 44 : 61,
    r: w - 16,
    t: 38,
    b: h - 31,
    max: Math.min(data.meta.sample_rate / 2000, 20),
    span: duration() / zoom,
  };
}
const toggled = (id) => $("#" + id).getAttribute("aria-pressed") === "true";
function drawHeat() {
  if (!data) return;
  const g = setup($("#heat"));
  if (!g) return;
  const { c, w, h } = g,
    { l, r, t, b, max, span } = shape(w, h);
  const X = (s) => l + ((r - l) * (s - start)) / span;
  if (image)
    c.drawImage(
      image,
      (image.width * start) / duration(),
      0,
      image.width / zoom,
      image.height,
      l,
      t,
      r - l,
      b - t,
    );
  c.save();
  c.beginPath();
  c.rect(l, 0, r - l, b + 1);
  c.clip();
  const approx = span / ((r - l) / 85);
  const step =
    [
      0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 4, 5, 10, 15, 30,
    ].find((s) => s >= approx) || 30;
  for (let s = Math.ceil(start / step) * step; s <= start + span; s += step)
    line(c, X(s), t, X(s), b, "#bcd9ff24");
  if (toggled("toggleCodas"))
    data.codas.forEach((v, i) => {
      const left = X(v.start_s),
        right = X(v.end_s),
        mid = (left + right) / 2;
      c.fillStyle = "#22edbd18";
      c.fillRect(left, t, right - left, b - t);
      line(c, left, t - 7, right, t - 7, "#50dfbe", 2);
      line(c, left, t - 7, left, t, "#50dfbe");
      line(c, right, t - 7, right, t, "#50dfbe");
      if (right - left > 16)
        text(
          c,
          right - left > 26 ? "Koda " + (i + 1) : i + 1,
          mid,
          16,
          "#71ecd4",
          "center",
          12,
          620,
        );
    });
  if (toggled("toggleClicks"))
    for (const event of data.clicks) {
      const x = X(event.time_s);
      c.fillStyle = "#ffba57";
      c.beginPath();
      c.moveTo(x - 4.5, t + 3);
      c.lineTo(x + 4.5, t + 3);
      c.lineTo(x, t + 11);
      c.fill();
    }
  c.restore();
  const ticks =
    max === 20 ? [0, 5, 10, 15, 20] : [0, max / 4, max / 2, max * 0.75, max];
  for (const f of ticks) {
    const y = b - (f / max) * (b - t);
    line(c, l, y, r, y, "#bcd9ff30");
    text(
      c,
      fmt(f, Number.isInteger(f) ? 0 : 1),
      l - 12,
      y,
      "#b4c7dc",
      "right",
      12,
    );
  }
  text(c, "kHz", l - 12, 16, "#9bafc7", "right", 12);
  for (let s = Math.ceil(start / step) * step; s <= start + span; s += step) {
    if (X(s) > r - 20) break;
    text(
      c,
      fmt(
        s,
        step < 0.01
          ? 3
          : step < 0.1 || step === 0.25
            ? 2
            : Number.isInteger(step)
              ? 0
              : 1,
      ),
      X(s),
      b + 16,
      "#b4c7dc",
    );
  }
  text(c, "s", r, b + 16, "#9bafc7", "right");
  const cursor = X(position());
  if (cursor >= l && cursor <= r) {
    line(c, cursor, t, cursor, b, "#f3ffff", 1.5);
    c.fillStyle = "#fff";
    c.beginPath();
    c.arc(cursor, b, 3, 0, Math.PI * 2);
    c.fill();
  }
  $("#zoomOut").disabled = zoom === 1;
  $("#zoomIn").disabled = zoom >= 16;
}
function draw() {
  if (!data) return;
  const t = position(),
    ratio = t / duration();
  $("#elapsed").textContent = clock(t);
  for (const el of [$("#wave"), $("#heat")])
    el.setAttribute("aria-valuenow", t.toFixed(3));
  drawHeat();
  const g = setup($("#wave"));
  if (!g) return;
  const { c, w, h } = g;
  const arr = data.waves[mode],
    n = Math.max(1, Math.floor(w / 3));
  for (let i = 0; i < n; i++) {
    const a = Math.floor((i * arr.length) / n),
      b = Math.max(a + 1, Math.floor(((i + 1) * arr.length) / n)),
      d = Math.max(1.5, (Math.max(...arr.slice(a, b)) * (h / 2 - 2)) / 255);
    c.fillStyle = i / n <= ratio ? "#008a80" : "#90a9bc";
    c.fillRect((i * w) / n, h / 2 - d, 1.8, d * 2);
  }
  for (const r of $$("tr[data-row]")) {
    const v = data.codas[+r.dataset.row];
    r.classList.toggle("current", t >= v.start_s && t <= v.end_s);
  }
}
function at(e) {
  const box = $("#heat").getBoundingClientRect(),
    a = shape(box.width, box.height);
  return {
    ...a,
    x: e.clientX - box.left,
    y: e.clientY - box.top,
    time:
      start + a.span * clamp((e.clientX - box.left - a.l) / (a.r - a.l), 0, 1),
  };
}
$("#heat").onpointermove = (e) => {
  if (!data || e.pointerType === "touch") return;
  const { x, y, l, r, b, t, time, max } = at(e);
  const tip = $("#tip");
  tip.hidden = x < l || x > r || y < t || y > b;
  if (tip.hidden) return;
  tip.style.left = clamp(x + 12, l, r - 155) + "px";
  tip.style.top = Math.max(0, y - 37) + "px";
  tip.textContent =
    fmt(time, 3) + " s  ·  " + fmt((max * (b - y)) / (b - t), 1) + " kHz";
};
$("#heat").onpointerleave = () => ($("#tip").hidden = true);
$("#heat").onclick = (e) => {
  if (!data) return;
  const p = at(e);
  const i = data.codas.findIndex(
    (v) => p.time >= v.start_s && p.time <= v.end_s,
  );
  if (i >= 0 && p.y < p.t && toggled("toggleCodas")) listen(i);
  else seek(p.time);
};
$("#wave").onclick = (e) => {
  if (data) seek((e.offsetX / e.target.clientWidth) * duration());
};
for (const el of [$("#wave"), $("#heat")])
  el.onkeydown = (e) => {
    if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
      e.preventDefault();
      seek(position() + (e.key === "ArrowRight" ? 0.1 : -0.1));
    }
  };
function changeZoom(f) {
  if (!data) return;
  zoom = clamp(zoom * f, 1, 16);
  start = clamp(
    position() - duration() / zoom / 2,
    0,
    duration() * (1 - 1 / zoom),
  );
  drawHeat();
}
$("#zoomOut").onclick = () => changeZoom(0.5);
$("#zoomIn").onclick = () => changeZoom(2);
$("#expand").onclick = () => {
  const on = $(".signal").classList.toggle("big");
  $("#expand").innerHTML = icon(on ? "close" : "expand");
  $("#expand").title = on ? "Zwiń widok" : "Powiększ widok";
  $("#expand").setAttribute("aria-label", $("#expand").title);
  draw();
};
for (const id of ["toggleCodas", "toggleClicks"])
  $("#" + id).onclick = (e) => {
    e.currentTarget.setAttribute("aria-pressed", !toggled(id));
    drawHeat();
  };
document.addEventListener("keydown", (e) => {
  if ($("#modal").open) return;
  if (e.key === "Escape") {
    if ($(".signal.big")) $("#expand").click();
    document.body.classList.remove("drawer");
  }
  if (
    e.code === "Space" &&
    !e.target.closest("input,button,select,a") &&
    !$("#analiza").hidden
  ) {
    e.preventDefault();
    $("#play").click();
  }
});
function intervals(ici, values = true) {
  return (
    '<div class="ici" title="' +
    ici.map((v) => fmt(v * 1000, 1)).join(" · ") +
    ' ms">' +
    ici
      .map(
        (v) =>
          '<span style="flex-grow:' +
          v +
          '">' +
          (values && ici.length <= 5 && v / ici.reduce((a, b) => a + b) > 0.12
            ? "<small>" + Math.round(v * 1000) + "</small>"
            : "") +
          "</span>",
      )
      .join("") +
    "</div>"
  );
}
function family(c) {
  return c.family_hint === "unsupported"
    ? "Poza modelem"
    : c.family_hint === "unknown"
      ? "Nieznany"
      : c.family_hint;
}
function table(cols, body) {
  return (
    "<table><thead><tr>" +
    cols.map((c) => "<th>" + c + "</th>").join("") +
    "</tr></thead><tbody>" +
    body +
    "</tbody></table>"
  );
}
function renderTable() {
  if (!data) return;
  const codas = view === "codas",
    rows = data[view];
  $("#tableTitle").textContent = codas ? "Wykryte kody" : "Wykryte kliknięcia";
  $("#tableCount").textContent = rows.length;
  for (const b of $$("[data-table]")) {
    b.classList.toggle("selected", view === b.dataset.table);
    b.setAttribute("aria-pressed", view === b.dataset.table);
  }
  const list = $("#dataTable");
  if (!rows.length) {
    list.innerHTML =
      '<div class="empty">' +
      (codas
        ? "Detektor nie wydzielił kody w tym nagraniu. " +
          (data.clicks.length
            ? "Sprawdź zakładkę Kliknięcia, aby zobaczyć także odrzucone serie."
            : "")
        : "Nie znaleziono impulsów spełniających kryteria detektora.") +
      "</div>";
    return;
  }
  if (codas) {
    list.innerHTML = table(
      [
        "Koda",
        "Początek",
        "Długość",
        "Kliknięcia",
        "Rytm ICI (ms)",
        "Typ rytmu",
        "",
      ],
      rows
        .map((r, i) => {
          const type = family(r),
            active = expanded === i;
          const times = data.clicks
            .filter((c) => c.segment_id === r.segment_id)
            .map((c) => fmt(c.time_s, 3))
            .join(" · ");
          return (
            `<tr data-row="${i}" class="interactive"><td><div class="line"><button class="mini" data-clip="${i}"></button>Koda ${i + 1}</div></td><td data-label="Początek">${fmt(r.start_s)} s</td><td data-label="Długość">${fmt(r.duration_s)} s</td><td data-label="Kliknięcia">${r.n_clicks}</td><td class="rhythm">${intervals(r.ici_s)}</td><td class="type"><span class="${type === r.family_hint ? "tag" : "muted"}">${type}</span></td><td><button class="open" aria-label="Szczegóły kody ${i + 1}" aria-expanded="${active}">${icon(active ? "down" : "right")}</button></td></tr>` +
            (active
              ? `<tr class="detail"><td colspan="7"><b>Czas kliknięć (s)</b>　${times}<br><b>Odstępy ICI (ms)</b>　${r.ici_s.map((v) => fmt(v * 1000, 1)).join(" · ")}<br><b>Udział w czasie kody</b>　${r.relative_ici.map((v) => fmt(v * 100, 1) + "%").join(" · ")}<br><b>Średni odstęp</b>　${fmt(r.mean_s * 1000, 1)} ms　 <b>Odchylenie</b>　${fmt(r.std_s * 1000, 1)} ms<br>${r.n_clicks !== 5 ? "Model referencyjny obejmuje wyłącznie serie pięciu kliknięć." : "Odległość od najbliższego wzorca wynosi " + fmt(r.distance, 4) + ". " + (type === "Nieznany" ? "Wynik poza zakresem wzorca." : "Przypisanie jest hipotezą modelu.")}</td></tr>`
              : "")
          );
        })
        .join(""),
    );
    $$("tr[data-row]").forEach(
      (tr) =>
        (tr.onclick = (e) => {
          const i = +tr.dataset.row;
          if (e.target.closest(".mini")) return listen(i);
          expanded = expanded === i ? -1 : i;
          renderTable();
          draw();
          if (e.target.closest(".open"))
            $('tr[data-row="' + i + '"] .open').focus({ preventScroll: true });
        }),
    );
    controls();
  } else {
    list.innerHTML = table(
      ["Impuls", "Czas", "Energia TKEO", "Powyżej progu", "Seria"],
      rows
        .map((r) => {
          const c = data.codas.findIndex((v) => v.segment_id === r.segment_id);
          const group = data.segments.find(
            (v) => v.segment_id === r.segment_id,
          );
          return `<tr data-time="${r.time_s}" class="interactive"><td><button>#${r.click_id}</button></td><td data-label="Czas">${fmt(r.time_s, 3)} s</td><td data-label="TKEO">${fmt(r.energy_db, 1)} dB</td><td data-label="Nad progiem">+${fmt(r.above_threshold_db, 1)} dB</td><td>${c >= 0 ? "Koda " + (c + 1) : group.status === "too_short" ? "Za krótka" : "Za długa"}</td></tr>`;
        })
        .join(""),
    );
    $$("tr[data-time]").forEach(
      (tr) =>
        (tr.onclick = () => {
          seek(+tr.dataset.time);
          $(".signal").scrollIntoView({ block: "center", behavior: "smooth" });
        }),
    );
  }
}
$$("[data-table]").forEach(
  (b) =>
    (b.onclick = () => {
      view = b.dataset.table;
      renderTable();
      draw();
    }),
);
function saveFile(type) {
  const headers = {
    clicks: "file click_id time_s energy_db above_threshold_db segment_id",
    codas:
      "file segment_id start_s end_s n_clicks duration_s ici_s relative_ici mean_s std_s cv family_hint distance",
    segments: "file segment_id start_s end_s n_clicks status",
  }[type].split(" ");
  const quote = (v) => {
    let s = Array.isArray(v) ? JSON.stringify(v) : String(v ?? "");
    if (typeof v === "string" && /^[=+@-]/.test(s)) s = "'" + s;
    return '"' + s.replaceAll('"', '""') + '"';
  };
  const csv = [
    headers.join(","),
    ...data[type].map((r) => headers.map((k) => quote(r[k])).join(",")),
  ].join("\r\n");
  const link = document.createElement("a");
  link.download = data.meta.file.replace(/\.wav$/i, "") + "_" + type + ".csv";
  link.href = URL.createObjectURL(
    new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" }),
  );
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
  $("#modal").close();
}
$("#export").onclick = () => {
  if (!data) return;
  modal(
    "Eksportuj CSV",
    ["codas", "clicks", "segments"]
      .map(
        (k, i) =>
          `<button class="outline" data-save="${k}">${icon("download")}${["Kody i odstępy ICI", "Kliknięcia", "Wszystkie serie"][i]} (${data[k].length})</button>`,
      )
      .join(""),
  );
  $$("[data-save]").forEach(
    (b) => (b.onclick = () => saveFile(b.dataset.save)),
  );
};
if (isStatic) {
  $("#upload").textContent = "Własny WAV?";
  $("#file").disabled = true;
  $("#collection").closest("label").hidden = true;
  $("#collection").closest("label").style.display = "none";
}
$("#upload").onclick = () => {
  if (isStatic)
    return modal(
      "Analiza własnych nagrań",
      '<p>Wersja internetowa pozwala odsłuchać i zbadać 100 nagrań z Dominiki. Do wykrywania kliknięć we własnym pliku WAV potrzebujesz lokalnej wersji CodaLab z Pythonem.</p><p><a href="https://github.com/sszczepaniak/project-ocean#uruchomienie-codalab-na-macos-i-linuksie">Zobacz instrukcję instalacji na GitHubie →</a></p>',
    );
  modal(
    "Wczytaj nagranie WAV",
    `<p>Analiza obejmie pierwsze 30 sekund z pierwszego kanału. Wybierz WAV mono lub stereo o częstotliwości 8–96 kHz, do 32 MB.</p><p>Plik jest przetwarzany lokalnie. Dodane nagrania są dostępne w tej sesji do odświeżenia strony lub wyczerpania pamięci podręcznej.</p><button id="choose" class="outline">${icon("upload")}Wybierz plik WAV</button>`,
  );
  $("#choose").onclick = () => $("#file").click();
};
$("#file").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  e.target.value = "";
  $("#modal").close();
  if (file.size > 32 * 1024 ** 2) return toast("Plik przekracza 32 MB.");
  toast("Trwa analiza nagrania…", 60000);
  $("#upload").disabled = true;
  try {
    const meta = await get("/api/upload", {
      method: "POST",
      headers: { "X-Wav-Name": encodeURIComponent(file.name) },
      body: file,
    });
    library.unshift(meta);
    $("#query").value = $("#collection").value = $("#sort").value = "";
    $("#only").checked = $("#classified").checked = false;
    libraryView();
    $("#list").scrollTop = 0;
    location.hash = "analiza";
    await load(meta.id);
    if (data) toast("Analiza zakończona.");
  } catch (err) {
    toast(err.message);
  } finally {
    $("#upload").disabled = false;
  }
};
let pca,
  report,
  partition = "labels";
const palette = ["#008c83", "#e38227", "#6a67c7", "#526784"];
const names = {
  labels: ["1+1+3", "5R", "2+3"],
  kmeans: [0, 1],
  hdbscan: [0, 1, -1],
};
function scatter() {
  if (!pca || $("#rytmy").hidden) return;
  const g = setup($("#cloud"));
  if (!g) return;
  const { c, w, h } = g;
  const px = (x) => 55 + ((x + 0.33) / 0.53) * (w - 72),
    py = (y) => 14 + ((0.235 - y) / 0.38) * (h - 55);
  for (let i = -3; i < 2; i++) {
    const x = px(i / 10);
    line(c, x, 14, x, h - 41, "#e1e9ee");
    text(c, fmt(i / 10, 1), x, h - 25, "#62778b");
  }
  for (let i = -1; i <= 2; i++) {
    const y = py(i / 10);
    line(c, 55, y, w - 17, y, "#e1e9ee");
    text(c, fmt(i / 10, 1), 37, y, "#62778b");
  }
  text(c, "PC 1", w - 19, h - 13, "#62778b", "right");
  text(c, "PC 2", 32, 12, "#62778b");
  const counts = new Map();
  pca.points.forEach(([x, y], i) => {
    const val = pca[partition][i];
    counts.set(val, (counts.get(val) || 0) + 1);
    c.fillStyle = palette[names[partition].indexOf(val)] + "95";
    c.beginPath();
    c.arc(px(x), py(y), 2.6, 0, Math.PI * 2);
    c.fill();
  });
  $("#key").innerHTML = names[partition]
    .map(
      (s, i) =>
        `<span><b style="background:${palette[i]}"></b>${partition === "labels" ? s : s === -1 ? "Szum" : "Klaster " + s} · ${counts.get(s)}</span>`,
    )
    .join("");
  const canvas = $("#cloud");
  canvas.onpointermove = (e) => {
    let i0 = -1,
      min = 130;
    pca.points.forEach(([x, y], i) => {
      const d = (px(x) - e.offsetX) ** 2 + (py(y) - e.offsetY) ** 2;
      if (d < min) {
        i0 = i;
        min = d;
      }
    });
    const tip = $("#cloudTip");
    tip.hidden = i0 < 0;
    if (i0 < 0) return;
    tip.style.left = clamp(e.offsetX + 12, 0, w - 252) + "px";
    tip.style.top = Math.max(e.offsetY - 41, 0) + "px";
    tip.textContent =
      pca.labels[i0] +
      "  ·  " +
      pca.rhythms[i0].map((x) => fmt(x * 100, 1) + "%").join("  ");
  };
  canvas.onpointerleave = () => ($("#cloudTip").hidden = true);
}
function rhythmPage() {
  const area = $("#rytmy");
  area.innerHTML = `<h1>Rytmy kod</h1><p class="sub">6 105 opisanych kod z Dominiki. Każdy punkt odpowiada jednej serii pięciu kliknięć. Im bliżej siebie są punkty, tym bardziej zbliżony może być względny rytm.</p>
 <article class="card"><div class="cardhead"><h2>Mapa rytmów · PCA</h2><div class="switch">${["labels", "kmeans", "hdbscan"].map((p, i) => `<button data-part="${p}" class="${partition === p ? "selected" : ""}">${["Etykiety", "K-Means", "HDBSCAN"][i]}</button>`).join("")}</div></div>
 <div id="cloudWrap"><canvas id="cloud" aria-label="Rozkład kod w dwóch składowych głównych"></canvas><div class="tip" id="cloudTip" hidden></div></div><div id="key"></div></article>
 <div class="panels"><article class="card"><h2>Wzorce rodzin rytmicznych</h2>${names.labels
   .map((name) => {
     const a = pca.rhythms.filter((v, i) => pca.labels[i] === name);
     const mean = a.reduce(
       (s, row) => row.map((v, i) => v / a.length + s[i]),
       [0, 0, 0, 0],
     );
     return `<b>${name}</b> <span class="muted"> · ${a.length} kod</span>${intervals(mean, false)}`;
   })
   .join(
     "",
   )}<p class="prose">Pięć punktów pokazuje średnie położenia kliknięć po wyrównaniu długości serii.</p></article>
 <article class="card"><h2>Jak czytać mapę?</h2><p class="prose">Etykiety pochodzą z tabeli referencyjnej. Po przełączeniu na algorytm kolory oznaczają odkryte grupy, a położenie punktów się nie zmienia.</p><p class="prose">PCA przedstawia cztery względne odstępy na płaszczyźnie. Najedź na punkt, aby odczytać ich udział w czasie kody.</p><p class="prose">Zbiór referencyjny jest niezależny od plików w bibliotece.</p></article></div>`;
  $$("[data-part]").forEach(
    (b) =>
      (b.onclick = () => {
        partition = b.dataset.part;
        $$("[data-part]").forEach((el) =>
          el.classList.toggle("selected", el === b),
        );
        scatter();
      }),
  );
  scatter();
}
function validationPage() {
  const { validation: v, reference: r, snr } = report;
  const val = [v.watkins_visual, v.dswp_visual, v.dswp_extra_visual].map(
    (record) => record.pooled,
  );
  const pct = (x) => fmt(100 * x, 1) + "%";
  $("#walidacja").innerHTML =
    `<h1>Walidacja</h1><p class="sub">Wyniki badania na nagraniach Watkins i DSWP. ${isStatic ? "Wersja internetowa udostępnia do odsłuchu 100 nagrań DSWP." : "Własne pliki nie zmieniają tych statystyk."}</p>
 <article class="card bigdata">${[
   ["files", "Pliki WAV"],
   ["seconds", "Długość nagrań"],
   ["peaks", "Kliknięcia"],
   ["candidates", "Potencjalne kody"],
 ]
   .map(([key, title]) => {
     const n = v.watkins[key] + v.dswp[key];
     return `<div><strong>${key === "seconds" ? fmt(n, 1) + " s" : n}</strong>${title}</div>`;
   })
   .join("")}</article>
 <div class="panels"><article class="card"><h2>Detekcja kliknięć w nagraniach</h2><div class="scroll">${table(["Próbka", "Trafienia", "Precyzja", "Czułość", "F1"], val.map((d, i) => `<tr><td>${["Watkins", "DSWP 1–20", "DSWP 21–30"][i]}</td><td>${d.matched} / ${d.reference}</td><td>${pct(d.precision)}</td><td>${pct(d.recall)}</td><td><b>${fmt(d.f1, 3)}</b></td></tr>`).join(""))}</div>
 <p class="prose">Detekcje zestawiono z przybliżonymi oznaczeniami odczytanymi z przebiegów sygnału. Każdy impuls dopasowano najwyżej raz, z tolerancją ±20 ms. Oznaczenia nie zostały niezależnie zweryfikowane przez ekspertów.</p></article>
 <article class="card"><h2>Odporność na szum</h2>${snr.map((d) => `<div class="barline"><span>${d.snr_db} dB</span><div><i style="width:${100 * d.recall}%"></i></div><b>${Math.round(d.recall * 100)}%</b></div>`).join("")}<p class="prose">Odsetek wykrytych impulsów w sygnale syntetycznym. Każdy poziom SNR obejmuje 120 kliknięć z echem.</p></article></div>
 <div class="panels"><article class="card"><h2>Klasyfikacja pięcioklikowych kod</h2><div class="scroll">${table(
   ["Rodzina", "Liczba kod", "Precyzja", "Czułość", "F1"],
   names.labels
     .map((k) => {
       const m = r.report[k];
       return `<tr><td>${k}</td><td>${m.support}</td><td>${pct(m.precision)}</td><td>${pct(m.recall)}</td><td>${fmt(m["f1-score"], 3)}</td></tr>`;
     })
     .join(""),
 )}</div>
 <p class="prose">Model poprawnie przypisał rodzinę ${Math.round(r.accuracy_including_rejections * r.test_n)} z ${r.test_n} serii (${fmt(r.accuracy_including_rejections * 100)}%). Ten wynik dotyczy gotowych odstępów ICI z lat 2015–2016, bez etapu detekcji w WAV.</p></article>
 <article class="card"><h2>Zgodność klastrów z etykietami</h2><div class="scroll">${table(["Metoda", "ARI", "Silhouette"], ["kmeans", "kmeans_3", "hdbscan"].map((k, i) => `<tr><td>${["K-Means (2)", "K-Means (3)", "HDBSCAN"][i]}</td><td>${fmt(r[k].ari_with_noise, 3)}</td><td>${fmt(r[k].silhouette, 3)}</td></tr>`).join(""))}</div><p class="prose">Wyższy ARI oznacza lepszą zgodność z etykietami. Silhouette mierzy geometryczne rozdzielenie grup.</p></article></div>`;
}
async function route() {
  const page = ["rytmy", "walidacja"].includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "analiza";
  if (page !== "analiza") pause();
  document.body.classList.toggle("report", page !== "analiza");
  document.body.classList.remove("drawer");
  $(".signal").classList.remove("big");
  for (const el of $$("main section")) el.hidden = el.id !== page;
  for (const a of $$("nav a"))
    a.classList.toggle("active", a.dataset.view === page);
  window.scrollTo(0, 0);
  const target = $("#" + page);
  if (page === "analiza") {
    draw();
    return;
  }
  target.innerHTML = '<div class="empty">Wczytywanie wyników…</div>';
  try {
    if (page === "rytmy") {
      pca ??= await get("/api/pca");
      rhythmPage();
    } else {
      report ??= await get("/api/report");
      validationPage();
    }
  } catch (e) {
    target.innerHTML =
      '<div class="empty">Nie można pobrać wyników. Sprawdź dostępność danych referencyjnych i uruchom ponownie aplikację.</div>';
  }
}
window.onhashchange = route;
new ResizeObserver(draw).observe($("#chart"));
window.addEventListener("resize", () => {
  draw();
  scatter();
});
async function init() {
  route();
  try {
    library = await get("/api/library");
    libraryView();
    if (library.length) {
      const requested = new URLSearchParams(location.search).get("clip");
      await load(
        library.find((entry) => entry.id === requested)?.id ?? library[0].id,
      );
    } else {
      $("#filename").textContent = "Wczytaj plik WAV";
      $("#play").disabled = $("#export").disabled = true;
      $("#dataTable").innerHTML =
        '<p class="empty">Brak lokalnych nagrań. Użyj przycisku Wczytaj WAV lub pobierz dane za pomocą skryptu.</p>';
    }
  } catch (e) {
    toast(e.message);
  }
}
init();
