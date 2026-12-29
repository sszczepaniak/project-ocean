"""
Pure-Python 3.9 stdlib loader for Project CETI (repos/01-ceti-whale-ai).
"""

import ast
import csv
import os
import re
import threading

from app.loaders import REPOS_DIR

CETI_DIR = os.path.join(REPOS_DIR, "01-ceti-whale-ai")

_LOCK = threading.Lock()
_CACHE = None


def _to_float(val, default=None):
    if val is None or val == "":
        return default
    try:
        return float(val)
    except ValueError:
        return default


def _to_int(val, default=None):
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except ValueError:
        return default


def _to_bool(val):
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "1", "yes")


def _norm_whale(val):
    s = (val or "").strip()
    return s if s else "unknown"


def _norm_vowel(val):
    s = (val or "").strip()
    return s if s else "unknown"


def _parse_codas():
    md_path = os.path.join(CETI_DIR, "coda-vowel-phonology", "codamd.csv")
    sp_path = os.path.join(CETI_DIR, "coda-vowel-phonology", "codasp.csv")

    sp_by_num = {}
    with open(sp_path, "r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            cnum = _to_int(row.get("codanum"))
            if cnum is not None:
                sp_by_num[cnum] = row

    codas = []
    with open(md_path, "r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            cnum = _to_int(row.get("codanum"))
            if cnum is None:
                continue
            sp = sp_by_num.get(cnum, {})
            whale = _norm_whale(row.get("whale") or sp.get("whale"))
            codatype = (row.get("codatype") or sp.get("codatype") or "unknown").strip() or "unknown"
            handv = _norm_vowel(row.get("handv") or sp.get("handv"))
            autovbycoda = (sp.get("autovbycoda") or "?").strip() or "?"
            codas.append({
                "codanum": cnum,
                "whale": whale,
                "focal": _to_bool(row.get("focal", sp.get("focal", False))),
                "codatype": codatype,
                "duration_s": round(_to_float(row.get("Duration"), 0.0) or 0.0, 4),
                "handv": handv,
                "autovpkcodastr": (sp.get("autovpkcodastr") or "").strip(),
                "autovbycoda": autovbycoda,
                "mismatch_n": _to_int(sp.get("mismatchN"), 0),
                "mismatch_pct": round((_to_float(sp.get("mismatchpct"), 0.0) or 0.0) * 100.0, 2)
                if (_to_float(sp.get("mismatchpct"), 0.0) or 0.0) <= 1.0
                else round(_to_float(sp.get("mismatchpct"), 0.0) or 0.0, 2),
                "meandist_pk1": _to_float(sp.get("meandist_pk1")),
                "meandist_pk2": _to_float(sp.get("meandist_pk2")),
                "meandiff_pk1": _to_float(sp.get("meandiff_pk1")),
                "meandiff_pk2": _to_float(sp.get("meandiff_pk2")),
            })
    return codas


def _parse_coarticulation():
    co_path = os.path.join(CETI_DIR, "coda-vowel-phonology", "focal-coarticulation-metadata.csv")
    items = []
    with open(co_path, "r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            items.append({
                "prevcodanum": _to_int(row.get("prevcodanum")),
                "codanum": _to_int(row.get("codanum")),
                "whale": _norm_whale(row.get("whale")),
                "coart": (row.get("coart") or "").strip(),
                "prevhandvcat": _norm_vowel(row.get("prevhandvcat")),
                "handvcat": _norm_vowel(row.get("handvcat")),
                "deltasec": round(_to_float(row.get("deltasec"), 0.0) or 0.0, 4),
                "prevspecpk_hz": _to_float(row.get("prevspecpk")),
                "specpk_hz": _to_float(row.get("specpk")),
                "prevf1pk_hz": _to_float(row.get("prevf1pk")),
                "f1pk_hz": _to_float(row.get("f1pk")),
                "f2pk_hz": _to_float(row.get("f2pk")),
                "prevf2pk_hz": _to_float(row.get("prevf2pk")),
                "numpks": _to_int(row.get("numpks")),
            })
    return items


def _parse_wham_subrepo():
    wham_dir = os.path.join(CETI_DIR, "wham", "wham")
    cfg_path = os.path.join(wham_dir, "generation", "prompt_configs.py")
    configs_list = []
    if os.path.isfile(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=cfg_path)
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "CONFIGS":
                        configs_dict = ast.literal_eval(node.value)
                        if isinstance(configs_dict, dict):
                            for name, cfg in configs_dict.items():
                                configs_list.append({
                                    "name": str(name),
                                    "num_steps": cfg.get("num_steps"),
                                    "n_mask_codebooks": cfg.get("n_mask_codebooks"),
                                    "sample_cutoff": cfg.get("sample_cutoff"),
                                    "periodic_p": cfg.get("periodic_p"),
                                    "onset_mask_width": cfg.get("onset_mask_width"),
                                    "prefix_s": cfg.get("prefix_s"),
                                    "suffix_s": cfg.get("suffix_s"),
                                    "masktemp": cfg.get("masktemp"),
                                    "sampletemp": cfg.get("sampletemp"),
                                })
    modules = []
    if os.path.isdir(wham_dir):
        for entry in sorted(os.listdir(wham_dir)):
            full = os.path.join(wham_dir, entry)
            if os.path.isdir(full) and not entry.startswith((".", "__")):
                modules.append(entry)
    return {"configs": configs_list, "modules": modules}


def _parse_ceti_config_txt(path):
    cfg = {}
    if not os.path.isfile(path):
        return cfg
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.split("#", 1)[0].strip()
            if not line or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if v.lower() in ("true", "false"):
                cfg[k] = v.lower() == "true"
            else:
                try:
                    cfg[k] = int(v)
                except ValueError:
                    try:
                        cfg[k] = float(v)
                    except ValueError:
                        cfg[k] = v
    return cfg


def _parse_tag_info_yaml(path):
    info = {
        "tag_id": "2.3-X",
        "audio_channels": 3,
        "audio_sample_rate_hz": 96000,
        "sensors": [],
    }
    if not os.path.isfile(path):
        return info
    with open(path, "r", encoding="utf-8") as fh:
        lines = [ln.rstrip("\r\n") for ln in fh]

    in_sensors = False
    in_sample_rates = False
    current_sensor = None
    for raw in lines:
        code = raw.split("#", 1)[0].rstrip()
        if not code.strip():
            continue
        stripped = code.strip()
        indent = len(code) - len(code.lstrip(" "))

        if indent == 0:
            in_sample_rates = False
            if stripped.startswith("id:"):
                info["tag_id"] = stripped.split(":", 1)[1].strip().strip('"').strip("'")
                in_sensors = False
            elif stripped == "sensors:":
                in_sensors = True
            else:
                in_sensors = False
        elif not in_sensors and stripped.startswith("channel_count:"):
            val = _to_int(stripped.split(":", 1)[1].strip())
            if val is not None:
                info["audio_channels"] = val
        elif in_sensors:
            if stripped.startswith("- type:"):
                if current_sensor:
                    info["sensors"].append(current_sensor)
                current_sensor = {
                    "type": stripped.split(":", 1)[1].strip().strip('"').strip("'"),
                }
                in_sample_rates = False
            elif current_sensor is not None and indent >= 6 and ":" in stripped:
                if in_sample_rates:
                    k, v = stripped.split(":", 1)
                    k = k.strip()
                    num_i = _to_int(v.strip())
                    if num_i is not None:
                        current_sensor["sample_rates"][k] = num_i
            elif current_sensor is not None and ":" in stripped:
                k, v = stripped.split(":", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                in_sample_rates = (k == "sample_rates" and not v)
                if in_sample_rates:
                    current_sensor["sample_rates"] = {}
                elif v:
                    num_i = _to_int(v)
                    num_f = _to_float(v)
                    if num_i is not None and str(num_i) == v:
                        current_sensor[k] = num_i
                    elif num_f is not None and not v.startswith("{"):
                        current_sensor[k] = num_f
                    else:
                        current_sensor[k] = v

    if current_sensor:
        info["sensors"].append(current_sensor)
    return info


def _parse_whale_tag_embedded():
    base = os.path.join(CETI_DIR, "whale-tag-embedded", "packages", "ceti-tag-data-capture")
    cfg = _parse_ceti_config_txt(os.path.join(base, "config", "ceti-config.txt"))
    tag_info = _parse_tag_info_yaml(os.path.join(base, "config", "tag-info.yaml"))
    sr_khz = cfg.get("audio_sample_rate")
    if isinstance(sr_khz, (int, float)) and sr_khz > 0:
        tag_info["audio_sample_rate_hz"] = int(sr_khz * 1000)

    header_path = os.path.join(base, "src", "cetiTagApp", "cetiTag.h")
    defines = {}
    if os.path.isfile(header_path):
        with open(header_path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = re.match(r"^\s*#define\s+([A-Za-z0-9_]+)\s+([^\s/]+)", line)
                if m and any(tok in m.group(1) for tok in ("SAMPLE_RATE", "AUDIO", "PRESSURE", "BATTERY", "VERSION")):
                    defines[m.group(1)] = m.group(2).strip('"')
    if defines:
        cfg["header_defines"] = defines
    tag_info["config"] = cfg
    return tag_info


def _parse_data_ingest():
    cli_path = os.path.join(CETI_DIR, "data-ingest", "ceti", "cli.py")
    commands = []
    if os.path.isfile(cli_path):
        with open(cli_path, "r", encoding="utf-8") as fh:
            src = fh.read()
        try:
            tree = ast.parse(src, filename=cli_path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_parser":
                    if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                        commands.append(node.args[0].value)
        except SyntaxError:
            commands = re.findall(r"add_parser\(\s*['\"]([^'\"]+)['\"]", src)
    return {"commands": commands}


def _load_all():
    codas = _parse_codas()
    coart = _parse_coarticulation()
    wham = _parse_wham_subrepo()
    tag = _parse_whale_tag_embedded()
    ingest = _parse_data_ingest()

    # Build overview aggregations
    vowel_counts = {"a": 0, "i": 0, "unknown": 0}
    auto_vowel_counts = {"a": 0, "i": 0, "?": 0}
    whale_map = {}
    codatype_map = {}
    dur_sum = 0.0
    mismatch_sum = 0.0

    for c in codas:
        hv = c["handv"]
        vowel_counts[hv] = vowel_counts.get(hv, 0) + 1
        av = c["autovbycoda"]
        auto_vowel_counts[av] = auto_vowel_counts.get(av, 0) + 1
        dur_sum += c["duration_s"]
        mismatch_sum += c["mismatch_pct"]

        w = c["whale"]
        wm = whale_map.setdefault(w, {
            "whale": w,
            "coda_count": 0,
            "dur_sum": 0.0,
            "a_count": 0,
            "i_count": 0,
            "unknown_count": 0,
            "mismatch_sum": 0.0,
            "codatypes": set(),
        })
        wm["coda_count"] += 1
        wm["dur_sum"] += c["duration_s"]
        wm["mismatch_sum"] += c["mismatch_pct"]
        wm["codatypes"].add(c["codatype"])
        if hv == "a":
            wm["a_count"] += 1
        elif hv == "i":
            wm["i_count"] += 1
        else:
            wm["unknown_count"] += 1

        ct = c["codatype"]
        cm = codatype_map.setdefault(ct, {
            "codatype": ct,
            "count": 0,
            "dur_sum": 0.0,
            "a_count": 0,
            "i_count": 0,
            "unknown_count": 0,
        })
        cm["count"] += 1
        cm["dur_sum"] += c["duration_s"]
        if hv == "a":
            cm["a_count"] += 1
        elif hv == "i":
            cm["i_count"] += 1
        else:
            cm["unknown_count"] += 1

    whales_out = []
    for wm in whale_map.values():
        cnt = wm["coda_count"]
        whales_out.append({
            "whale": wm["whale"],
            "coda_count": cnt,
            "mean_duration_s": round(wm["dur_sum"] / cnt, 4) if cnt else 0.0,
            "a_count": wm["a_count"],
            "i_count": wm["i_count"],
            "unknown_count": wm["unknown_count"],
            "mean_mismatch_pct": round(wm["mismatch_sum"] / cnt, 2) if cnt else 0.0,
            "codatypes_count": len(wm["codatypes"]),
        })
    whales_out.sort(key=lambda x: (-x["coda_count"], x["whale"]))

    codatypes_out = []
    for cm in codatype_map.values():
        cnt = cm["count"]
        codatypes_out.append({
            "codatype": cm["codatype"],
            "count": cnt,
            "mean_duration_s": round(cm["dur_sum"] / cnt, 4) if cnt else 0.0,
            "a_count": cm["a_count"],
            "i_count": cm["i_count"],
            "unknown_count": cm["unknown_count"],
        })
    codatypes_out.sort(key=lambda x: (-x["count"], x["codatype"]))

    coart_counts = {}
    for item in coart:
        k = item["coart"]
        coart_counts[k] = coart_counts.get(k, 0) + 1

    n_codas = len(codas)
    named_whales = sum(1 for w in whales_out if w["whale"] != "unknown")
    overview = {
        "summary": {
            "total_codas": n_codas,
            "coarticulation_pairs": len(coart),
            "unique_whales": len(whales_out),
            "named_whales": named_whales,
            "unique_codatypes": len(codatypes_out),
            "mean_duration_s": round(dur_sum / n_codas, 4) if n_codas else 0.0,
            "mean_mismatch_pct": round(mismatch_sum / n_codas, 2) if n_codas else 0.0,
            "vowel_counts": vowel_counts,
            "auto_vowel_counts": auto_vowel_counts,
            "coart_counts": coart_counts,
        },
        "whales": whales_out,
        "codatypes": codatypes_out,
        "subrepos": {
            "wham": wham,
            "whale_tag_embedded": tag,
            "data_ingest": ingest,
        },
    }
    return {
        "overview": overview,
        "codas": codas,
        "coarticulation": coart,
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


def query_codas(whale="", codatype="", handv="", autov="", sort="codanum_asc", limit=100, offset=0):
    data = _get_data()["codas"]
    w_filt = (whale or "").strip()
    ct_filt = (codatype or "").strip()
    hv_filt = (handv or "").strip()
    av_filt = (autov or "").strip()

    filtered = []
    for c in data:
        if w_filt and w_filt.lower() != "all" and c["whale"] != w_filt:
            continue
        if ct_filt and ct_filt.lower() != "all" and c["codatype"] != ct_filt:
            continue
        if hv_filt and hv_filt.lower() != "all" and c["handv"] != hv_filt:
            continue
        if av_filt and av_filt.lower() != "all" and c["autovbycoda"] != av_filt:
            continue
        filtered.append(c)

    if sort == "duration_desc":
        filtered.sort(key=lambda x: (-x["duration_s"], x["codanum"]))
    elif sort == "mismatch_desc":
        filtered.sort(key=lambda x: (-x["mismatch_pct"], x["codanum"]))
    else:
        filtered.sort(key=lambda x: x["codanum"])

    count = len(filtered)
    vowel_counts = {"a": 0, "i": 0, "unknown": 0}
    dur_sum = 0.0
    mismatch_sum = 0.0
    bins = [
        ("0%", 0),
        ("1-20%", 0),
        ("21-40%", 0),
        ("41-60%", 0),
        (">60%", 0),
    ]
    b0 = b1 = b2 = b3 = b4 = 0
    for c in filtered:
        hv = c["handv"]
        vowel_counts[hv] = vowel_counts.get(hv, 0) + 1
        dur_sum += c["duration_s"]
        mp = c["mismatch_pct"]
        mismatch_sum += mp
        if mp <= 0.0:
            b0 += 1
        elif mp <= 20.0:
            b1 += 1
        elif mp <= 40.0:
            b2 += 1
        elif mp <= 60.0:
            b3 += 1
        else:
            b4 += 1

    mismatch_hist = [
        {"bin": "0%", "count": b0},
        {"bin": "1-20%", "count": b1},
        {"bin": "21-40%", "count": b2},
        {"bin": "41-60%", "count": b3},
        {"bin": ">60%", "count": b4},
    ]

    page = filtered[offset : offset + limit]
    return {
        "total": count,
        "limit": limit,
        "offset": offset,
        "summary": {
            "count": count,
            "mean_duration_s": round(dur_sum / count, 4) if count else 0.0,
            "mean_mismatch_pct": round(mismatch_sum / count, 2) if count else 0.0,
            "vowel_counts": vowel_counts,
            "mismatch_hist": mismatch_hist,
        },
        "items": page,
    }


def query_coarticulation(whale="", coart="", limit=300):
    data = _get_data()["coarticulation"]
    w_filt = (whale or "").strip()
    co_filt = (coart or "").strip().lower()

    filtered = []
    for item in data:
        if w_filt and w_filt.lower() != "all" and item["whale"] != w_filt:
            continue
        if co_filt and co_filt != "all" and item["coart"].lower() != co_filt:
            continue
        filtered.append(item)

    counts_by_coart = {}
    delta_sums = {}
    for item in filtered:
        k = item["coart"]
        counts_by_coart[k] = counts_by_coart.get(k, 0) + 1
        delta_sums[k] = delta_sums.get(k, 0.0) + item["deltasec"]

    mean_delta = {
        k: round(delta_sums[k] / counts_by_coart[k], 4)
        for k in counts_by_coart
    }

    return {
        "total": len(filtered),
        "counts_by_coart": counts_by_coart,
        "mean_delta_sec_by_coart": mean_delta,
        "items": filtered[:limit],
    }
