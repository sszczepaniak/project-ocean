# Project Ocean — Obserwatorium Oceaniczne i katalog repozytoriów

- **Demo online (GitHub Pages):** https://sszczepaniak.github.io/project-ocean/
- **Repozytorium:** https://github.com/sszczepaniak/project-ocean

Workspace projektu naukowo-wizualizacyjnego **Project Ocean**. Interaktywna wersja statyczna dla GitHub Pages znajduje się w katalogu `docs/` (snapshot danych wygenerowany z pełnej bazy SQLite i repozytoriów źródłowych przez `scripts/build_pages.py`). Pełne 13 repozytoriów źródłowych (~2,4 GB, wykluczone w `.gitignore`) można pobrać lokalnie skryptem `./scripts/setup_repos.sh`.

## CodaLab · Jak rozmawiają kaszaloty?

**[Otwórz CodaLab w przeglądarce](https://sszczepaniak.github.io/project-ocean/codalab/)** · 100 nagrań z Dominiki, atlas rytmów, pięć ćwiczeń i laboratorium. Do analizy własnych plików WAV lub odsłuchu pięciu dodatkowych nagrań Watkins użyj wersji lokalnej.

[**CodaLab**](sperm-whale-coda-pipeline/) pozwala posłuchać kaszalotów i zobaczyć, jak przerwy między kliknięciami tworzą rytm. Porównaj nagrania 8.wav i 87.wav z Dominiki. W obu detektor znalazł pięć kliknięć. W pierwszym ostatnie trzy padają szybciej, w drugim odstępy są niemal równe.

[Wyniki analizy 105 nagrań](sperm-whale-coda-pipeline/#results-on-real-audio) · [Spektrogram z detekcjami](sperm-whale-coda-pipeline/docs/figures/spectrogram_comparison.png) · [Źródła nagrań](sperm-whale-coda-pipeline/data/README.md)

[Porozmawiaj z kaszalotem](https://sszczepaniak.github.io/project-ocean/codalab/#porozmawiaj) — poznaj ustalenia badaczy, wystukaj rytm i znajdź podobne nagranie albo zadaj pytanie Mirze w fikcyjnej rozmowie.

### Uruchomienie CodaLab na macOS i Linuksie

Zacznij w głównym katalogu repozytorium. Potrzebujesz Pythona 3.11 lub nowszego i programu `curl`. Skrypt pobierze osobno nagrania oraz dane referencyjne (około 27 MB). Nie musisz pobierać katalogu `repos/`.

```bash
cd sperm-whale-coda-pipeline
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python scripts/download_data.py
python web/server.py
```

Otwórz [CodaLab na swoim komputerze](http://127.0.0.1:8787/). Ta wersja korzysta z lokalnego serwera Pythona. Demo Obserwatorium na GitHub Pages działa niezależnie.

## Struktura katalogów

```text
project-ocean/
├── README.md
├── sperm-whale-coda-pipeline/  # CodaLab, detektor kliknięć, klasyfikacja rytmów i testy
├── app/
│   ├── build_db.py
│   ├── server.py
│   ├── data/ocean_turtles.db
│   ├── loaders/                # Ładowanie danych CETI, Bioakustyki PAM i Robotyki (Python 3.9 stdlib)
│   └── static/                 # Interfejs webowy (HTML/CSS/JS + lokalny Chart.js i Leaflet)
├── scripts/
│   ├── setup_repos.sh          # Pobiera wszystkie 13 repozytoriów źródłowych do repos/
│   ├── build_pages.py          # Buduje statyczny bundle GitHub Pages w docs/
│   └── static-adapter.js       # Adapter API po stronie przeglądarki dla GitHub Pages
├── docs/                       # Wygenerowana wersja statyczna dla GitHub Pages
├── tests/                      # Testy jednostkowe, API oraz E2E w przeglądarce headless Chrome
└── repos/
    ├── 01-ceti-whale-ai/
    │   ├── wham
    │   ├── coda-vowel-phonology
    │   ├── whale-tag-embedded
    │   └── data-ingest
    ├── 02-bioacoustics-pam/
    │   ├── PAMGuard
    │   ├── pypamguard
    │   ├── Triton
    │   └── Wheres-Whaledo
    ├── 03-marine-robotics/
    │   ├── Awesome_Marine_Robots
    │   └── ROV-Ricketts-ros2
    └── 04-sea-turtles/
        ├── SeaTurtleModelingFramework
        ├── dataset-seaturtle-swio-2021
        └── turtle_tracker
```

---

## Przegląd modułów dashboardu (4 obszary Project Ocean)

Zintegrowana aplikacja webowa w `app/` udostępnia lokalny serwer REST API (`app/server.py`) oraz interfejs eksploracyjny z górnym przełącznikiem obszarów (`#area-switcher`) dla wszystkich 4 filarów repozytoriów:

1. **Żółwie morskie** (`app/data/ocean_turtles.db` z `dataset-seaturtle-swio-2021` i `SeaTurtleModelingFramework`) — 5 zakładek:
   - **Przegląd:** KPI populacji i telemetrii (98 642 nurkowań SWIO, 37 tagów IoT, 14 bramek LoRaWAN, 17 702 obserwacji *Caretta caretta*), przełączana mapa offline (SWIO / Morze Śródziemne) oraz wykresy biometrii i sezonowości.
   - **Profile Nurkowania SWIO:** filtrowanie po wyspie, osobniku, porze dnia i głębokości, 20-punktowa krzywa głębokości nurkowania (SVG + histogram `diveDeepHisto`), oś czasu, rytm dobowy UTC i wykres głębokość vs czas trwania.
   - **Siedliska Śródziemnomorskie + model ML:** mapa tras satelitarnych z inspekcją słupa wody 0–100 m, statystyki *Coastal vs Pelagic* / *Presence vs Absence* (test Welcha, Cohen *d*) oraz interaktywny symulator przydatności siedliska (regresja logistyczna L2).
   - **Telemetria IoT & Bramki:** mapa bramek LoRaWAN i tagów, krzywe spadku napięcia baterii (próg 3,60 V), wykres RSSI vs SNR oraz sortowalna tabela strat pakietów.
   - **Eksplorator & Eksport:** paginowany podgląd tabel SQLite z eksportem przefiltrowanych danych do `CSV` i `JSON`.
2. **Project CETI** (`repos/01-ceti-whale-ai`):
   - Eksplorator fonologii kod kaszalotów (`coda-vowel-phonology/codamd.csv` + `codasp.csv`, 1 375 kod) z filtrami po osobniku, typie kody, samogłosce ręcznej (`handv`), auto-samogłosce (`autov`) i sortowaniem.
   - Analiza koartykulacji (`focal-coarticulation-metadata.csv`, 1 097 par `aa`/`ai`/`ia`/`ii` z rozrzutem szczytów spektralnych `F1`/`F2`).
   - Karty architektury podrepozytoriów: konfiguracje promptów `wham` (VampNet), specyfikacja sprzętowa tagu `whale-tag-embedded` (3-kanałowy hydrofon 96 kHz, czujniki) oraz komendy CLI `data-ingest`.
3. **Bioakustyka PAM** (`repos/02-bioacoustics-pam`):
   - Katalog **44 nagrań WAV** (`PAMGuard`, `Triton`), odtwarzacz HTML5 `<audio>` ze streamingiem HTTP `Range` (`200`/`206`/`416`), obwiednia sygnału oraz oknowy spektrogram STFT (okno Hanna, `NFFT=256`, skala dB) obliczany w czystym Pythonie 3.9.
   - Parser binarny **40 plików `.pgdf`** (odczyt nagłówka, stopki i próbek znaczników czasu chunków metodą `seek()`, bez ładowania całych plików do pamięci).
   - Znormalizowany eksplorator **7 zbiorów detekcji ML** (`YOLO`, `Ketos`, `Koogu`, `DelphinID`, `Generic`) z filtrem minimalnej pewności (`score`) oraz mapa offline **113 stacji CalCOFI** u wybrzeży Kalifornii.
4. **Robotyka morska** (`repos/03-marine-robotics`):
   - Interaktywna przeglądarka 3D na czystym `<canvas>` (obrót myszką, przybliżanie, tryb wireframe, cieniowanie Lamberta) dla **136 siatek `.obj`/`.stl`** (plus informacja o 1 pliku `.dae`) z odczytem liczby wierzchołków, ścian i wymiarów BBox.
   - Karty **3 pojazdów MBARI** (`RICKETTS`, `LRAUV`, `MOLA_AUV`), **7 światów symulacyjnych Stonefish** (współrzędne NED, gęstość wody, typ Jerlova, fale, kaustyka, prądy, obiekty), **19 klas semantycznych** (paleta RGB), tabela materiałów fizycznych oraz katalog linków `Awesome_Marine_Robots`.

---

## Instrukcja uruchomienia aplikacji i testów

### Wymagania
- **Python 3.9+** (wyłącznie biblioteka standardowa Pythona — brak wymaganych zewnętrznych paczek w runtime; wszystkie biblioteki frontendowe `chart.umd.min.js` oraz `leaflet.{js,css}` są zlokalizowane lokalnie w `app/static/vendor/`, a mapy działają w pełni offline).
- *(Opcjonalnie do testów E2E przeglądarki)* **Google Chrome** w ścieżce systemowej macOS (`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`).

### 0. Odtworzenie repozytoriów źródłowych i bazy SQLite (po sklonowaniu)

```bash
./scripts/setup_repos.sh
python3 app/build_db.py
```

### 1. Uruchomienie aplikacji webowej (pełny backend lokalny)

```bash
python3 app/server.py --host 127.0.0.1 --port 8765
```

Po uruchomieniu otwórz w przeglądarce adres:

```text
http://127.0.0.1:8765
```

*(Opcjonalnie)* Odświeżenie modeli **Random Forest + GroupKFold** oraz statycznej wersji pod GitHub Pages (`docs/`):

```bash
python3 scripts/fetch_coastlines.py
.venv/bin/python3 scripts/train_habitat_models.py
python3 scripts/build_pages.py
```

### 2. Uruchomienie testów automatycznych

Pełen zestaw testów jednostkowych loaderów, testów integracyjnych REST API oraz testu E2E w headless Chrome (`tests/test_loaders.py`, `tests/test_api.py`, `tests/test_browser_e2e.py`):

```bash
python3 -m unittest discover -s tests -v
```

## Zestawienie wszystkich repozytoriów

| Kategoria | Repozytorium | Ścieżka lokalna | Rozmiar | Główny stack | Gotowe dane / notatniki / zasoby |
| --- | --- | --- | ---: | --- | --- |
| 1. Project CETI | `wham` | `repos/01-ceti-whale-ai/wham` | 80M | Python (PyTorch / VampNet, Gradio) | Notatnik `wham/embedding/centroids.ipynb`, `data/generate_beeps.sh`, moduły `embedding/`, `finetuning/`, `generation/` |
| 1. Project CETI | `coda-vowel-phonology` | `repos/01-ceti-whale-ai/coda-vowel-phonology` | 764K | Jupyter Notebook / R | `coda-click-mismatches.ipynb`, `PhonologyCodaVowel.R`, 3 pliki CSV (`codamd.csv`, `codasp.csv`, `focal-coarticulation-metadata.csv`) |
| 1. Project CETI | `whale-tag-embedded` | `repos/01-ceti-whale-ai/whale-tag-embedded` | 3.3M | C / Debian / Docker / QEMU | Pakiet `packages/ceti-tag-data-capture` (w tym `FPGA_v2p1`, `src`, `ipc`, `lib`, `tests`, `config`) |
| 1. Project CETI | `data-ingest` | `repos/01-ceti-whale-ai/data-ingest` | 276K | Python (CLI, AWS S3, Spark) | Pakiet `ceti/` (`cli.py`, `whaletag.py`, `general_offload.py`, `s3upload.py`, `spark/`), `general_offload.sh` |
| 2. Bioakustyka (PAM) | `PAMGuard` | `repos/02-bioacoustics-pam/PAMGuard` | 1.0G | Java (v2.02.13) | 39 plików `.wav`, 14 `.mat`, 8 `.csv`, 6 archiwów `.zip` z modelami ML (`DelphinID`, `Koogu`, `YOLO`, `PamZip`), moduł `src/rawDeepLearningClassifier` |
| 2. Bioakustyka (PAM) | `pypamguard` | `repos/02-bioacoustics-pam/pypamguard` | 282M | Python (`pip install pypamguard`) | 40 przykładowych binarnych plików `.pgdf` w `tests/dataset/` (m.in. `clipgenerator`, `ais`, `ishmael`) |
| 2. Bioakustyka (PAM) | `Triton` | `repos/02-bioacoustics-pam/Triton` | 114M | MATLAB + Python | `Extras/humpback.wav`, 4 syntetyczne WAV/XWAV, `GRIDONE_1D_140-110W_20-50N.nc` (batymetria), `CalCofiSpeciesLegend.tif`, 5 CSV, 9 MAT, 22 Remory |
| 2. Bioakustyka (PAM) | `Wheres-Whaledo` | `repos/02-bioacoustics-pam/Wheres-Whaledo` | 6.0M | MATLAB | GUI (`whereswhaledo.m`, `gui/`), podręcznik `manual/WheresWhaledo_UserManual.pdf`, 30 plików `.mat` (kalibracje zespołów hydrofonów `SOCAL_*`), `template_encounters.csv` |
| 3. Robotyka morska | `Awesome_Marine_Robots` | `repos/03-marine-robotics/Awesome_Marine_Robots` | 132K | Markdown | Katalog symulatorów ROS/ROS2/Gazebo/Unity (`VRX`, `uuv_simulator`, `ArduPilot Gazebo`, `asv_sim`) i zbiorów CV morskich |
| 3. Robotyka morska | `ROV-Ricketts-ros2` | `repos/03-marine-robotics/ROV-Ricketts-ros2` | 586M | C++ / Python / ROS 2 Jazzy / Stonefish | 140 siatek `.obj`, 33 `.stl`, 1 `.dae`, 34 sceny `.scn`, 6 `.xacro`; roboty `MOLA_AUV`, `RICKETTS`, `LRAUV`; 7 światów podwodnych |
| 4. Żółwie morskie | `SeaTurtleModelingFramework` | `repos/04-sea-turtles/SeaTurtleModelingFramework` | 36M | Python (Random Forest, `BayesSearchCV`) | `input/presence/features.xlsx` (7,9 MB), `input/absence/features.xlsx` (9,5 MB), pipeline `src/main/{run,train,analysis}.py` |
| 4. Żółwie morskie | `dataset-seaturtle-swio-2021` | `repos/04-sea-turtles/dataset-seaturtle-swio-2021` | 318M | Python (pandas, scikit-learn, seaborn, influxdb-client) | 52 pliki `.csv` z danymi nurkowania młodych żółwi z SWIO (Europa, Mayotte, Aldabra, Reunion) + `output/` i skrypty `data_analysis_0..3.py` |
| 4. Żółwie morskie | `turtle_tracker` | `repos/04-sea-turtles/turtle_tracker` | 3.2M | Python (YOLOv5 / YOLOv8) | Moduły `detector/`, `classifier/`, `tracker/` (`TurtleTrackingPipeline.py`), `plotter/`, `data_handling/`, `ROS_README.md`, `turtles.yml` |

---

## Przegląd według filarów

### 1. Język wielorybów, AI i hardware (`01-ceti-whale-ai`)
- **`wham`** — model audio-to-audio (transformer na bazie VampNet, NeurIPS 2025) do syntezy i analizy kod kaszalotów oraz ekstrakcji embeddingów. Uwaga: wagi modelu należy pobrać oddzielnie z Zenodo (`doi:10.5281/zenodo.17633708`), a zbiór DSWP jest na Hugging Face (`orrp/DSWP`).
- **`coda-vowel-phonology`** — najbardziej gotowy do szybkiej wizualizacji zestaw na start: zawiera notatnik `coda-click-mismatches.ipynb`, skrypt `PhonologyCodaVowel.R`, dokumentację w `README.9t6qu.md` oraz 3 realne tabele CSV (`codamd.csv` — 44 KB, `codasp.csv` — 82 KB, `focal-coarticulation-metadata.csv` — 346 KB).
- **`whale-tag-embedded`** — kod obrazu embedded dla znaczników przyczepianych do wielorybów (`packages/ceti-tag-data-capture` z kodem C, obsługą FPGA `FPGA_v2p1`, IPC i testami).
- **`data-ingest`** — CLI `ceti` (`whaletag`, `general_offload`, `s3upload`) pobierający dane z tagów po Wi-Fi/SSH i ładujący je do AWS S3 pod dalsze przetwarzanie w Apache Spark.

### 2. Akustyka podwodna i bioakustyka (`02-bioacoustics-pam`)
- **`PAMGuard`** (V2.02.13, GPL-3.0) — pełne źródła Javy wraz z bogatymi danymi testowymi pod deep learning w `src/test/resources/rawDeepLearningClassifier/` (m.in. nagrania `.wav` płetwala błękitnego i delfinów, wyniki detekcji `.csv`/`.mat`, archiwa modeli `.zip`). W `src/rawDeepLearningClassifier/dlClassification/` znajdują się integracje: `animalSpot`, `deepAcoustics`, `delphinID`, `genericModel`, `ketos`, `koogu`, `orcaSpot`, `yolo`, `archiveModel`.
- **`pypamguard`** — lekka biblioteka Python do parsowania binarnych plików `.pgdf` z PAMGuard. Zawiera 40 plików testowych `.pgdf` gotowych do natychmiastowego wczytania (`pypamguard.load_pamguard_binary_file(...)`).
- **`Triton`** — narzędzie MATLAB ze Scripps do długoterminowych spektrogramów (LTSA) i nagrań `.wav`/`.x.wav`. Zawiera gotowe nagranie humbaka (`Extras/humpback.wav`), siatkę batymetrii NetCDF (`Remoras/countCOFI/cmpt/GRIDONE_1D_140-110W_20-50N.nc`) oraz ponad 20 rozszerzeń `Remoras/` (m.in. `BlueWhaleBcall-Detector`, `SPICE-Detector`, `Ship-Detector`, `Soundscape-Metrics`, `Airgun-Detector`, `Tethys`).
- **`Wheres-Whaledo`** (v2.0) — MATLAB-owy pakiet TDOA/DOA do lokalizacji 3D kliknięć echolokacyjnych z 4-kanałowych macierzy hydrofonów; dołączony podręcznik PDF oraz gotowe macierze orientacji instrumentów `SOCAL_*`.

### 3. Robotyka morska (`03-marine-robotics`)
- **`Awesome_Marine_Robots`** — skondensowana lista startowa (`README.md`) z linkami do symulatorów ROS 2/Gazebo/Unity i zbiorów danych wizji komputerowej dla obiektów morskich.
- **`ROV-Ricketts-ros2`** — rozbudowana symulacja floty MBARI (`MOLA_AUV`, `ROV Doc Ricketts`, `LRAUV`) w **Stonefish + ROS 2 Jazzy**. Zawiera rozszerzony silnik w `thirdparty/stonefish_lib/`, wrapper `stonefish_ws/src/thirdparty/stonefish_ros2/`, gotowe siatki 3D (`.obj`/`.stl`/`.dae`) i **7 światów** w `stonefish_ws/src/ocean_sim/scenarios/worlds/`: `coral_reef.scn`, `hydrothermal.scn`, `midwater.scn`, `midwater_calm.scn`, `ocean.scn`, `open_water.scn`, `tank.scn`, a także modele obiektów (`black_smoker.scn`, `white_smoker.scn`, `gas_seep.scn`, `docking_station.scn`, `corals.scn`, `dinner_plate_jelly.scn`, `mooring_buoy.scn`).

### 4. Telemetria i monitoring żółwi morskich (`04-sea-turtles`)
- **`SeaTurtleModelingFramework`** — gotowy pipeline ML (Random Forest + `BayesSearchCV`) do modelowania siedlisk *Caretta caretta* w Morzu Śródziemnym. Zawiera kompletne pliki wejściowe `input/presence/features.xlsx` (7,9 MB) oraz `input/absence/features.xlsx` (9,5 MB).
- **`dataset-seaturtle-swio-2021`** — ogromny, rzeczywisty zbiór danych z bio-loggerów (projekt IOT, Ifremer/CNRS, 37 użytych tagów z 40). Gotowe pliki zbiorcze w `data/` (`iot_all_turtles_preproc.csv`, `iot_all_turtles_filtered.csv`, `iot_all_turtles_newfeatures.csv`, `iot_all_turtles_labelled.csv`, `tag_info_summary.csv`, `gw_info_summary.csv`) oraz statystyki w `output/` (`dive_behaviour_stats_summary_per_turtle.csv`, `iot_all_turtles_cleaned_only_outliers.csv` itp.).
- **`turtle_tracker`** — pipeline CV (YOLOv8 do detekcji/trackingu + YOLOv5 do klasyfikacji) do zliczania żółwi z drona (`tracker/TurtleTrackingPipeline.py`, `ROS_README.md`). Wagi modeli należy dostarczyć osobno.

---

## Najlepsze punkty startowe do aplikacji wizualizacyjno-monitoringowej

1. **Dashboard profili nurkowania i telemetrii żółwi** — na bazie realnych CSV z `dataset-seaturtle-swio-2021/data/` oraz `output/` (największy gotowy dataset szeregów czasowych bez konieczności pobierania dodatkowych wag).
2. **Interaktywny eksplorator fonologii i kod kaszalotów** — szybka wizualizacja danych z `coda-vowel-phonology` (`codamd.csv`, `codasp.csv`, `focal-coarticulation-metadata.csv`) z podziałem na osobniki, typy kod i „samogłoski” (`a`/`i`).
3. **Panel bioakustyki i spektrogramów** — wykorzystanie realnych nagrań `.wav` z `PAMGuard/src/test/resources/rawDeepLearningClassifier/` i `Triton/Extras/humpback.wav` oraz parsowanie detekcji `.pgdf` przez `pypamguard` i predykcji `.csv` z `DelphinID`/`Koogu`/`YOLO`.
4. **Mapa siedlisk *Caretta caretta*** — analiza i wizualizacja cech przybrzeżnych vs pelagicznych oraz predykcji Random Forest z `SeaTurtleModelingFramework/input/`.
5. **Podgląd 3D floty MBARI i scen oceanicznych** — wykorzystanie gotowych modeli `.obj`/`.stl`/`.dae` z `ROV-Ricketts-ros2` (np. MOLA AUV, ROV Doc Ricketts, rafa koralowa, kominy hydrotermalne).
