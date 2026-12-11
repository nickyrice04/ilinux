#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the parity cases through Apple's own speaker chain, on macOS (private output).

    python3 -I -B tools/usb1-omarchy/speaker/parity/render_apple.py

Uses the voicing study's offline host (build/speaker-voicing-study/harness/auhost, which loads
macOS's AudioDSP units and renders to files only) with this Mac's speaker strip, AID41 speaker
module 0, at each case's volume scalar and macOS's volume law. Writes six-lane float32 files to
build/speaker-parity/apple/. Apple's files and every render stay private under build/.
"""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import parity_signals as ps  # noqa: E402

ROOT = HERE.parents[3]
STUDY = ROOT / "build/speaker-voicing-study"
HOST = STUDY / "harness/auhost"
STRIP = STUDY / "apple-tunings/AID41/DSP/Strips/builtin_speaker_out_general_0.austrip"
OUT = ROOT / "build/speaker-parity/apple"


def main():
    if not HOST.exists() or not STRIP.exists():
        print(f"the voicing study's host or strip is missing under {STUDY}", file=sys.stderr)
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"strip_sha256": hashlib.sha256(STRIP.read_bytes()).hexdigest(), "cases": {}}
    for level in ps.LEVELS:
        source = OUT / f"in_pink{int(level)}.f32"
        ps.write_f32(source, ps.stereo(level))
        manifest["cases"][f"in_pink{int(level)}"] = hashlib.sha256(source.read_bytes()).hexdigest()
        for volume in ps.VOLUMES:
            name = ps.case_name(level, volume)
            target = OUT / f"{name}.f32"
            subprocess.run([str(HOST), "chain", str(STRIP), str(source), str(target), f"{volume}",
                            f"{ps.law_db(volume)}", "0"], check=True)
            manifest["cases"][name] = hashlib.sha256(target.read_bytes()).hexdigest()
            print(f"{name}: {target.stat().st_size // (6 * 4)} frames", flush=True)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
