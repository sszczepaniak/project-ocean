"""
Pure-Python 3.9 stdlib loader for Bioacoustics PAM (repos/02-bioacoustics-pam).
"""

import array
import cmath
import csv
import datetime
import math
import os
import re
import struct
import threading
import wave

from app.loaders import REPOS_DIR

BIO_DIR = os.path.join(REPOS_DIR, "02-bioacoustics-pam")

_LOCK = threading.Lock()
_CACHE = None

# Cached radix-2 FFT tables keyed by NFFT (256, 512, 1024)
_FFT_TABLES = {}


def _get_fft_table(nfft):
    tbl = _FFT_TABLES.get(nfft)
    if tbl is not None:
        return tbl
    bits = int(round(math.log2(nfft)))
    hann = [0.5 * (1.0 - math.cos(2.0 * math.pi * i / (nfft - 1))) for i in range(nfft)]
    bitrev = []
    for i in range(nfft):
        rev = 0
        x = i
        for _ in range(bits):
            rev = (rev << 1) | (x & 1)
            x >>= 1
        bitrev.append(rev)
    twiddles = {}
    m = 2
    while m <= nfft:
        half = m // 2
        twiddles[m] = [cmath.exp(-2j * math.pi * k / m) for k in range(half)]
        m <<= 1
    tbl = (hann, bitrev, twiddles)
    _FFT_TABLES[nfft] = tbl
    return tbl


def _fft_mag(real_buf, nfft=256):
    """Pure-Python radix-2 Cooley-Tukey FFT returning nfft//2 positive-frequency magnitudes."""
    _hann, bitrev, twiddles = _get_fft_table(nfft)
    a = [complex(real_buf[bitrev[i]], 0.0) for i in range(nfft)]
    m = 2
    while m <= nfft:
        half = m // 2
        tw = twiddles[m]
        for start in range(0, nfft, m):
            for k in range(half):
                t = tw[k] * a[start + k + half]
                u = a[start + k]
                a[start + k] = u + t
                a[start + k + half] = u - t
        m <<= 1
    scale = nfft * 0.5
    return [abs(a[k]) / scale for k in range(nfft // 2)]


def _slugify(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _classify_wav(rel_path):
    low = rel_path.lower()
    if "triton/" in low:
        source = "Triton"
    elif "pamguard/" in low:
        source = "PAMGuard"
    else:
        source = "Bioacoustics"

    if any(k in low for k in ("whale", "humpback", "minke", "dolphin", "risso", "kw-det", "blue_whale")):
        category = "Cetacean"
    elif "monk_seal" in low:
        category = "Pinniped"
    elif "gibbon" in low:
        category = "Primate"
    elif "deepacoustics" in low:
        category = "DeepAcoustics LF"
    elif "fixtures" in low or "chirp" in low or "dub_" in low or "nopp6" in low or "cross_" in low:
        category = "Benchmark / Synthetic"
    else:
        category = "Bioacoustics"
    return source, category


def _index_wavs():
    wavs = []
    seen_ids = set()
    for root, dirs, files in os.walk(BIO_DIR):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for fname in sorted(files):
            if not fname.lower().endswith(".wav"):
                continue
            full = os.path.join(root, fname)
            rel = os.path.relpath(full, BIO_DIR).replace(os.sep, "/")
            try:
                with wave.open(full, "rb") as wf:
                    sr = wf.getframerate()
                    ch = wf.getnchannels()
                    sw = wf.getsampwidth()
                    n_frames = wf.getnframes()
            except Exception:
                continue

            if rel == "Triton/Extras/humpback.wav":
                wid = "triton_humpback"
            else:
                stem = os.path.splitext(fname)[0]
                parent = os.path.basename(os.path.dirname(rel))
                base_id = _slugify(f"{parent}_{stem}") or _slugify(stem) or "wav"
                wid = base_id
                idx = 2
                while wid in seen_ids:
                    wid = f"{base_id}_{idx}"
                    idx += 1
            seen_ids.add(wid)

            source, category = _classify_wav(rel)
            dur = round(n_frames / float(sr), 4) if sr > 0 else 0.0
            wavs.append({
                "id": wid,
                "name": fname,
                "rel_path": rel,
                "abs_path": full,
                "source": source,
                "category": category,
                "size_bytes": os.path.getsize(full),
                "sample_rate_hz": sr,
                "channels": ch,
                "sample_width_bytes": sw,
                "n_frames": n_frames,
                "duration_s": dur,
            })

    wavs.sort(key=lambda x: (0 if x["id"] == "triton_humpback" else 1, x["rel_path"]))
    return wavs


def _millis_to_iso(millis):
    try:
        dt = datetime.datetime.fromtimestamp(millis / 1000.0, tz=datetime.timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return None


def _read_pgdf_str(fh):
    raw_len = fh.read(2)
    if len(raw_len) < 2:
        return ""
    (slen,) = struct.unpack(">h", raw_len)
    if slen <= 0:
        return ""
    return fh.read(slen).decode("utf-8", errors="replace")


def _scan_pgdf(abs_path, collect_samples=False, max_samples=200):
    fsize = os.path.getsize(abs_path)
    header = {
        "file_format": 0,
        "version": "",
        "branch": "",
        "data_date": None,
        "module_type": "",
        "module_name": "",
        "stream_name": "",
    }
    footer_n_objects = None
    n_data = 0
    n_bg = 0
    samples = []

    with open(abs_path, "rb") as fh:
        off = 0
        while off < fsize:
            fh.seek(off)
            raw = fh.read(8)
            if len(raw) < 8:
                break
            clen, ident = struct.unpack(">ii", raw)
            if clen <= 0:
                break

            if ident == -1:
                ffmt_raw = fh.read(4)
                if len(ffmt_raw) == 4:
                    header["file_format"] = struct.unpack(">i", ffmt_raw)[0]
                _pam = fh.read(12)
                header["version"] = _read_pgdf_str(fh)
                header["branch"] = _read_pgdf_str(fh)
                ts_raw = fh.read(24)
                if len(ts_raw) == 24:
                    dd_ms, _ad_ms, _ss = struct.unpack(">qqq", ts_raw)
                    header["data_date"] = _millis_to_iso(dd_ms)
                header["module_type"] = _read_pgdf_str(fh)
                header["module_name"] = _read_pgdf_str(fh)
                header["stream_name"] = _read_pgdf_str(fh)
                ext_raw = fh.read(4)
                extra_len = struct.unpack(">i", ext_raw)[0] if len(ext_raw) == 4 else 0
                # StandardFileHeader uses correct_chunk_length=False
                off = fh.tell() + max(0, extra_len)
                continue

            if ident == -2:
                f_raw = fh.read(28)
                if len(f_raw) >= 4:
                    footer_n_objects = struct.unpack(">i", f_raw[:4])[0]
            elif ident == -6:
                n_bg += 1
            elif ident >= 0:
                if collect_samples and len(samples) < max_samples:
                    ts_raw = fh.read(8)
                    ts_iso = None
                    if len(ts_raw) == 8:
                        (ms,) = struct.unpack(">q", ts_raw)
                        ts_iso = _millis_to_iso(ms)
                    samples.append({
                        "index": n_data,
                        "identifier": ident,
                        "timestamp_iso": ts_iso,
                        "byte_length": clen,
                    })
                n_data += 1

            off += clen

    n_objects = footer_n_objects if footer_n_objects is not None else n_data
    return header, n_objects, n_bg, samples


def _index_pgdfs():
    paths = []
    for root, dirs, files in os.walk(BIO_DIR):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        for fname in sorted(files):
            if fname.lower().endswith(".pgdf"):
                paths.append(os.path.join(root, fname))
    paths.sort(key=lambda p: os.path.relpath(p, BIO_DIR))

    pgdfs = []
    for idx, full in enumerate(paths):
        rel = os.path.relpath(full, BIO_DIR).replace(os.sep, "/")
        hdr, n_obj, n_bg, _ = _scan_pgdf(full, collect_samples=False)
        pgdfs.append({
            "id": f"pgdf_{idx}",
            "name": os.path.basename(full),
            "rel_path": rel,
            "abs_path": full,
            "size_bytes": os.path.getsize(full),
            "module_type": hdr["module_type"],
            "module_name": hdr["module_name"],
            "stream_name": hdr["stream_name"],
            "version": hdr["version"],
            "branch": hdr["branch"],
            "data_date": hdr["data_date"],
            "n_objects": n_obj,
            "n_background": n_bg,
        })
    return pgdfs


_DETECTION_SPECS = [
    {
        "id": "yolo_20150328",
        "framework": "YOLO",
        "title": "BIODCASE Blue Whale Boxes (2015-03-28)",
        "rel_path": "PAMGuard/src/test/resources/rawDeepLearningClassifier/YOLO/biodcase_task2/boxes_20150328_090000.csv",
    },
    {
        "id": "yolo_20150420",
        "framework": "YOLO",
        "title": "BIODCASE Blue Whale Boxes (2015-04-20)",
        "rel_path": "PAMGuard/src/test/resources/rawDeepLearningClassifier/YOLO/biodcase_task2/boxes_20150420_070000.csv",
    },
    {
        "id": "ketos_kw",
        "framework": "Ketos",
        "title": "Hallo Killer Whale Detections",
        "rel_path": "PAMGuard/src/test/resources/rawDeepLearningClassifier/Ketos/hallo-kw-det_v1/detections_no_overlap.csv",
    },
    {
        "id": "ketos_minke",
        "framework": "Ketos",
        "title": "North Atlantic Minke Whale Reference Scores",
        "rel_path": "PAMGuard/src/test/resources/rawDeepLearningClassifier/Ketos/minke_whale_NAMW/minke_reference_scores.csv",
    },
    {
        "id": "koogu_blue_whale",
        "framework": "Koogu",
        "title": "Blue Whale 24 Hz Raw Scores (Headerless)",
        "rel_path": "PAMGuard/src/test/resources/rawDeepLearningClassifier/Koogu/blue_whale_24/rawScores_20190527_190000.csv",
    },
    {
        "id": "delphinid",
        "framework": "DelphinID",
        "title": "DelphinID Click Species Predictions",
        "rel_path": "PAMGuard/src/test/resources/rawDeepLearningClassifier/DelphinID/click_preds_PAM_20200918_123234_366.csv",
    },
    {
        "id": "google_multispecies",
        "framework": "Google Multispecies",
        "title": "Multi-Species 24 kHz Cross Scores",
        "rel_path": "PAMGuard/src/test/resources/rawDeepLearningClassifier/Generic/multi-species-Google/Cross_24kHz_scores.csv",
    },
]


def _parse_detection_dataset(spec):
    ds_id = spec["id"]
    full = os.path.join(BIO_DIR, spec["rel_path"])
    items = []

    if ds_id == "koogu_blue_whale":
        with open(full, "r", encoding="utf-8", newline="") as fh:
            for cols in csv.reader(fh):
                if len(cols) < 3:
                    continue
                t_s = round(float(cols[0]) / 1000.0, 4)
                bg_score = float(cols[1])
                score = float(cols[2])
                label = "blue_whale" if score >= 0.5 else "background"
                items.append({
                    "label": label,
                    "score": round(score, 6),
                    "time_s": t_s,
                    "raw": {"time_ms": float(cols[0]), "bg_score": round(bg_score, 6), "whale_score": round(score, 6)},
                })
    elif ds_id in ("yolo_20150328", "yolo_20150420"):
        with open(full, "r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                score = float(row["confidence"])
                t_s = float(row["t_start"])
                items.append({
                    "label": (row.get("class") or "unknown").strip(),
                    "score": round(score, 6),
                    "time_s": round(t_s, 4),
                    "raw": {
                        "file": row.get("file"),
                        "dataset": row.get("dataset"),
                        "t_end": float(row["t_end"]) if row.get("t_end") else None,
                        "f_low": float(row["f_low"]) if row.get("f_low") else None,
                        "f_high": float(row["f_high"]) if row.get("f_high") else None,
                    },
                })
    elif ds_id == "ketos_kw":
        with open(full, "r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                score = float(row["score"])
                t_s = float(row["start"])
                items.append({
                    "label": "killer_whale",
                    "score": round(score, 6),
                    "time_s": round(t_s, 4),
                    "raw": {
                        "filename": row.get("filename"),
                        "duration": float(row["duration"]) if row.get("duration") else None,
                    },
                })
    elif ds_id == "ketos_minke":
        with open(full, "r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                score = float(row["minke_segment_denoise"])
                t_s = float(row["start_sec"])
                label = "minke" if score >= 0.5 else "noise"
                items.append({
                    "label": label,
                    "score": round(score, 6),
                    "time_s": round(t_s, 4),
                    "raw": {
                        "seg_index": int(row["seg_index"]) if row.get("seg_index") else None,
                        "minke_file_denoise": float(row["minke_file_denoise"]) if row.get("minke_file_denoise") else None,
                        "noise_segment_denoise": float(row["noise_segment_denoise"]) if row.get("noise_segment_denoise") else None,
                    },
                })
    elif ds_id == "delphinid":
        species_cols = ["Dde", "Ggr", "Gme", "Lal", "Ttr"]
        with open(full, "r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                probs = {c: float(row[c]) for c in species_cols}
                best_sp = max(species_cols, key=lambda c: probs[c])
                score = probs[best_sp]
                label = best_sp if score > 0.0 else "unclassified"
                t_s = float(row["starttime"])
                items.append({
                    "label": label,
                    "score": round(score, 6),
                    "time_s": round(t_s, 4),
                    "raw": {
                        "site": row.get("site"),
                        "dur": float(row["dur"]) if row.get("dur") else None,
                        "n": int(float(row["n"])) if row.get("n") else None,
                        "SNR": float(row["SNR"]) if row.get("SNR") else None,
                        **{c: round(probs[c], 6) for c in species_cols},
                    },
                })
    elif ds_id == "google_multispecies":
        class_cols = [str(i) for i in range(12)]
        with open(full, "r", encoding="utf-8", newline="") as fh:
            for row_idx, row in enumerate(csv.DictReader(fh)):
                probs = [float(row[c]) for c in class_cols]
                best_idx = max(range(len(probs)), key=lambda i: probs[i])
                score = probs[best_idx]
                items.append({
                    "label": f"class_{best_idx}",
                    "score": round(score, 6),
                    "time_s": float(row_idx),
                    "raw": {f"c{i}": round(probs[i], 6) for i in range(len(probs))},
                })

    return {
        "id": ds_id,
        "framework": spec["framework"],
        "title": spec["title"],
        "rel_path": spec["rel_path"],
        "row_count": len(items),
        "items": items,
    }


def _parse_calcofi():
    path = os.path.join(BIO_DIR, "Triton", "Remoras", "countCOFI", "cmpt", "CalCOFIStaPosNDepth113.csv")
    stations = []
    with open(path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames:
            reader.fieldnames = [h.strip() for h in reader.fieldnames]
        for row in reader:
            clean = {k.strip(): (v.strip() if v is not None else "") for k, v in row.items() if k is not None}
            if not clean.get("Order Occ"):
                continue
            lat = float(clean["Station Dlatitude"])
            lon_west = float(clean["Dlongitude"])
            depth_raw = clean.get("Est Depth", "")
            depth_m = int(float(depth_raw)) if depth_raw else None
            stations.append({
                "order_occ": int(float(clean["Order Occ"])),
                "line": float(clean["Line"]),
                "station": float(clean["Station"]),
                "lat": round(lat, 5),
                "lon": round(-abs(lon_west), 5),
                "depth_m": depth_m,
            })
    return stations


def _load_all():
    wavs = _index_wavs()
    wav_by_id = {w["id"]: w for w in wavs}

    pgdfs = _index_pgdfs()
    pgdf_by_id = {p["id"]: p for p in pgdfs}

    datasets = [_parse_detection_dataset(spec) for spec in _DETECTION_SPECS]
    dataset_by_id = {d["id"]: d for d in datasets}

    calcofi = _parse_calcofi()

    total_pgdf_objects = sum(p["n_objects"] for p in pgdfs)

    overview = {
        "summary": {
            "wav_count": len(wavs),
            "pgdf_count": len(pgdfs),
            "detection_csv_count": len(datasets),
            "total_pgdf_objects": total_pgdf_objects,
            "calcofi_stations_count": len(calcofi),
        },
        "wav_files": [
            {k: v for k, v in w.items() if k not in ("abs_path", "n_frames")}
            for w in wavs
        ],
        "pgdf_files": [
            {k: v for k, v in p.items() if k != "abs_path"}
            for p in pgdfs
        ],
        "detection_datasets": [
            {
                "id": d["id"],
                "framework": d["framework"],
                "title": d["title"],
                "rel_path": d["rel_path"],
                "row_count": d["row_count"],
            }
            for d in datasets
        ],
        "calcofi_stations": calcofi,
    }

    return {
        "overview": overview,
        "wav_by_id": wav_by_id,
        "pgdf_by_id": pgdf_by_id,
        "dataset_by_id": dataset_by_id,
    }


def _get_data():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    with _LOCK:
        if _CACHE is None:
            _CACHE = _load_all()
        return _CACHE


def get_overview():
    return _get_data()["overview"]


def get_wav_record(wav_id):
    return _get_data()["wav_by_id"].get(wav_id)


def get_wav_analysis(wav_id, offset_s=0.0, window_s=12.0, nfft=256):
    rec = get_wav_record(wav_id)
    if rec is None:
        return None

    if nfft not in (256, 512, 1024):
        nfft = 256
    hann_win, _br, _tw = _get_fft_table(nfft)

    sr = rec["sample_rate_hz"]
    ch = rec["channels"]
    sw = rec["sample_width_bytes"]
    n_total = rec["n_frames"]
    dur_s = rec["duration_s"]

    window_s = max(0.5, min(30.0, float(window_s)))
    offset_s = max(0.0, float(offset_s))
    if offset_s >= dur_s and dur_s > 0:
        offset_s = max(0.0, dur_s - window_s)

    start_frame = min(max(0, int(round(offset_s * sr))), max(0, n_total - 1)) if n_total > 0 else 0
    avail_frames = max(0, n_total - start_frame)
    target_frames = min(avail_frames, max(1, int(round(window_s * sr))))

    # Read bounded slices <= 600_000 frames per wave.readframes() call,
    # using strided array.array('h') subsampling for high-SR WAVs.
    max_chunk = 600_000
    stride = max(1, math.ceil(target_frames / 120_000)) if target_frames > 120_000 else 1
    samples = array.array("h")

    with wave.open(rec["abs_path"], "rb") as wf:
        wf.setpos(start_frame)
        if sw == 2:
            remaining = target_frames
            while remaining > 0:
                to_read = min(remaining, max_chunk)
                raw = wf.readframes(to_read)
                if not raw:
                    break
                arr = array.array("h")
                arr.frombytes(raw)
                step = ch * stride
                samples.extend(arr[0::step])
                remaining -= to_read
        else:
            to_read = min(target_frames, max_chunk)
            raw = wf.readframes(to_read)
            if sw == 1:
                for i in range(0, len(raw), ch * stride):
                    samples.append((raw[i] - 128) * 256)

    eff_sr = sr / float(stride) if stride > 0 else float(sr)
    actual_dur = min(dur_s - start_frame / float(sr), target_frames / float(sr)) if sr > 0 else 0.0
    actual_dur = max(0.0, actual_dur)
    win_start_s = round(start_frame / float(sr), 4) if sr > 0 else 0.0

    n_samp = len(samples)
    if n_samp == 0:
        return {
            "id": rec["id"],
            "name": rec["name"],
            "sample_rate_hz": sr,
            "channels": ch,
            "duration_s": dur_s,
            "window_start_s": win_start_s,
            "window_duration_s": 0.0,
            "rms_db": -120.0,
            "peak_amp": 0.0,
            "waveform_bins": [],
            "spectrogram": {"times_s": [], "freqs_hz": [], "db_matrix": [], "min_db": -120.0, "max_db": 0.0},
        }

    # Global stats
    sum_sq = 0.0
    peak_i = 0
    for v in samples:
        av = -v if v < 0 else v
        if av > peak_i:
            peak_i = av
        nv = v / 32768.0
        sum_sq += nv * nv
    rms_norm = math.sqrt(sum_sq / n_samp)
    rms_db = round(20.0 * math.log10(max(rms_norm, 1e-6)), 2)
    peak_amp = round(peak_i / 32768.0, 4)

    # Waveform envelope bins (<= 240)
    n_bins = min(240, n_samp)
    bin_step = n_samp / float(n_bins)
    waveform_bins = []
    for bi in range(n_bins):
        s0 = int(bi * bin_step)
        s1 = max(s0 + 1, int((bi + 1) * bin_step))
        seg = samples[s0:s1]
        mn = min(seg) / 32768.0
        mx = max(seg) / 32768.0
        seg_sq = sum((x / 32768.0) ** 2 for x in seg)
        seg_rms = math.sqrt(seg_sq / len(seg))
        t_s = win_start_s + ((s0 + s1) * 0.5) / eff_sr
        waveform_bins.append({
            "t_s": round(t_s, 5),
            "min": round(mn, 4),
            "max": round(mx, 4),
            "rms": round(seg_rms, 4),
        })

    # STFT spectrogram: nfft in {256, 512, 1024}, Hann window, <= 80 time cols x nfft/2 freq bins
    n_cols = min(80, max(1, (n_samp - nfft) // (nfft // 2) + 1)) if n_samp >= nfft else 1
    hop = max(1, (n_samp - nfft) // max(1, n_cols - 1)) if (n_samp > nfft and n_cols > 1) else nfft

    times_s = []
    db_matrix = []
    min_db = 0.0
    max_db = -120.0
    first = True

    for col in range(n_cols):
        start_idx = col * hop if n_samp >= nfft else 0
        if start_idx + nfft > n_samp and n_samp >= nfft:
            start_idx = n_samp - nfft
        buf = [0.0] * nfft
        avail = min(nfft, n_samp - start_idx)
        for j in range(avail):
            buf[j] = (samples[start_idx + j] / 32768.0) * hann_win[j]
        mags = _fft_mag(buf, nfft)
        db_col = []
        for mag in mags:
            db = round(20.0 * math.log10(max(mag, 1e-6)), 2)
            if first:
                min_db = db
                max_db = db
                first = False
            else:
                if db < min_db:
                    min_db = db
                if db > max_db:
                    max_db = db
            db_col.append(db)
        center_sample = start_idx + min(nfft, avail) * 0.5
        times_s.append(round(win_start_s + center_sample / eff_sr, 5))
        db_matrix.append(db_col)

    freqs_hz = [round((k * eff_sr) / nfft, 2) for k in range(nfft // 2)]
    freq_res_hz = round(eff_sr / float(nfft), 2)

    return {
        "id": rec["id"],
        "name": rec["name"],
        "sample_rate_hz": sr,
        "effective_sample_rate_hz": round(eff_sr, 2),
        "channels": ch,
        "duration_s": dur_s,
        "window_start_s": win_start_s,
        "window_duration_s": round(actual_dur, 4),
        "nfft": nfft,
        "freq_res_hz": freq_res_hz,
        "scale_unit": "dBFS (relative)",
        "rms_db": rms_db,
        "peak_amp": peak_amp,
        "waveform_bins": waveform_bins,
        "spectrogram": {
            "times_s": times_s,
            "freqs_hz": freqs_hz,
            "db_matrix": db_matrix,
            "min_db": round(min_db, 2),
            "max_db": round(max_db, 2),
        },
    }


def query_detections(dataset_id, min_score=0.0, limit=200):
    ds = _get_data()["dataset_by_id"].get(dataset_id)
    if ds is None:
        return None

    min_score = max(0.0, min(1.0, float(min_score)))
    limit = max(1, min(1000, int(limit)))

    items = ds["items"]
    filtered = [it for it in items if it["score"] >= min_score]
    class_counts = {}
    score_sum = 0.0
    max_score = 0.0
    for it in filtered:
        lbl = it["label"]
        class_counts[lbl] = class_counts.get(lbl, 0) + 1
        sc = it["score"]
        score_sum += sc
        if sc > max_score:
            max_score = sc

    n_filt = len(filtered)
    return {
        "dataset": ds["id"],
        "framework": ds["framework"],
        "title": ds["title"],
        "total_rows": ds["row_count"],
        "filtered_rows": n_filt,
        "columns": ["label", "score", "time_s"],
        "summary": {
            "class_counts": class_counts,
            "mean_score": round(score_sum / n_filt, 4) if n_filt else 0.0,
            "max_score": round(max_score, 4) if n_filt else 0.0,
        },
        "items": filtered[:limit],
    }


def get_pgdf(pgdf_id=None):
    data = _get_data()
    if pgdf_id is None or pgdf_id == "":
        items = data["overview"]["pgdf_files"]
        return {"total": len(items), "items": items}

    rec = data["pgdf_by_id"].get(pgdf_id)
    if rec is None:
        return None

    _hdr, _n_obj, _n_bg, samples = _scan_pgdf(rec["abs_path"], collect_samples=True, max_samples=200)
    summary = {k: v for k, v in rec.items() if k != "abs_path"}
    return {
        "summary": summary,
        "samples": samples,
    }
