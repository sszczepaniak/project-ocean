# Data provenance

[Sources](sources.csv) pins the full source URLs, byte ranges, lengths and SHA-256 digests. [Inventory](metadata.csv) records actual decoded properties. The key is the combination of collection and file name. Original WAV files remain local and unmodified. Plots, intervals, threshold scores and family predictions are derived outputs.

## Field recordings

Five sperm whale cuts from the **Watkins Marine Mammal Sound Database**, Woods Hole Oceanographic Institution. Selection used the [SoundWave metadata conversion](https://marine-mammal.soundwave.cl/) and descriptions of codas. Audio was obtained from [Iván G. Torre’s full-cuts edition](https://huggingface.co/datasets/ivangtorre/watkins-marine-mammal-full-cuts), an unofficial archive mirror. The original database conditions apply. Check those conditions before redistributing audio. Cite Sayigh et al. (2016), [The Watkins Marine Mammal Sound Database](https://doi.org/10.1121/2.0000358), SoundWave and the mirror.

| ID | Rate | Window from start | Selection notes |
|---|---:|---:|---|
| 62031003 | 81,920 Hz | 12.762 s | Coda with background contact clicks |
| 84014007 | 40,960 Hz | 30 s | Overlapping codas and fast sequences |
| 90046002 | 40,000 Hz | 28.662 s | Array recording, demultiplexed channel 1 |
| 9006500R | 40,000 Hz | 13.740 s | Multiple animals, demultiplexed channel 1 |
| 9420100L | 47,600 Hz | 17.343 s | Three foreground codas described in the catalog |

The 84014007 WAV decodes to 35.625 s, whereas its archive description reports 47.5 s. Analysis uses the decoded samples with a 30 s cap. The digital peak in 90046002 reaches 0 dBFS. Check for possible clipping before amplitude studies. The quiet-background estimate is the 10th percentile of RMS levels over non-overlapping 50 ms frames. dBFS is relative to digital full scale. No calibration to underwater sound pressure is implied.

## Isolated codas and timing tables

- **Dominica Sperm Whale Project.** Files 1.wav through 100.wav from [orrp/DSWP](https://huggingface.co/datasets/orrp/DSWP), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Cite Orr Paradise, Pranav Muralikrishnan, Liangyuan Chen, Hugo Flores Garcia, Bryan Pardo, Roee Diamant, David F. Gruber, Shane Gero and Shafi Goldwasser, [WhAM: Towards a Translative Model of Sperm Whale Vocalization](https://arxiv.org/abs/2512.02206), NeurIPS 2025. The local [WhAM repository](https://github.com/Project-CETI/wham) pointed to this collection. The release includes boat and animal-borne recordings without per-file sensor identifiers. IDs were chosen consecutively. Nearby clips may overlap or contain the same animal.
- **Annotated ICIs.** [Sharma et al., Contextual and combinatorial structure in sperm whale vocalisations](https://github.com/pratyushasharma/sw-combinatoriality). The download script fetches DominicaCodas.csv separately. This project derives normalized features and small family prototypes. No redistribution rights for the source table are assumed.
- **Project CETI.** [Coda vowel phonology](https://github.com/Project-CETI/coda-vowel-phonology) revision `be751b8`, local `codamd.csv`, 1,375 entries. [Counts and durations](../docs/ceti_summary.csv) are descriptive only. The table does not supply within-coda ICIs.

## Visual inspection and controls

[Field marks](reference/field_marks.csv), [DSWP 1–20](reference/visual_marks.csv) and [DSWP 21–30](reference/extra_marks.csv) are approximate timestamps read by the coding assistant from waveform plots, not official click annotations. The first field window covers 9420100L through 17.34 s. The second covers 84014007 through 10.8 s. Each field row denotes one visible train. DSWP rows mark prominent impulses in an entire clip, including potential overlaps. Amplitude plots used pooled absolute peaks for the overview. Ambiguous echoes and arrivals can be counted differently by a specialist. Detector parameters were refined on development examples. These marks must not be used to claim blind accuracy.

The optional controls come from neighboring Project Ocean clones. The figure script reads them when available and never changes those repositories.

- [PAMGuard](https://github.com/PAMGuard/PAMGuard) revision `510462e` — `src/Resources/exampleSounds/dolphin_whistle.wav`.
- [Triton](https://github.com/MarineBioAcousticsRC/Triton) revision `47e2271` — `Extras/humpback.wav`.

The expected local tree has `repos/01-ceti-whale-ai/` and `repos/02-bioacoustics-pam/` beside the pipeline directory. No source audio from those repositories is included in the distributable package.
