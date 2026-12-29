# Sperm whale coda detection & rhythm classification

A Python pipeline for finding short click trains in hydrophone recordings, measuring inter-click intervals (ICIs) and comparing their timing with sperm whale coda rhythms. Each proposed sequence links back to its source timestamps, including the clicks that the segmentation step rejected.

**Field example · Watkins 9420100L**

The detector retained 12 peaks in 17.34 seconds. Three four-click trains start at 1.299, 7.674 and 13.895 s. Each has two intervals near 0.27 s followed by one near 0.49 s. Orange markers show retained peaks. Both spectrograms use the same decibel scale.

![Waveform and paired STFTs of three repeated trains in Watkins 9420100L](docs/figures/spectrogram_comparison.png)

[Detection detail](docs/figures/click_detection.png) · [Measured intervals](docs/watkins_codas.csv) · [Executed notebook](notebooks/exploratory_analysis.ipynb) · [Data and attribution](data/README.md)

## Scientific question

Can a transparent energy detector isolate repeatable timing patterns in noisy recordings? Once the clicks have been located, how much of a published coda type can we recover from relative timing alone?

These are separate experiments. The audio study uses 105 real WAV files. The rhythm benchmark uses published interval measurements from Dominica with family labels. There is no assumed mapping between audio file numbers and reference rows.

## CodaLab · public demo

[Open CodaLab](https://sszczepaniak.github.io/project-ocean/codalab/) or [inspect the spectrogram for 8.wav](https://sszczepaniak.github.io/project-ocean/codalab/lab.html?clip=dswp-8). The public viewer loads precomputed results and 16-bit listening copies of [100 DSWP recordings](../docs/codalab/CREDITS.md). Lesson four uses DSWP 80.wav. The validation report covers the full local experiment. The five Watkins recordings and analysis of personal WAVs are available in the local version.

To refresh the GitHub Pages export, install the package, download the dataset, then run `python scripts/build_pages.py` from this subdirectory. Commit the generated `../docs/codalab/` with the source changes. The main Observatory has a separate build script.

### Talk to a sperm whale

The Polish [Porozmawiaj](https://sszczepaniak.github.io/project-ocean/codalab/#porozmawiaj) section combines three activities.

- **Fakty** pairs research questions and sources with recordings of two candidate five-click rhythms.
- **Eksperyment** ranks detected sequences of the same click count by overlap of normalized inter-click intervals. It plays the user's timing with synthetic clicks and the closest recorded excerpt at half speed. The score measures timing similarity only. It cannot establish meaning or the identity of a caller.
- **Wyobraźnia** is a fictional conversation with Mira, a 50-year-old sperm whale. The browser matches Polish keywords and suggested questions to prewritten scenes. The chat has no external model or message storage.

## CodaLab · local web viewer

Run the Polish-language viewer from the source checkout after installation and data download. On macOS, double-click [CodaLab.command](CodaLab.command) with the project virtual environment in place. On any supported platform, run the following command and open [CodaLab](http://127.0.0.1:8787/).

```bash
python web/server.py
```

The viewer reads stored detections from `docs/` and matches them with available WAVs using `data/metadata.csv`. Download all files with `python scripts/download_data.py` before starting the server for the full library and PCA view. With the demo download, the library contains two clips. The validation page always describes the published study results in this checkout.

Start in **Odkrywaj** to follow pulse markers in sync with field recordings. The opening example is DSWP 8.wav at half speed. Compare it with 87.wav using the next arrow. **Nagrania** offers search, original and filtered playback, and a link into the same file in [Laboratorium](http://127.0.0.1:8787/lab). Playback normalizes each file to aid listening, so volume changes do not measure noise reduction. Slowing playback also lowers pitch.

**Atlas rytmów** uses synthetic impulses at component-wise median intervals from DominicaCodas.csv. All six models span 1.6 seconds for comparison. Similar recordings are illustrative, without expert-confirmed labels. **Rozmowy** alternates two separate clips for a simulated exchange, falling back to atlas models if necessary. Neither the order nor the caller assignments are observations. Coda meanings remain unknown. The underwater illustration was AI-generated.

**Nauka** includes counting, identifying a rhythm, tapping it back, finding groups in noise and marking peaks. Tapping scores the overlap of normalized interval vectors, equivalent to one minus half their L1 distance. The peak exercise matches each mark at most once within 60 ms of a detector peak. These educational metrics do not estimate biological accuracy. Run the listening tests with `python -m pytest -q` after downloading audio. Run the scoring tests with `node --test tests/rhythm.test.mjs` on Node 22.12+.

In **Laboratorium**, use **Biblioteka nagrań** to choose a file on smaller screens. Click the spectrogram to seek, compare raw and filtered audio, or play one candidate from the table. Expand its row for individual intervals. CSV exports apply to the selected recording. **Wczytaj WAV** runs the Python detector locally on the first channel for up to 30 seconds. Inputs must be WAV files, 8–96 kHz, mono or stereo, 50 ms minimum and 32 MiB maximum. Uploaded clips are temporary and do not enter the reference study. Refreshing clears the user interface. Stop the loopback server with Ctrl+C to release its in-memory cache.

## Quick start

Python 3.11+ and a recent `curl` for the data downloader. Run from this directory. The CLI works offline with your own WAV after installation.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python scripts/download_data.py --set demo
whale-coda analyze data/raw/watkins/9420100L.wav -o results/demo
whale-coda analyze data/raw/dswp/8.wav -o results/dswp_8
```

Open `results/demo/spectrogram_comparison.png` and `results/demo/codas.csv`. The second example produces five peaks with intervals of approximately **357, 343, 149 and 176 ms**. Its nearest reference family is **1+1+3**. This prediction has no expert label for verification.

For a new recording, select a single hydrophone channel and an optional window. Times in the CSV remain relative to the original recording. Use a fresh output directory for each run.

```bash
whale-coda analyze recording.wav --channel 0 --start 30 --duration 20 --config config.yaml -o results/window
whale-coda batch my_recordings/ -o results/survey --no-plots
```

Batch mode reads WAV files directly inside the specified folder. It analyzes files independently before pooling intervals by click count. Omit `--no-plots` to save filtered float WAVs and figures. Add `--umap` with the research dependencies installed for an additional projection.

## Results on real audio

| Source | Files | Seconds analyzed | Peaks | Candidate sequences | Files with candidates |
|---|---:|---:|---:|---:|---:|
| [Watkins archive](https://huggingface.co/datasets/ivangtorre/watkins-marine-mammal-full-cuts) | 5 | 102.51 | 233 | 15 | 3 |
| [Dominica Sperm Whale Project](https://huggingface.co/datasets/orrp/DSWP) | 100 | 185.92 | 690 | 87 | 87 |
| **Total** | **105** | **288.42** | **923** | **102** | **90** |

The clips are positive examples selected for this investigation. File counts measure coverage. They do not measure event recall or performance on an unselected ocean soundscape. Of 15 five-click candidates, 11 matched the 1+1+3 prototype, two matched 5R and two were outside the acceptance radii. All other lengths retain interval features and may receive within-length cluster IDs.

[Recording inventory](data/metadata.csv) · [Watkins segments](docs/watkins_segments.csv) · [DSWP candidates](docs/dswp_codas.csv) · [Rhythm raster](docs/figures/coda_rhythms.png) · [ICI distribution](docs/figures/ici_distribution.png)

### How closely do peaks agree with visible pulses?

Approximate marks were read from raw amplitude plots during development. A one-to-one assignment matches detections within ±20 ms. The marks include ambiguous pulses, may miss weak arrivals and were not independently reviewed by a bioacoustician. These checks describe agreement with a visual inspection. Timing error includes the uncertainty of reading a plot.

| Inspection | Matched / marked | Detections | Precision | Recall | F1 | Median absolute difference |
|---|---:|---:|---:|---:|---:|---:|
| Watkins, two selected windows | 47 / 47 | 55 | .855 | 1.000 | .922 | 1.4 ms |
| DSWP 1–20 | 145 / 162 | 161 | .901 | .895 | .898 | 3.6 ms |
| DSWP 21–30, additional check | 92 / 111 | 96 | .958 | .829 | .889 | 4.9 ms |

In Watkins 9420100L and the first 10.8 s of 84014007, all six marked trains had candidate starts and ends within 20 ms. There were also eight unmatched peaks in the second window. The two example controls from PAMGuard and Triton produced three retained peaks in a dolphin whistle file and zero in a humpback file, with zero candidates in either. These controls are too small to estimate specificity. See [all per-file measurements](docs/validation.json).

**A failure worth inspecting.** In 62031003, background clicks connect several bursts into a single rejected train. A stricter local peak range recovers three similar seven-click patterns and one shorter candidate. The same change leaves 9006500R unresolved. This sensitivity check is separate from the default scores.

```bash
whale-coda analyze data/raw/watkins/62031003.wav --config foreground.yaml -o results/foreground
```

## From timestamps to rhythms

1. **Signal processing.** Read one channel with SoundFile. Apply a fourth-order Butterworth bandpass using second-order sections and forward–backward filtering. The upper edge is the smaller of 15 kHz and 0.475 times the sample rate. The default lower edge is 2 kHz. A 6 ms Hann STFT visualizes both signals.
2. **Click detection.** Compute `Ψ[xₙ] = xₙ² − xₙ₋₁ xₙ₊₁`, rectify and smooth over 1.5 ms. Every 250 ms, estimate the median, scaled MAD and maximum log energy in a ±1 s neighborhood. Interpolate the larger of the robust background threshold and a floor 13 dB below the local peak. Require 5 dB prominence and 40 ms separation. Short-time spectral entropy and local energy contrast reject tonal or sustained events.
3. **Segmentation.** Split at gaps of at least 0.6 s. Near a dense burst of six consecutive intervals below 0.2 s, also split gaps over 0.2 s exceeding 2.5 times the burst median. Disable this rule with `split_bursts: false`. Keep 3–14 clicks spanning at most 2.5 s. Preserve rejected groups in the audit table.
4. **Features.** Compute successive differences in seconds, then divide each interval by their sum. Keep duration, mean, population standard deviation and coefficient of variation alongside the normalized vector.
5. **Discovery.** Fit K-Means and HDBSCAN separately within each click count on the full normalized vectors. PCA and UMAP only change the display. A cluster number has meaning within its run, algorithm and click count.
6. **Family prediction.** For five-click candidates, compare the vector with three normalized, coordinate-wise median prototypes. Return the nearest family only inside its training-set 97.5th percentile distance. The threshold is a heuristic. Distance is not a probability.

[Default parameters](config.yaml) · [Python modules](src/whale_coda) · [Model parameters](src/whale_coda/families.json)

## Do clusters recover known rhythms?

The [Dominica interval table](https://github.com/pratyushasharma/sw-combinatoriality/blob/main/data/DominicaCodas.csv) contains 8,719 data rows. We selected 6,105 labeled five-click codas, pooling 5R1, 5R2 and 5R3 as 5R. The reference families are imbalanced, with 3,589 examples of 1+1+3, 2,439 of 5R and 77 of 2+3.

![Reference labels and two unsupervised partitions on the same PCA axes](docs/figures/reference_pca.png)

| Unsupervised fit | Groups | Assigned | Silhouette | Adjusted Rand index |
|---|---:|---:|---:|---:|
| K-Means, k = 2 | 2 | 6,105 | .533 | .771 |
| K-Means, k = 3 | 3 | 6,105 | .473 | .453 |
| HDBSCAN, minimum cluster size 45 | 2 | 6,073 | .639 | .052 |

K-Means with two centers separates much of the regular and long–long–short–short structure. HDBSCAN isolates a small branch and merges most of the two common rhythms. Its higher silhouette is a poor guide to label agreement here. Silhouette uses up to 1,500 assigned examples. ARI includes noise as one label. Cluster numbers and colors are local to each panel.

![Measured examples closest to the mean of each discovered cluster](docs/figures/representatives.png)

[UMAP view](docs/figures/reference_umap.png) · [Scores, per-family metrics and confusion matrix](docs/reference.json)

### Chronological classification benchmark

Training used 3,482 annotated vectors recorded before 2015. Testing used 2,623 from 2015–2016. The nearest-prototype classifier recovered **2,499 / 2,623 families (95.27%)**, counting 35 rejections as errors. Macro F1 across the three families was .954. Only 15 examples of 2+3 were available in the test set. Years are disjoint, but whales and social units may recur. This benchmark starts with measured ICIs and excludes detection and segmentation errors.

## Controlled noise experiment

![Detection scores over seven synthetic noise levels](docs/figures/evaluation.png)

Each level uses 12 seeded four-second signals with ten known pulses, an 18 ms echo, Gaussian noise and a 340 Hz tone. SNR compares whole-recording power before filtering, including the echo in the signal. Matching tolerance is 5 ms. At −15 dB the detector recovered 59 of 120 clicks. At −10 dB it recovered all 120. There were no detections at −20 dB or below. Precision is omitted from the plot when undefined and stored as zero in the [CSV](docs/snr.csv).

## Output files

| Output | Meaning |
|---|---|
| `metadata.csv` | Sample rate, channel, source duration, analyzed window, digital levels and counts |
| `clicks.csv` | Peak times, energy, threshold margin and segment IDs |
| `segments.csv` | All groups, including `too_short` and `long_train` |
| `codas.csv` | One row per candidate with JSON arrays of ICIs, rhythm features and tentative family |
| `clusters.csv` | Join on file and segment ID. −1 indicates density noise and −2 means insufficient data |
| `summary.json` | Effective configuration, counts and cluster scores |
| `*.png`, `filtered_audio.wav` | Diagnostic plots and filtered audio. Batch files appear under `recordings/<filename>/` |

`unknown` means a five-click example was too far from the reference centers. `unsupported` means its length has no named model. A single sequence cannot support a cluster fit. K-Means needs at least max(5, 2k) examples and k distinct vectors. HDBSCAN additionally requires twice its minimum cluster size. Cluster figures appear only for eligible groups.

## Reproduce the study

```bash
python -m pip install -e '.[research]'
python scripts/download_data.py
python scripts/generate_figures.py --umap
python -m pytest -q
ruff check src scripts tests
jupyter nbconvert --to notebook --execute --inplace notebooks/exploratory_analysis.ipynb
```

The downloader checks SHA-256 against a [versioned manifest](data/sources.csv). It retrieves only the required byte ranges of the Watkins archive. The figure script rebuilds the reference model, CSVs and figures. Local Project Ocean controls are optional and described in [data notes](data/README.md). Without downloaded WAVs the offline test suite skips the real-data cases. For the tested macOS Python 3.14 environment, use [these optional constraints](constraints-macos-py314.txt). Other systems may resolve different compatible versions.

## Limitations & future work

- **Species and behavior.** Snapping shrimp, other odontocetes, vessel transients and surface echoes can generate similar peaks. A detected train alone cannot establish communication, species or speaker identity.
- **Overlapping whales.** The 40 ms exclusion can merge arrivals from different animals. A single background click can bridge two codas. Evaluate multipath rejection and multi-hydrophone localization against expert annotations.
- **Selection and transfer.** DSWP excerpts are curated and geographically concentrated. Test unseen social units, regions, recording systems and long negative recordings. Report false positives per hour before operational use.
- **Throughput.** Each selected window is processed in memory. For hour-long recordings use bounded windows with `--start` and `--duration`. Overlap-aware streaming and cross-window deduplication are future work.

## References and reuse

See [sources, attribution and recording conditions](data/README.md). Raw recordings are downloaded separately. The source code has no distribution license selected yet. Choose one before distributing it for reuse.
