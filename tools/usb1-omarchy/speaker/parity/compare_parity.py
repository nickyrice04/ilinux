#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare the Mac's parity renders (speakerguardd's voicing plugin) with Apple's chain, on macOS.

    PY=../apple-silicon-linux-research/tools/venv/bin/python3   # needs numpy
    $PY -I -B tools/usb1-omarchy/speaker/parity/compare_parity.py LINUX_FOLDER [APPLE_FOLDER]

LINUX_FOLDER is a copy of ~/ilinux-speaker-parity-<date>/ from the Mac (stage-from-macos --logs
brings it to build/m5-efi-logs-*/). APPLE_FOLDER defaults to build/speaker-parity/apple/
(render_apple.py). For each case and lane:
- align the Linux lanes to Apple's (the cross-correlation of their sum), then leave out SETTLE;
- third-octave band levels, 25 Hz to 20 kHz (Welch, 8192-point Hann), on bands within 40 dB of the
  lane's strongest; and the lane's peak and RMS;
- Linux minus Apple, in dB.
Pass, per the test plan: every band and every peak within 0.5 dB. Writes parity-report.json beside
the Linux folder's manifest, and prints a table.
"""
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import parity_signals as ps  # noqa: E402

ROOT = HERE.parents[3]
BANDS = [1000.0 * 10 ** (k / 10) for k in range(-16, 14)]   # 25 Hz ... 20 kHz (IEC base-10 centres)
FLOOR_DB = 40.0
TOLERANCE_DB = 0.5


def apple_lanes(path):
    data = np.fromfile(path, dtype="<f4")
    return data.reshape(-1, 6)


def linux_lanes(path):
    lanes, rate = ps.read_wav(path)
    if rate != ps.RATE:
        raise ValueError(f"{path}: {rate} Hz")
    return np.array(lanes, dtype=np.float64).T


def align(reference, other, search=48000):
    """The lag of `other` against `reference` (the cross-correlation of the lane sums, by FFT)."""
    a = reference.sum(axis=1)[:4 * ps.RATE]
    b = other.sum(axis=1)[:4 * ps.RATE + search]
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    corr = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    return int(np.argmax(corr[:search + 1]))


def band_levels(x):
    """Third-octave band levels (dB) of one lane: Welch PSD, power summed per band."""
    nfft, hop = 8192, 4096
    window = np.hanning(nfft)
    frames = [x[i:i + nfft] * window for i in range(0, len(x) - nfft + 1, hop)]
    psd = np.mean([np.abs(np.fft.rfft(f)) ** 2 for f in frames], axis=0) / np.sum(window ** 2)
    freqs = np.fft.rfftfreq(nfft, 1 / ps.RATE)
    levels = []
    for fc in BANDS:
        lo, hi = fc / 2 ** (1 / 6), fc * 2 ** (1 / 6)
        mask = (freqs >= lo) & (freqs < hi)
        levels.append(10 * np.log10(np.sum(psd[mask]) + 1e-30) if mask.any() else -300.0)
    return np.array(levels)


def db(x):
    return 20 * np.log10(max(float(x), 1e-12))


def compare_case(apple, linux):
    lag = align(apple, linux)
    settle = int(ps.SETTLE * ps.RATE)
    length = min(len(apple), len(linux) - lag) - settle - int(0.2 * ps.RATE)
    a = apple[settle:settle + length].astype(np.float64)
    b = linux[lag + settle:lag + settle + length]
    lanes = []
    for k, name in enumerate(ps.LANES):
        la, lb = band_levels(a[:, k]), band_levels(b[:, k])
        used = la >= la.max() - FLOOR_DB
        diffs = (lb - la)[used]
        lanes.append({
            "lane": name,
            "band_max_abs_db": round(float(np.max(np.abs(diffs))) if diffs.size else 0.0, 3),
            "bands": {f"{fc:.0f}": round(float(d), 3) for fc, d, u in zip(BANDS, lb - la, used) if u},
            "peak_diff_db": round(db(np.max(np.abs(b[:, k]))) - db(np.max(np.abs(a[:, k]))), 3),
            "rms_diff_db": round(db(np.sqrt(np.mean(b[:, k] ** 2))) - db(np.sqrt(np.mean(a[:, k] ** 2))), 3),
            "apple_rms_dbfs": round(db(np.sqrt(np.mean(a[:, k] ** 2))), 2),
        })
    passed = all(l["band_max_abs_db"] <= TOLERANCE_DB and abs(l["peak_diff_db"]) <= TOLERANCE_DB for l in lanes)
    return {"lag_frames": lag, "frames_compared": length, "pass": passed, "lanes": lanes}


def main(argv):
    if not argv or len(argv) > 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    linux = Path(argv[0])
    apple = Path(argv[1]) if len(argv) == 2 else ROOT / "build/speaker-parity/apple"
    report = {"linux": str(linux), "apple": str(apple), "tolerance_db": TOLERANCE_DB, "cases": {}}
    for level, volume, name in ps.cases():
        report["cases"][name] = compare_case(apple_lanes(apple / f"{name}.f32"), linux_lanes(linux / f"{name}.wav"))
    report["pass"] = all(c["pass"] for c in report["cases"].values())
    (linux / "parity-report.json").write_text(json.dumps(report, indent=1) + "\n")
    print(f"{'case':<16} {'pass':<5} " + " ".join(f"{n:>13}" for n in ps.LANES))
    for name, case in report["cases"].items():
        cells = [f"{l['band_max_abs_db']:5.2f}/{l['peak_diff_db']:+5.2f}" for l in case["lanes"]]
        print(f"{name:<16} {'yes' if case['pass'] else 'NO':<5} " + " ".join(f"{c:>13}" for c in cells))
    print("cells: the largest band difference / the peak difference, Linux minus Apple, dB")
    print("PARITY " + ("PASSES" if report["pass"] else "FAILS") + f" (every band and peak within {TOLERANCE_DB} dB)")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
