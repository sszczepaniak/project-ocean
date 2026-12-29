import { nearestTrains } from "./rhythm.js";

const $ = (selector) => document.querySelector(selector);
const levels = [
  ["nauka", "Fakty", "book"],
  ["eksperyment", "Eksperyment", "tap"],
  ["wyobraznia", "Wyobraźnia", "chat"],
];

export function showTalk(param, ui) {
  const level = levels.some(([key]) => key === param) ? param : "nauka";
  const { stage, icon } = ui;
  stage.innerHTML = `<div class="wrap talk">
  <div class="talk-art">
   <h1>Porozmawiaj <em>z kaszalotem</em></h1>
   <div class="levels" aria-label="Poziomy rozmowy">${levels.map(([key, label, glyph]) => `<a href="#porozmawiaj/${key}" ${key === level ? 'aria-current="page"' : ""}>${icon(glyph)}${label}</a>`).join("")}</div>
  </div>
  <section id="experience" class="panel"></section>
 </div>`;
  if (level === "nauka") return science(ui);
  if (level === "eksperyment") return experiment(ui);
  story(ui);
}

const research = [
  [
    "Czy każde kliknięcie to słowo?",
    "Po co kaszalot klika?",
    "Gdy kaszalot poluje, nasłuchuje echa własnych kliknięć. W kontaktach z innymi kaszalotami wydaje też krótkie, rytmiczne serie zwane kodami.",
    "Z samej liczby kliknięć nie dowiemy się, czy zwierzę polowało, czy zwracało się do innego kaszalota.",
    "Badanie o rodzajach kliknięć",
    "https://pubmed.ncbi.nlm.nih.gov/23654416/",
  ],
  [
    "Czy rozpoznają swoich?",
    "Czy rytm zdradza, kto klika?",
    "Na Karaibach badacze znaleźli cechy wspólne w kodach kaszalotów z jednego klanu. W niektórych typach kod zauważyli także różnice między osobnikami.",
    "Rytm 1+1+3 może pomagać rozpoznać członka klanu. To hipoteza. Nie wiemy, czy kaszaloty mają odpowiedniki naszych imion.",
    "Gero i in. (2016)",
    "https://pubmed.ncbi.nlm.nih.gov/26909165/",
  ],
  [
    "Czym różnią się rytmy?",
    "Pięć kliknięć na dwa sposoby",
    "W obu nagraniach poniżej detektor znalazł pięć kliknięć. W pierwszym ostatnie trzy padają szybko po sobie. W drugim przerwy są prawie równe. Posłuchaj z zamkniętymi oczami.",
    "Badacze opisują rytm i tempo osobno. Możesz wystukać ten sam rytm dwa razy wolniej, jeśli wydłużysz każdą przerwę dwukrotnie.",
    "Sharma i in. (2024)",
    "https://www.nature.com/articles/s41467-024-47221-8",
  ],
  [
    "Czy możemy odpowiedzieć?",
    "Czy 1+1+3 znaczy „cześć”?",
    "Nie znamy takiego tłumaczenia. Gdy kaszaloty wymieniają kody, czasem zmieniają długość serii lub dodają kliknięcie. Badacze porównują te zmiany z tym, co dzieje się w grupie.",
    "W CodaLab możesz porównać swój rytm z nagraniem. Twoje kliknięcia pozostają w przeglądarce. Żaden sygnał nie trafia do oceanu.",
    "Project CETI o badaniach nad kodami",
    "https://www.projectceti.org/blog-posts/sperm-whale-phonetic-alphabet-proposed-for-the-first-time",
  ],
];
function science({
  library,
  action,
  icon,
  listen,
  stop,
  fileAudio,
  track,
  animate,
}) {
  $("#experience").innerHTML =
    `<div class="ask-science"><div class="questions"><div class="eyebrow">Co wiemy z badań?</div>
 ${research.map(([label], i) => `<button data-question="${i}">${label}${icon("next")}</button>`).join("")}</div>
 <div id="answer" aria-live="polite"></div></div>
 <div class="line tail">${action("Symulacja wymiany sygnałów", "#rozmowy")}${action("Wystukaj własny rytm", "#porozmawiaj/eksperyment")}</div>`;
  const clips = ["dswp-8", "dswp-87"]
    .map((id) => library.find((m) => m.id === id))
    .filter((m) => m?.trains?.length);
  function answer(i) {
    stop();
    document
      .querySelectorAll("[data-question]")
      .forEach((b) =>
        b.setAttribute("aria-pressed", Number(b.dataset.question) === i),
      );
    const [, title, body, note, source, url] = research[i];
    $("#answer").innerHTML =
      `<h2>${title}</h2><p>${body}</p><p>${note} <a href="${url}" target="_blank" rel="noopener">${source} ↗</a></p>
 ${clips.length ? `<div class="ear"><small>Nagrania z Dominiki · tempo 0,5×</small>${clips.map((m) => `<div><button class="small">${icon("play")}${m.id === "dswp-8" ? "1+1+3" : "5R"}</button>${track(m.trains[0], m.duration_s)}</div>`).join("")}</div>` : ""}`;
    document.querySelectorAll(".ear button").forEach((btn, j) => {
      const m = clips[j];
      btn.onclick = () =>
        listen(
          btn,
          () => fileAudio(m.id, "raw"),
          animate(btn.parentNode, m.duration_s),
          0.5,
        );
    });
  }
  document
    .querySelectorAll("[data-question]")
    .forEach((b, i) => (b.onclick = () => answer(i)));
  answer(2);
}

// Map the recorded and tapped sequences to the same horizontal scale.
function timeline(times) {
  const first = times[0],
    span = times.at(-1) - first;
  return times.map((t) => 0.04 + (0.92 * (t - first)) / span);
}
async function clipAudio(fileAudio, id, first, last) {
  const source = await fileAudio(id, "raw"),
    sr = source.sampleRate;
  const start = Math.max(0, Math.floor(sr * (first - 0.1)));
  const end = Math.min(source.length, Math.ceil(sr * (last + 0.16)));
  const clip = new AudioBuffer({
    length: end - start,
    numberOfChannels: 1,
    sampleRate: sr,
  });
  clip.copyToChannel(source.getChannelData(0).subarray(start, end), 0);
  return clip;
}
function experiment({
  library,
  icon,
  action,
  listen,
  stop,
  track,
  animate,
  impulses,
  fileAudio,
}) {
  const counts = [
    ...new Set(library.flatMap((m) => (m.trains || []).map((ts) => ts.length))),
  ].sort((a, b) => a - b);
  if (!counts.length) {
    $("#experience").innerHTML =
      `<h2>Brakuje nagrań do porównania</h2><p>Sprawdź połączenie lub pobierz dane do lokalnej biblioteki i uruchom serwer ponownie.</p>${action("Przejdź do opowieści", "#porozmawiaj/wyobraznia")}`;
    return;
  }
  $("#experience").innerHTML =
    `<div class="line tap-title"><h2>Jak brzmi Twój rytm?</h2>
 <label>Liczba kliknięć <select id="tap-count">${counts.map((n) => `<option ${n === 5 ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
 <p>Stukaj w pole albo naciskaj spację. Po ostatnim uderzeniu znajdziemy najbardziej podobną serię w nagraniach. Przerwa dłuższa niż 5 sekund rozpoczyna nową serię.</p>
 <button id="tap-key">${icon("tap")}<span>Stuknij tutaj</span><span id="meter"></span></button>
 <div class="line tap-tools"><span id="progress" role="status"></span><button id="restart">Od nowa ↺</button></div>
 <div id="found" aria-live="polite"></div>
 <div class="line tail">${action("Wróć do badań", "#porozmawiaj/nauka")}${action("Poznaj Mirę", "#porozmawiaj/wyobraznia")}</div>`;
  const key = $("#tap-key"),
    count = $("#tap-count"),
    result = $("#found");
  const taps = [];
  function progress() {
    $("#meter").innerHTML = Array.from(
      { length: +count.value },
      (_, i) => `<i class="${i < taps.length ? "hit" : ""}"></i>`,
    ).join("");
    $("#progress").textContent = `Kliknięcia · ${taps.length} / ${count.value}`;
  }
  function clear() {
    stop();
    taps.length = 0;
    progress();
    result.replaceChildren();
    key.querySelector("span").textContent = "Stuknij tutaj";
  }
  function tap() {
    if (taps.length === +count.value) clear();
    const now = performance.now() / 1000;
    if (taps.length && now - taps.at(-1) < 0.04) return;
    if (taps.length && now - taps.at(-1) > 5) clear();
    taps.push(now);
    progress();
    if (taps.length !== +count.value) return;
    key.querySelector("span").textContent = "Zacznij nowy rytm";
    const ranked = nearestTrains(library, taps);
    if (!ranked.length) {
      result.textContent = "Spróbuj innej liczby kliknięć.";
      return;
    }
    const { meta, times, overlap } = ranked[0];
    const start = times[0],
      last = times.at(-1),
      offset = Math.max(0, start - 0.1);
    const score = (100 * overlap).toFixed(1).replace(".", ",");
    const mine = taps.map((t) => t - taps[0] + 0.1);
    const clipName =
      (meta.collection === "watkins" ? "Watkins" : "Dominika") +
      " · " +
      meta.file;
    result.innerHTML = `<div class="line"><h3>${clipName}</h3><strong>Podobieństwo · ${score}%</strong></div>
 <p>${ranked.length === 1 ? "W bibliotece jest tylko jedna seria o tej długości." : "Porównane serie · " + ranked.length + ". Pokazujemy najbliższy wynik."} Porównujemy proporcje przerw. Wynik nie mówi, co znaczy sygnał.</p>
 <div class="ear"><div><button class="small" id="mine">${icon("play")}Twój rytm</button>${track(timeline(mine), 1)}</div>
 <div><button class="small" id="theirs">${icon("play")}Nagranie</button>${track(timeline(times), 1)}</div></div>
 <p class="fine">Twój rytm odtwarzamy sztucznymi impulsami, a nagranie w tempie 0,5×. Na obu osiach wyrównaliśmy pierwsze i ostatnie kliknięcie.</p>
 ${action("Zobacz całe nagranie", "#posluchaj/" + meta.id)}`;
    function compare(id, load, first, span, rate) {
      const btn = $(id),
        paint = animate(btn.parentNode, 1);
      btn.onclick = () =>
        listen(
          btn,
          load,
          (t) =>
            paint(
              t < 0
                ? -1
                : Math.max(0, Math.min(1, 0.04 + (0.92 * (t - first)) / span)),
            ),
          rate,
        );
    }
    compare("#mine", () => impulses(mine), 0.1, mine.at(-1) - 0.1, 1);
    compare(
      "#theirs",
      () => clipAudio(fileAudio, meta.id, start, last),
      start - offset,
      last - start,
      0.5,
    );
    if (result.getBoundingClientRect().bottom > innerHeight)
      result.scrollIntoView({ block: "nearest" });
  }
  key.onclick = tap;
  document.onkeydown = (e) => {
    if (
      e.code !== "Space" ||
      e.target.matches("input,select,a,button:not(#tap-key)")
    )
      return;
    e.preventDefault();
    if (!e.repeat) tap();
  };
  count.onchange = () => {
    clear();
    key.focus({ preventScroll: true });
  };
  $("#restart").onclick = () => {
    clear();
    key.focus({ preventScroll: true });
  };
  progress();
}

// Short original scenes, each with a keyword cue and two suggested follow-ups.
const scenes = {
  name: [
    "Jak masz na imię?",
    /imie|imion|nazywasz|nazwal|przedstaw/,
    "Tutaj nazywam się Mira. To imię pożyczyłam od ludzi. Gdy wracam do swoich, wystarczy czasem, że jedna z nas zacznie znajomy rytm. A jak mam poznać ciebie, kiedy wrócisz?",
    "voice",
    "family",
  ],
  age: [
    "Co pamiętasz sprzed 50 lat?",
    /ile (masz|lat|zyj)|\bwiek\b|star[ao]|mlod|50 lat|zyjesz|urodz|dziecin|wspom|pamietasz/,
    "Mam pięćdziesiąt lat. Wciąż pamiętam pierwszą falę, która przelała mi się przez grzbiet. Trzymałam się tak blisko mamy, że kiedy nabierała powietrza, słyszałam najpierw jej oddech, a dopiero później swój.",
    "mother",
    "noise",
  ],
  mother: [
    "Poznasz głos mamy?",
    /mam(y|e|a|us)|matk|rodzic/,
    "W tej opowieści rozpoznałabym ją nawet wśród stu głosów. Robiła króciutką przerwę przed ostatnim kliknięciem. Jako mała zawsze wchodziłam jej wtedy w słowo.",
    "joke",
    "family",
  ],
  family: [
    "Z kim pływasz?",
    /rodzin|przyjac|stado|stadzie|grup|blisk|kim ply|dzieci|ciel|opieku|siostr/,
    "Z siostrami i ich małymi. Kiedy jedna z nas schodzi na polowanie, druga zostaje blisko cielęcia. Opowiem ci, jak pewnego dnia moja siostrzenica próbowała zanurkować za mną.",
    "calf",
    "food",
  ],
  calf: [
    "Co zrobiła mała?",
    /siostrzen|mal(a|ut)|ciele|nauczy|zrobila/,
    "Zeszła kawałek w dół, po czym zawróciła jak bąbelek powietrza. Kiedy wypłynęłam, czekała na mnie. Powtórzyła mój rytm i dodała kliknięcie. Do dziś zastanawiam się, czy mnie przedrzeźniała.",
    "joke",
    "voice",
  ],
  dark: [
    "Jak widzisz w ciemności?",
    /widzi|ciemn|echo|orient|oczy|wyglada swiat|sonar/,
    "Klikam i czekam. Jedno echo wraca niemal od razu. Drugie jest słabsze, spóźnia się i przy każdym kliknięciu przesuwa w bok. Gdybyś zamknął oczy, jak opisałbyś mi odległość samym dźwiękiem?",
    "food",
    "deep",
  ],
  food: [
    "Na co polujesz?",
    /poluj|jedze|\bjesz\b|jadasz|zywisz|glod|kalmar|kalmarnic|osmior|zdobycz|ryb/,
    "Dziś tropiłam kałamarnicę. Gdy już prawie ją dogoniłam, jej echo nagle skręciło i zostałam sama z wielką, pustą wodą. Za drugim razem byłam szybsza.",
    "strange",
    "dark",
  ],
  deep: [
    "Czy boisz się głębin?",
    /gleb|nurku|zanurz|boisz|strach|cisnien|2000|bezpiecz/,
    "Znam drogę w dół lepiej niż ty drogę do mojego domu. Najbardziej niezwykły jest powrót. W pewnej chwili czerń robi się granatowa i wiem, że zaraz zaczerpnę powietrza.",
    "surface",
    "strange",
  ],
  strange: [
    "Co najdziwniejszego spotkałaś?",
    /dziwn|niesamow|stworze|potwor|spotkal|niezwyk/,
    "Pewnej nocy obok mnie płynęło coś, co znikało raz po raz. Za każdym razem, gdy poruszałam ogonem, wracało. W końcu zrozumiałam, że gonię własny cień w świetle księżyca.",
    "dream",
    "surface",
  ],
  place: [
    "Masz ulubione miejsce?",
    /miejsce|\bdom\b|gdzie|wysp|dominik|podroz|plyniesz|mieszk/,
    "Przy wyspie, gdzie dno nagle opada, a fale odbijają się od skał. Rozpoznałabym ten brzeg po samym szumie. Lubię tam wracać o świcie.",
    "age",
    "noise",
  ],
  surface: [
    "Co jest nad wodą?",
    /powierzch|nad wod|ponad|nieb|gwiazd|ladzie/,
    "Kiedy wypływam, przez chwilę słyszę dwa światy. Pod spodem moje siostry, a nad głową deszcz. Czy wy na lądzie też potraficie usłyszeć, z której strony idzie ulewa?",
    "human",
    "place",
  ],
  joke: [
    "Czy umiecie żartować?",
    /zart|humor|smiej|baw|zabaw|przyjemnosc|przedrzezn/,
    "Raz zaczęłam serię, którą wszystkie znamy, i urwałam ją tuż przed końcem. Trzy siostry dokończyły ją jednocześnie. Przez resztę dnia żadna nie pozwoliła mi skończyć.",
    "voice",
    "calf",
  ],
  dream: [
    "O czym śnisz?",
    /sni|snow|sen\b|marz|spisz|spi[ae]|zasyp|sny/,
    "W moim ulubionym śnie klikam raz, a echo wraca dopiero po wielu latach. Brzmi zupełnie jak ja, kiedy byłam mała. Czasem po przebudzeniu próbuję je powtórzyć.",
    "age",
    "future",
  ],
  future: [
    "Jak wyobrażasz sobie przyszłość?",
    /przysz|jutro|wyobraz|nadziej/,
    "Chciałabym, żeby za kolejne pięćdziesiąt lat mała z naszej rodziny mogła tu usłyszeć swoją matkę z tak daleka, jak ja słyszałam swoją.",
    "noise",
    "help",
  ],
  death: [
    "Czy boisz się śmierci?",
    /smier|umier|odchod|teskn|samot|smut|strat/,
    "Czasem po znajomym rytmie zostaje cisza. Wtedy najbardziej chcę podpłynąć do sióstr. W tej historii to właśnie bliskość pomaga mi przetrwać długą noc.",
    "family",
    "dream",
  ],
  human: [
    "Co myślisz o ludziach?",
    /ludzi|ludzmi|czlowiek|czlowiekow|kim jestesmy|kim dla|kim sa|o nas/,
    "Najpierw poznaję was po silnikach. Ale raz łódź ucichła i ktoś opuścił do wody mały przedmiot na kablu. Długo czekałam, aż się odezwie. Czy on tylko słuchał?",
    "contact",
    "noise",
  ],
  noise: [
    "Czy ocean był kiedyś cichszy?",
    /halas|statek|statk|lodz|silnik|cisz|cich|glosn|ocean/,
    "Pamiętam poranki, gdy między dwoma oddechami słyszałam daleką rodzinę. Dzisiaj czasem całe to miejsce wypełnia warkot. Kiedy odpływa, pierwsza odzywa się najmłodsza z nas.",
    "help",
    "family",
  ],
  help: [
    "Co możemy dla was zrobić?",
    /pomoc|pomag|zrobic|chron|zrozumieli|ratow|prosba|zyczeni/,
    "Zostawcie nam trochę ciszy. I zanim spróbujecie odpowiedzieć, posłuchajcie do końca. Może w tym, co bierzecie za przerwę, słychać kogoś bardzo daleko.",
    "ask",
    "contact",
  ],
  voice: [
    "Czy macie różne języki?",
    /klan|akcent|dialekt|glos|rodzaj|jezyk|rytm|klik|kod[aye]|dzwiek|porozum|mowi|rozmaw/,
    "Bywają spotkania, na których słyszę znajomą liczbę kliknięć, ale pauzy wypadają zupełnie gdzie indziej. Trochę jak wtedy, gdy ktoś nuci po swojemu melodię z twojego dzieciństwa.",
    "joke",
    "mother",
  ],
  contact: [
    "Próbujesz nas rozszyfrować?",
    /rozszyfr|rozumiesz|kontakt|hydrofon|tlumacz|sluchal|uslysz|slyszysz/,
    "Od kiedy usłyszałam waszą łódź, nurtuje mnie jedno. Zawsze najpierw warczy, potem milknie, a dopiero wtedy zaczynacie słuchać. Czy ta cisza to wasze powitanie?",
    "ask",
    "human",
  ],
  ask: [
    "O co zapytałabyś człowieka?",
    /zapyt|pytan|ciekaw|wiedziec/,
    "Kiedy wchodzisz do wody i zanurzasz uszy, jaki dźwięk lądu zabierasz ze sobą w pamięci? Ja zabrałabym oddech mojej siostry.",
    "surface",
    "family",
  ],
  hello: [
    "Jak się dziś czujesz?",
    /czesc|hej|witaj|dzien dobry|jak sie (czujesz|masz)|co slychac|kim jestes/,
    "Dobrze, że jesteś. Właśnie wróciłam z głębi i teraz unoszę się obok rodziny. Masz chwilę? Mogę opowiedzieć ci, co dzisiaj usłyszałam.",
    "dark",
    "family",
  ],
  bye: [
    "Do zobaczenia!",
    /do widzenia|do zobaczenia|zegnaj|dziek|dobranoc|^pa\b/,
    "Zostawię ci na pożegnanie dwie długie przerwy i trzy szybkie kliknięcia. Kiedy znowu otworzysz tę opowieść, będę tu na ciebie czekać.",
    "hello",
    "dream",
  ],
};
export function topicFor(text) {
  const cleaned = text
    .toLowerCase()
    .replaceAll("ł", "l")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
  const exact = Object.keys(scenes).find(
    (key) => scenes[key][0].toLowerCase() === text.trim().toLowerCase(),
  );
  return (
    exact || Object.keys(scenes).find((key) => scenes[key][1].test(cleaned))
  );
}
function story({ action, icon }) {
  $("#experience").innerHTML =
    `<div class="line story-head"><h2>Mira, 50 lat</h2><button id="restart">Nowa rozmowa ↺</button></div>
 <p class="fiction">Fikcja literacka · Mira to wymyślona samica kaszalota. Jej słowa nie są tłumaczeniem kliknięć.</p>
 <div id="thread" role="log" aria-label="Wyobrażona rozmowa z Mirą" tabindex="0"></div>
 <div id="prompts"></div>
 <form id="say"><input required type="text" autocomplete="off" maxlength="240" aria-label="Pytanie do Miry" placeholder="O co chcesz zapytać Mirę?"><button class="small" type="submit">Wyślij ${icon("arrow")}</button></form>
 <p class="fine">Mira dobiera napisane wcześniej odpowiedzi po słowach kluczowych. Pytania pozostają w tej karcie.</p>
 <div class="line tail">${action("Co wiemy z badań?", "#porozmawiaj/nauka")}${action("Wystukaj rytm", "#porozmawiaj/eksperyment")}</div>`;
  const thread = $("#thread"),
    prompts = $("#prompts"),
    input = $("#say input");
  let last;
  const seen = new Set();
  function write(text, mine = false) {
    const row = document.createElement("div"),
      name = document.createElement("small");
    name.textContent = mine ? "Ty" : "Mira · fikcja";
    row.className = mine ? "yours" : "mira";
    row.append(name, document.createTextNode(text));
    thread.append(row);
    thread.scrollTop = thread.scrollHeight;
  }
  function suggest(keys) {
    prompts.replaceChildren();
    const extra = Object.keys(scenes).filter(
      (k) => !seen.has(k) && k !== "bye" && k !== "hello",
    );
    for (const key of [...new Set([...keys, ...extra])].slice(0, 3)) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = scenes[key][0];
      b.onclick = () => ask(b.textContent, key);
      prompts.append(b);
    }
  }
  function ask(text, key) {
    write(text, true);
    if (!key) {
      write(
        last === "ask"
          ? "Zachowam ten dźwięk w naszej opowieści. A teraz wybierz, dokąd popłyniemy."
          : "Nie znam jeszcze odpowiedzi na to pytanie. Spróbuj zapytać o mój dom, rodzinę albo sny.",
      );
      suggest(["place", "family", "dream"]);
      last = null;
    } else {
      const [, , reply, a, b] = scenes[key];
      write(reply);
      seen.add(key);
      last = key;
      suggest([a, b]);
    }
  }
  function reset() {
    last = null;
    seen.clear();
    thread.replaceChildren();
    input.value = "";
    write(
      "Jestem Mira. Mam pięćdziesiąt lat i właśnie wynurzyłam się u brzegu Dominiki. Zanim znów zanurkuję, o co chcesz mnie zapytać?",
    );
    suggest(["age", "dark", "contact"]);
  }
  $("#say").onsubmit = (e) => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    ask(text, topicFor(text));
    input.focus({ preventScroll: true });
  };
  $("#restart").onclick = reset;
  reset();
}
