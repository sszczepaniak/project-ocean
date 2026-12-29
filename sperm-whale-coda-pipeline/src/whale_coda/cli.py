import argparse
from pathlib import Path

import soundfile as sf
import yaml

from .dsp import Config
from .pipeline import run


def main():
    parser = argparse.ArgumentParser(
        description="Find click trains in short hydrophone recordings"
    )
    parser.add_argument("mode", choices=["analyze", "batch"])
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("results"))
    parser.add_argument("--config", type=Path)
    parser.add_argument(
        "--channel", type=int, default=0, help="zero-based channel index"
    )
    parser.add_argument("--start", type=float, default=0, help="seconds")
    parser.add_argument("--duration", type=float, help="seconds")
    parser.add_argument(
        "--no-plots", action="store_true", help="write tables and JSON only"
    )
    parser.add_argument(
        "--umap", action="store_true", help="also render UMAP (research extra)"
    )
    args = parser.parse_args()
    batch = args.mode == "batch"
    try:
        cfg = (
            Config(**(yaml.safe_load(args.config.read_text()) or {}))
            if args.config
            else Config()
        )
        files = (
            sorted(
                p
                for p in args.input.iterdir()
                if p.is_file() and p.suffix.lower() == ".wav"
            )
            if batch
            else [args.input]
        )
        if any(
            p.resolve() == (args.output / "filtered_audio.wav").resolve() for p in files
        ):
            parser.error("Choose an output directory separate from the input")
        res = run(
            files,
            args.output,
            cfg,
            args.channel,
            args.start,
            args.duration,
            not args.no_plots,
            args.umap,
            batch,
        )
    except (
        OSError,
        sf.LibsndfileError,
        ValueError,
        TypeError,
        yaml.YAMLError,
        ImportError,
    ) as e:
        parser.error(str(e))
    print(
        f"{res['files']} file(s), {res['counts']['clicks']} peaks, {res['counts']['codas']} candidate codas → {args.output}"
    )


if __name__ == "__main__":
    main()
