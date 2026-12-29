import { showTalk } from "./talk.js";
import { atlas, model, score, matches } from "./rhythm.js";
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const stage = $("#stage");
const paths = {
  play: '<path fill="currentColor" stroke="none" d="M6 4q0-2 2-1l13 8q2 1 0 2L8 21q-2 1-2-1z"/>',
  stop: '<rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/>',
  next: '<path d="M9 5l7 7-7 7"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  arrow: '<path d="M4 12h16m-7-7 7 7-7 7"/>',
  wave: '<path d="M2 10v4m4-8v12m4-16v20m4-15v10m4-13v16m4-10v4"/>',
  headphones:
    '<path d="M3 16v-4a9 9 0 0 1 18 0v4M3 15q0-2 2-2h2v7H5q-2 0-2-2zM21 15q0-2-2-2h-2v7h2q2 0 2-2z"/>',
  book: '<path d="M12 6q-4-3-10-2v14q6-1 10 2 4-3 10-2V4q-6-1-10 2v14"/>',
  tap: '<path d="M9 13V5a1.6 1.6 0 0 1 3.2 0v6c6-1 8 1 7 5l-1 5H9l-5-7q-1-3 2-2l3 2M5 8Q3 3 8 1m6 0q4 2 2 6"/>',
  chat: '<path d="M4 16q-5-5 0-10 5-5 12-1 4 3 1 8-2 4-9 3l-5 3zM20 9q6 5 1 9l1 4-5-2q-4 0-6-2"/>',
};
const icon = (k) =>
  `<svg viewBox="0 0 24 24" aria-hidden="true">${paths[k]}</svg>`;
const number = (n, d = 1) => n.toFixed(d).replace(".", ",");
const pick = (n) => String(n).padStart(2, "0");
const action = (text, link) =>
  `<a class="action" href="${link}">${text} ${icon("arrow")}</a>`;
const play = (text = "Posłuchaj") =>
  `<button class="primary" id="play">${icon("play")}${text}</button>`;
const speed = (rate = 0.5) =>
  `<label class="speed">Tempo <select id="speed" aria-label="Tempo odtwarzania">${[1, 0.5, 0.25, 0.125].map((n) => `<option value="${n}" ${n === rate ? "selected" : ""}>${String(n).replace(".", ",")}×</option>`).join("")}</select></label>`;
const filters = () =>
  `<div class="switch" aria-label="Wersja nagrania"><button data-mode="raw">Oryginał</button><button data-mode="filtered">Po filtracji</button></div>`;
const info = {
  "dswp-8": [
    "1+1+3",
    "Szybka trójka na końcu",
    "Po pierwszym i drugim kliknięciu słychać dłuższą przerwę. Ostatnie trzy kliknięcia padają szybko po sobie. Taki układ zapisujemy jako 1+1+3.",
  ],
  "dswp-87": [
    "5R",
    "Pięć równych uderzeń",
    "Tym razem między kliknięciami mija za każdym razem około pół sekundy. Litera R oznacza regularny rytm.",
  ],
  "dswp-69": [
    "4 kliknięcia",
    "Policz do czterech",
    "Przerwy są prawie równe. Zwróć uwagę, jak delikatnie skraca się każda kolejna.",
  ],
  "dswp-88": [
    "3 kliknięcia",
    "Krótka seria",
    "Dwa odstępy to wszystko, czego potrzebujesz, żeby opisać rytm trzech kliknięć.",
  ],
  "watkins-9420100L": [
    "3 serie",
    "Trzy razy po cztery",
    "Usłyszysz trzy podobne serie. W każdej przerwa przed ostatnim kliknięciem jest najdłuższa.",
  ],
  "dswp-80": [
    "4 kliknięcia",
    "Dwie pary",
    "Najdłuższa cisza wypada w środku, pomiędzy dwiema parami kliknięć.",
  ],
  "dswp-42": [
    "1+1+3",
    "Jeszcze jedna szybka trójka",
    "Jak zmieniło się tempo względem pierwszego nagrania? Zwróć uwagę na dwie dłuższe przerwy.",
  ],
};
const isStatic = document.documentElement.hasAttribute("data-static");
const labURL = isStatic ? "./lab.html" : "/lab";
let library = [],
  tour = [],
  ctx,
  active,
  version = 0,
  mode = "raw",
  timer;
async function get(path, audio = false) {
  const r = await fetch(
    isStatic ? "." + path + (audio ? ".wav" : ".json") : path,
  );
  if (!r.ok) throw Error(path);
  return audio ? r.arrayBuffer() : r.json();
}
function notice() {
  $("#notice").hidden = false;
  $("#notice").textContent =
    "Nie udało się odtworzyć dźwięku. Sprawdź dostęp do pliku WAV i spróbuj ponownie.";
  clearTimeout(timer);
  timer = setTimeout(() => ($("#notice").hidden = true), 5000);
}
function stop() {
  const last = active;
  active = null;
  if (!last) return;
  cancelAnimationFrame(last.frame);
  last.source?.stop();
  last.button.innerHTML = last.html;
  last.button.removeAttribute("aria-busy");
  last.button.classList.remove("playing");
  last.render(-1);
}
async function listen(button, load, render = () => {}, rate = 1) {
  const same = active?.button === button;
  stop();
  if (same) return;
  const item = (active = { button, render, html: button.innerHTML, rate });
  button.setAttribute("aria-busy", "true");
  button.innerHTML = icon("stop") + (button.textContent ? "Zatrzymaj" : "");
  button.classList.add("playing");
  try {
    ctx ??= new AudioContext();
    await ctx.resume();
    const buffer = await load();
    if (item !== active) return;
    const src = ctx.createBufferSource(),
      gain = ctx.createGain();
    src.buffer = buffer;
    let peak = 0.001;
    for (const v of buffer.getChannelData(0))
      peak = Math.max(peak, Math.abs(v));
    gain.gain.value = Math.min(0.76 / peak, 32);
    src.connect(gain).connect(ctx.destination);
    src.playbackRate.value = item.rate;
    src.onended = () => {
      if (item === active) stop();
    };
    button.removeAttribute("aria-busy");
    item.source = src;
    item.time = ctx.currentTime + 0.05;
    item.offset = 0;
    src.start(item.time);
    function frame() {
      if (item !== active) return;
      render(item.offset + (ctx.currentTime - item.time) * item.rate);
      item.frame = requestAnimationFrame(frame);
    }
    frame();
  } catch (e) {
    if (item === active) {
      stop();
      notice();
    }
  }
}
function changeRate() {
  if (!active) return;
  const rate = Number($("#speed").value);
  if (active.source) {
    const now = Math.max(ctx.currentTime, active.time);
    active.offset += (now - active.time) * active.rate;
    active.time = now;
    active.source.playbackRate.value = rate;
  }
  active.rate = rate;
}
const fileAudio = async (id, m = mode) =>
  ctx.decodeAudioData(await get(`/api/audio/${id}/${m}`, true));
function impulses(times) {
  const sr = ctx.sampleRate,
    b = ctx.createBuffer(1, Math.ceil((times.at(-1) + 0.3) * sr), sr);
  const data = b.getChannelData(0);
  for (const t of times) {
    const first = Math.round(sr * t);
    for (let i = 0; i < sr * 0.01; i++) {
      const u = i / sr;
      data[first + i] =
        Math.sin(2 * Math.PI * (2250 - 90000 * u) * u) * Math.exp(-u * 650);
    }
  }
  return b;
}
const dots = (times, duration) =>
  times
    .map(
      (t, i) =>
        `<i class="beat" style="left:${(100 * t) / duration}%" data-t="${t}" aria-hidden="true"><b>${i + 1}</b></i>`,
    )
    .join("");
const track = (times, duration) =>
  `<div class="track">${dots(times, duration)}<i class="cursor"></i></div>`;
function animate(root, duration) {
  const points = [...root.querySelectorAll("[data-t]")],
    cursors = root.querySelectorAll(".cursor");
  let count = -1;
  return (t) => {
    const index = points.filter((el) => +el.dataset.t <= t).length;
    if (index !== count) {
      count = index;
      points.forEach((el, i) => {
        el.classList.toggle("heard", i < count);
        el.classList.toggle("current", i === count - 1);
      });
      const ring = $(".sonar");
      if (
        ring &&
        count &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches
      )
        ring.animate(
          [
            { transform: "scale(.42)", opacity: 0.75 },
            { transform: "scale(1.35)", opacity: 0 },
          ],
          { duration: 580 },
        );
    }
    for (const c of cursors) {
      c.hidden = t < 0;
      c.style.left = (100 * t) / duration + "%";
    }
  };
}
function wave(d, show = true) {
  const vals = d.waves[mode],
    duration = d.meta.duration_s;
  const bars = [];
  for (let i = 0; i < vals.length; i += 4) {
    const height = Math.max(
      1,
      94 * (Math.max(...vals.slice(i, i + 4)) / 255) ** 1.4,
    );
    bars.push(`M${i + 1} ${50 - height / 2}v${height}`);
  }
  const times = d.clicks.map((c) => c.time_s);
  return `<div class="graph ${show ? "" : "blind"}">
 <svg class="wave" viewBox="0 0 1200 100" preserveAspectRatio="none" aria-hidden="true"><path d="${bars.join("")}"/></svg>
 ${show ? dots(times, duration) : ""}<i class="cursor" hidden></i>
 </div><div class="scale">${Array.from({ length: 5 }, (_, i) => `<span>${i ? number((duration * i) / 4, 2) : 0} s</span>`).join("")}</div>`;
}
const source = (m) =>
  (m.collection === "watkins" ? "Watkins" : "Dominika · DSWP") + " / " + m.file;
function bindPlayer(d, redraw, paint) {
  const btn = $("#play");
  btn.onclick = () => {
    const scale = $(".player .scale");
    if (
      !active &&
      scale &&
      scale.getBoundingClientRect().bottom > innerHeight
    ) {
      scale.scrollIntoView({
        block: "end",
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      });
    }
    listen(
      btn,
      () => fileAudio(d.meta.id),
      paint || animate($(".player"), d.meta.duration_s),
      Number($("#speed").value),
    );
  };
  $("#speed").onchange = changeRate;
  for (const b of $$("[data-mode]")) {
    b.setAttribute("aria-pressed", b.dataset.mode === mode);
    b.onclick = () => {
      if (b.dataset.mode === mode) return;
      const resume = !!active,
        rate = $("#speed").value;
      stop();
      mode = b.dataset.mode;
      redraw();
      $("#speed").value = rate;
      if (resume) $("#play").click();
    };
  }
}
function home(d) {
  const rate = $("#speed")?.value;
  const m = d.meta,
    idx = tour.indexOf(m.id),
    [family, title, body] = info[m.id];
  const controls =
    tour.length > 1
      ? `<div class="pager"><button id="prev" aria-label="Poprzednie nagranie">${icon("back")}</button><span>${pick(idx + 1)} <em>/ ${pick(tour.length)}</em></span><button id="next" aria-label="Następne nagranie">${icon("next")}</button></div>`
      : "";
  stage.innerHTML = `
 <div class="sea"><div class="sonar"></div></div>
 <div class="wrap">
 <section class="intro">
 <div class="eyebrow">${icon("wave")} Dźwięki oceanu</div>
 <h1>Jak rozmawiają<br><em>kaszaloty?</em></h1>
 <p>Kaszaloty porozumiewają się seriami kliknięć. Taką serię nazywamy <strong>kodą</strong>. Posłuchaj i spróbuj usłyszeć jej rytm.</p>
 <div class="controls">${play()}${speed()}</div>
 </section>
 <section class="player panel" aria-label="Wykryte kliknięcia">
 <div class="line"><div class="sound-title">${icon("headphones")}<strong>${family.includes("+") || family === "5R" ? "Rytm " : ""}${family}</strong><span>${source(m)}</span></div>${controls}</div>
 ${wave(d)}
 <div class="line caption"><span><i class="key"></i>Każda kropka to wykryte kliknięcie</span>${action("Wszystkie nagrania", "#posluchaj/" + m.id)}</div>
 </section>
 <a class="talk-invite" href="#porozmawiaj">${icon("chat")}<span>Porozmawiaj z kaszalotem</span>${icon("arrow")}</a>
 <section class="meaning"><div><div class="eyebrow">Co tu słychać?</div><h2>${title}</h2><p>${body}</p>${action("Zobacz inne rytmy", "#atlas")}</div>
 <div class="aside"><h3>Czy wiemy, co to znaczy?</h3><p>Umiemy rozpoznać rytm i porównać go z innymi. Nie znamy tłumaczenia tej serii na ludzkie słowa.</p>${action("Jak kaszaloty wymieniają sygnały?", "#rozmowy")}</div></section>
 <a class="exercise" href="#nauka/3">${icon("tap")} Spróbuj wystukać 1+1+3 ${icon("arrow")}</a>
 </div>`;
  bindPlayer(d);
  if (rate) $("#speed").value = rate;
  for (const [id, n] of [
    ["next", 1],
    ["prev", -1],
  ])
    if ($("#" + id))
      $("#" + id).onclick = () => {
        location.hash =
          "odkrywaj/" + tour[(idx + n + tour.length) % tour.length];
      };
}
const heading = (label, title, body) =>
  `<div class="heading"><div class="eyebrow">${label}</div><h1>${title}</h1><p>${body}</p></div>`;
function guide(d) {
  const groups = [...d.segments].sort((a, b) => b.n_clicks - a.n_clicks);
  if (!groups.length)
    return "Detektor nie znalazł wyraźnych kliknięć. Sprawdź, co słyszysz po filtracji.";
  const times = d.clicks
    .filter((c) => c.segment_id === groups[0].segment_id)
    .map((c) => c.time_s);
  if (times.length < 3)
    return "Detektor zaznaczył pojedyncze impulsy. Czy słyszysz też coś pomiędzy nimi?";
  const gaps = times.slice(1).map((t, i) => t - times[i]);
  const longest = gaps.indexOf(Math.max(...gaps));
  return (
    "Od " +
    number(times[0], 2) +
    " s do " +
    number(times.at(-1), 2) +
    " s detektor znalazł " +
    times.length +
    " impulsów. Najdłuższa przerwa wypada po kliknięciu nr " +
    (longest + 1) +
    ". Posłuchaj w zwolnionym tempie i sprawdź, czy też ją słyszysz."
  );
}
function recordings(d) {
  const m = d.meta;
  const text = info[m.id] ?? [null, "Nagranie " + m.file, guide(d)];
  stage.innerHTML = `<div class="wrap">
 ${heading("Posłuchaj", "Nagrania z oceanu", "Wybierz nagranie i porównaj je z wersją po filtracji. Filtr wycisza m.in. niski pomruk silników, ale może też usunąć część sygnału.")}
 <div class="collection"><div>
 <section class="panel player">
 <div class="eyebrow">${source(m)}</div><h2>${text[1]}</h2><p>${text[2]}</p>
 <div class="controls">${play()}${speed()}</div>
 ${wave(d)}
 <div class="line">${filters()}<span>Wykryte kliknięcia · ${m.clicks}</span></div>
 </section>
 <p>${action("Otwórz to nagranie w laboratorium", labURL + "?clip=" + m.id)}</p></div>
 <aside class="panel"><div class="line"><h3>Biblioteka</h3><span id="size"></span></div>
 <input type="search" id="find" placeholder="Szukaj nazwy, rytmu lub pliku" aria-label="Szukaj nagrań">
 <div class="list"></div></aside></div></div>`;
  const search = $("#find");
  function list() {
    const records = [
      ...Object.keys(info)
        .map((id) => library.find((r) => r.id === id))
        .filter(Boolean),
      ...library.filter((r) => !info[r.id]),
    ].filter((r) =>
      [source(r), r.id, ...(info[r.id] || [])]
        .join(" ")
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
    );
    $("#size").textContent = records.length;
    $(".list").innerHTML =
      records
        .map(
          (r) =>
            `<a href="#posluchaj/${r.id}" ${m.id === r.id ? 'aria-current="true"' : ""}>${icon("wave")}<div>${info[r.id]?.[1] || r.file}<small>${source(r)}</small></div><span>${number(r.duration_s)} s</span></a>`,
        )
        .join("") || "Brak pasujących nagrań.";
  }
  search.value = query;
  search.oninput = () => {
    query = search.value;
    list();
  };
  list();
  const current = $(".list [aria-current]");
  if (current) $(".list").scrollTop = current.offsetTop;
  bindPlayer(d, () => recordings(d));
}
let query = "";

const science = `<section class="science">
<h2>Co mówią badania?</h2>
<p><strong>Obserwacja</strong> Kaszaloty mogą powtarzać ten sam rytm w różnym tempie. W trakcie wymiany sygnałów czasem wydłużają serię albo dodają kliknięcie. <a href="https://www.nature.com/articles/s41467-024-47221-8">Sharma i in. (2024)</a></p>
<p><strong>Hipoteza</strong> Na Karaibach rytm 1+1+3 może pomagać kaszalotom rozpoznać członków tego samego klanu. <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC4736920/">Gero i in. (2016)</a></p>
<p><strong>Otwarte pytanie</strong> Jaką informację przekazuje konkretna koda? Z samych przerw między kliknięciami nie odczytamy treści wiadomości.</p></section>`;
function showAtlas() {
  stage.innerHTML = `<div class="wrap">${heading("Atlas rytmów", "Czy słyszysz różnicę?", "R oznacza dość regularny rytm. Plusy rozdzielają grupy kliknięć. Porównaj szczególnie 5R i 1+1+3. W obu usłyszysz pięć kliknięć.")}
 <p class="note">Przyciski odtwarzają sztuczne impulsy. Przerwy wyliczyliśmy z danych z Dominiki i ustawiliśmy długość każdego wzoru na 1,6 s. Linki prowadzą do podobnie brzmiących nagrań.</p>
 <div class="grid">${atlas
   .map(
     ([
       name,
       intervals,
       body,
       id,
       type,
     ]) => `<article class="panel"><div class="line"><h2>${name}</h2><span>${type ? "Wariant " + type : ""}</span></div>
 ${track(model(intervals), 2)}
 <p>${body}</p><div class="line"><button class="small">${icon("play")}Wzór</button>
 ${library.some((r) => r.id === id) ? action("Nagranie", "#posluchaj/" + id) : ""}</div></article>`,
   )
   .join("")}</div>${science}${action("Sprawdź swój słuch", "#nauka")}</div>`;
  $$(".grid button").forEach((btn, i) => {
    const times = model(atlas[i][1]);
    btn.onclick = () =>
      listen(btn, () => impulses(times), animate(btn.closest("article"), 2));
  });
}
function conversation() {
  // Isolate two separate clips and alternate them for a listening exercise.
  const seq = ["dswp-8", "dswp-87", "dswp-8", "dswp-87"];
  const real = seq.every((id) => library.some((m) => m.id === id));
  const voices = ["A", "B", "A", "B"];
  const fallback = [3, 2, 3, 2].map((i) => model(atlas[i][1]));
  return Promise.all(
    real ? seq.map((id) => get("/api/detail/" + id)) : [],
  ).then((data) => {
    const times = real
      ? data.map((d) => d.clicks.map((c) => c.time_s))
      : fallback;
    const starts = [0, 2.4, 5.3, 7.7],
      duration = 10.4;
    const lines = voices
      .slice(0, 2)
      .map((v, j) =>
        times.flatMap((ts, i) =>
          i % 2 === j ? ts.map((t) => t + starts[i]) : [],
        ),
      );
    return () => {
      stage.innerHTML = `<div class="wrap">${heading("Rozmowy · symulacja", "Kto klika teraz?", "Śledź dwa rzędy kropek. Najpierw usłyszysz szybką trójkę na końcu serii A. Po krótkiej pauzie wejdzie równiejszy rytm B. Potem układ się powtórzy.")}
 <div class="panel sequence">
 <div class="line"><div class="controls">${play()}${speed(1)}</div><span id="who">A → B → A → B</span></div>
 ${lines.map((ts, i) => `<div class="lane"><b>${voices[i]}</b>${track(ts, duration)}</div>`).join("")}
 <p>${real ? "To montaż dwóch osobnych nagrań z Dominiki (8.wav i 87.wav)." : "To model ze sztucznych impulsów z atlasu."} Kolejność i pauzy zostały ułożone na potrzeby ćwiczenia. A i B oznaczają ścieżki dźwięku. Nie znamy tożsamości zwierząt i nie wiemy, czy sobie odpowiadały.</p></div>
 ${action("Porozmawiaj z kaszalotem", "#porozmawiaj")}${science}${action("Porównaj wzorce w atlasie", "#atlas")}</div>`;
      const btn = $("#play"),
        draw = $$(".lane").map((el) => animate(el, duration));
      $("#speed").onchange = changeRate;
      btn.onclick = () =>
        listen(
          btn,
          async () => {
            const buffers = real
              ? await Promise.all(
                  seq.slice(0, 2).map((id) => fileAudio(id, "raw")),
                )
              : fallback.slice(0, 2).map(impulses);
            const mix = ctx.createBuffer(
              1,
              Math.ceil(duration * ctx.sampleRate),
              ctx.sampleRate,
            );
            starts.forEach((s, i) =>
              mix.copyToChannel(
                buffers[i % 2].getChannelData(0),
                0,
                Math.round(s * ctx.sampleRate),
              ),
            );
            return mix;
          },
          (t) => {
            draw.forEach((fn) => fn(t));
            const segment = times.findIndex(
              (ts, i) =>
                t >= starts[i] + ts[0] - 0.06 &&
                t < starts[i] + ts.at(-1) + 0.14,
            );
            $("#who").textContent =
              t < 0
                ? "A → B → A → B"
                : segment < 0
                  ? "Pauza"
                  : "Ścieżka " + voices[segment];
          },
          +$("#speed").value,
        );
    };
  });
}
const lessons = [
  [
    "Policz",
    "Ile kliknięć słyszysz?",
    "Zamknij oczy i policz krótkie stuknięcia. Możesz powtórzyć nagranie lub je zwolnić.",
    "dswp-69",
  ],
  [
    "Rozpoznaj",
    "Który rytm pasuje?",
    "Posłuchaj pięciu kliknięć. Zwróć uwagę, czy są równe, czy przyspieszają pod koniec.",
    "dswp-8",
  ],
  [
    "Wystukaj",
    "Powtórz rytm",
    "Najpierw posłuchaj. Potem pięć razy naciśnij spację lub dotknij pola poniżej. Liczą się proporcje przerw, więc możesz grać wolniej.",
    "dswp-8",
  ],
  [
    "Odszum",
    "Wyłów serie z szumu",
    "Porównaj obie wersje. Ile osobnych serii słychać na pierwszym planie? Pomiędzy seriami jest kilka sekund ciszej.",
    "watkins-9420100L",
  ],
  [
    "Zaznacz",
    "Gdzie słyszysz kliknięcia?",
    "Dotknij wykresu w miejscach, w których słyszysz kliknięcie. Możesz też naciskać spację podczas odsłuchu. Potem porównaj swoje znaczniki z detektorem.",
    "dswp-8",
  ],
];
if (isStatic) {
  lessons[3] = [
    "Odszum",
    "Znajdź pary w szumie",
    "Po najdłuższej przerwie zaczyna się druga grupa. Ile kliknięć usłyszysz w każdej z dwóch grup? Porównaj oryginał z wersją po filtracji.",
    "dswp-80",
  ];
}
function training(d, n) {
  const [label, title, body] = lessons[n];
  const target = d.clicks.map((c) => c.time_s),
    duration = d.meta.duration_s;
  const answer = [
    String(target.length),
    d.codas[0]?.family_hint,
    null,
    isStatic ? "2" : String(d.codas.length),
  ][n];
  const options = [
    ["3", "4", "5", "6"],
    ["5R", "1+1+3", "2+3"],
    [],
    ["2", "3", "4"],
    [],
  ][n];
  const next =
    n === 4
      ? action("Przejdź do wymiany sygnałów", "#rozmowy")
      : action("Następne ćwiczenie", "#nauka/" + (n + 2));
  stage.innerHTML = `<div class="wrap lesson">
 ${heading("Nauka", "Wytrenuj słuch", "")}
 <div class="lessons">${lessons.map(([name], i) => `<a href="#nauka/${i + 1}" ${n === i ? 'aria-current="true"' : ""}>${i + 1}. ${name}</a>`).join("")}</div>
 <div class="panel player">
 <div class="eyebrow">Ćwiczenie ${n + 1} z 5</div><h2>${title}</h2><p>${body}</p>
 <div class="controls">${play()}${speed(n === 3 ? (isStatic ? 0.25 : 1) : 0.5)}${n === 3 ? filters() : ""}</div>
 ${
   n === 2
     ? `<button id="pad">Stuknij tutaj <span>0 / 5</span></button><div id="compare"></div>`
     : n === 4
       ? `<div class="marking">${wave(d, false)}</div>
 <div class="controls"><button id="undo">Cofnij</button><button id="check" class="small">Porównaj</button></div>`
       : `<div class="answers">${options.map((a) => `<button>${a}</button>`).join("")}</div>`
 }
 <div id="feedback" aria-live="polite"></div>
 <div class="line tail"><button id="again">Od nowa</button>${next}</div></div></div>`;
  const feedback = $("#feedback");
  $("#again").onclick = () => {
    stop();
    training(d, n);
  };
  let position = -1;
  const paint = animate($(".player"), duration);
  bindPlayer(
    d,
    () => training(d, n),
    (t) => {
      position = t;
      paint(t);
    },
  );
  for (const btn of $$(".answers button"))
    btn.onclick = () => {
      const correct = btn.textContent === answer;
      $$(".answers button").forEach((el) => el.removeAttribute("aria-pressed"));
      btn.setAttribute("aria-pressed", "true");
      feedback.innerHTML = correct
        ? `<strong>Zgadza się!</strong> ${info[d.meta.id]?.[2] || "Tyle kliknięć zaznaczył też detektor."}${track(target, duration)}`
        : [
            "Spróbuj policzyć jeszcze raz w tempie 0,25×.",
            "Porównaj dwie pierwsze przerwy z dwiema ostatnimi. Czy są równie długie?",
            null,
            "Szukaj grup oddzielonych dłuższą ciszą. Włącz wersję po filtracji.",
          ][n];
    };
  if (n === 2) {
    const taps = [],
      pad = $("#pad");
    function tap() {
      if (taps.length === 5) return;
      if (active) stop();
      taps.push(performance.now());
      pad.querySelector("span").textContent = taps.length + " / 5";
      pad.animate([{ background: "#3aaeb1" }, { background: "transparent" }], {
        duration: 170,
      });
      if (taps.length === 5) {
        const result = score(target, taps);
        feedback.innerHTML = `<strong>Podobieństwo rytmu · ${result}%</strong> ${result >= 90 ? "Przerwy układają się bardzo podobnie." : "Po dwóch pierwszych uderzeniach zrób dłuższe przerwy. Ostatnie trzy wystukaj szybko."} Wynik porównuje proporcje przerw. Nie mówi, czy kaszalot rozpoznałby sygnał.`;
        const scale = (ts) =>
          ts.map((t) => 0.04 + (0.92 * (t - ts[0])) / (ts.at(-1) - ts[0]));
        $("#compare").innerHTML =
          "Wzór" +
          track(scale(target), 1) +
          "Twój rytm" +
          track(scale(taps), 1);
      }
    }
    pad.onclick = tap;
    document.onkeydown = (e) => {
      if (e.code === "Space" && !e.target.matches("select,input")) {
        e.preventDefault();
        if (!e.repeat) tap();
      }
    };
  }
  if (n === 4) {
    const graph = $(".graph"),
      marks = [];
    const draw = () => {
      graph.querySelectorAll(".stamp,.beat").forEach((el) => el.remove());
      feedback.textContent = "Twoje znaczniki · " + marks.length;
      for (const t of marks)
        graph.insertAdjacentHTML(
          "beforeend",
          `<i class="stamp" style="left:${(100 * t) / duration}%"></i>`,
        );
    };
    graph.onclick = (e) => {
      const box = graph.getBoundingClientRect();
      marks.push((duration * (e.clientX - box.left)) / box.width);
      draw();
    };
    document.onkeydown = (e) => {
      if (e.code === "Space" && position >= 0) {
        e.preventDefault();
        if (!e.repeat) {
          marks.push(position);
          draw();
        }
      }
    };
    $("#undo").onclick = () => {
      marks.pop();
      draw();
    };
    $("#check").onclick = () => {
      draw();
      graph.insertAdjacentHTML("beforeend", dots(target, duration));
      feedback.innerHTML = `<strong>Zgodne miejsca · ${matches(target, marks, 0.06)} z ${target.length}</strong> Twoje kreski (${marks.length}) porównujemy z kropkami detektora. Dajemy 0,06 s tolerancji w każdą stronę. Detektor także może się pomylić.`;
    };
  }
}

async function route() {
  const request = ++version;
  stop();
  document.onkeydown = null;
  mode = "raw";
  const [tab, param] = location.hash.slice(1).split("/");
  const page = [
    "posluchaj",
    "atlas",
    "rozmowy",
    "nauka",
    "porozmawiaj",
  ].includes(tab)
    ? tab
    : "odkrywaj";
  for (const a of $$("nav a")) {
    if (a.hash === "#" + (page === "rozmowy" ? "porozmawiaj" : page))
      a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  document.body.classList.toggle("landing", page === "odkrywaj");
  const old = stage.dataset.page;
  stage.dataset.page = page;
  const fallback = tour[0] || library[0]?.id;
  try {
    if (page !== "posluchaj") query = "";
    if (page === "porozmawiaj") {
      showTalk(param, {
        stage,
        library,
        icon,
        action,
        track,
        animate,
        listen,
        stop,
        fileAudio,
        impulses,
      });
    } else if (page === "atlas") showAtlas();
    else if (page === "rozmowy") {
      const render = await conversation();
      if (version !== request) return;
      render();
    } else {
      const lesson = [1, 2, 3, 4, 5].includes(+param) ? +param - 1 : 0;
      const id =
        page === "nauka"
          ? lesson === 0 && !library.some((r) => r.id === "dswp-69")
            ? "dswp-8"
            : lessons[lesson][3]
          : page === "posluchaj"
            ? library.find((m) => m.id === param)?.id || fallback
            : tour.includes(param)
              ? param
              : tour[0];
      if (!id || !library.some((m) => m.id === id)) {
        stage.innerHTML = `<div class="wrap">${heading("CodaLab", "Brakuje nagrania", "Pobierz pełny zestaw plików skryptem python scripts/download_data.py i uruchom ponownie serwer. Możesz też posłuchać wzorców bez nagrań.")}${action("Otwórz atlas", "#atlas")}</div>`;
      } else {
        const d = await get("/api/detail/" + id);
        if (version !== request) return;
        if (page === "nauka") training(d, lesson);
        else if (page === "posluchaj") recordings(d);
        else home(d);
      }
    }
    if (old !== page || page !== "odkrywaj") {
      window.scrollTo(0, 0);
      if (old) stage.focus({ preventScroll: true });
    }
  } catch (e) {
    if (version === request)
      stage.innerHTML = `<div class="wrap heading"><p>Nie można wczytać nagrania. Sprawdź połączenie i odśwież stronę.</p><a href="${labURL}">Laboratorium</a></div>`;
    console.error(e);
  }
}
window.addEventListener("pagehide", stop);
try {
  library = await get("/api/library");
  tour = Object.keys(info)
    .slice(0, 4)
    .filter((id) => library.some((r) => r.id === id));
} catch (e) {
  notice();
}
window.onhashchange = route;
route();
