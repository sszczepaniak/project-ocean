"""Reproduce the sample, checking byte ranges and SHA-256 before writing."""

import argparse
import csv
import hashlib
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fetch(r):
    group = r["collection"]
    folder = ROOT / "data" / ("reference" if group == "reference" else "raw/" + group)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / r["name"]
    if path.exists():
        blob = path.read_bytes()
    else:
        size = int(r["bytes"])
        args = [
            "curl",
            "-fsSL",
            "--retry",
            "3",
            "--max-time",
            "90",
            "--max-filesize",
            str(size + 2048),
            "--proto",
            "=https",
        ]
        if r["offset"]:
            start = int(r["offset"])
            args += ["--range", f"{start}-{start + size - 1}"]
        blob = subprocess.check_output([*args, r["url"]])
    if hashlib.sha256(blob).hexdigest() != r["sha256"]:
        raise ValueError(
            f"Checksum failed for {path}. Inspect the source and local copy."
        )
    if not path.exists():
        path.write_bytes(blob)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--set", choices=["all", "demo", "watkins", "dswp", "reference"], default="all"
    )
    selection = parser.parse_args().set
    with (ROOT / "data/sources.csv").open() as f:
        rows = [
            r
            for r in csv.DictReader(f)
            if selection in ("all", r["collection"])
            or (selection == "demo" and r["name"] in ("9420100L.wav", "8.wav"))
        ]
    with ThreadPoolExecutor(max_workers=5) as pool:
        print(f"{len(list(pool.map(fetch, rows)))} files verified")
