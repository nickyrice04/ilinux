# SPDX-License-Identifier: MIT
"""Check the fixtures without a browser: decode every clip with ffmpeg (software)
and compare each frame's index bits and colour patches with what make_fixtures.sh
drew; check that clips.js holds the exact clip bytes.
Usage: python3 -I -B verify_fixtures.py [DIR]   Exit 0 when all match."""
import base64
import json
import subprocess
import sys
from pathlib import Path

W, H, N = 256, 144, 60
WANT = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)]


def frames(path):
    raw = subprocess.run(["nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-threads", "1",
                          "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (W * H * 3)
    return [raw[i * W * H * 3:(i + 1) * W * H * 3] for i in range(n)]


def read(f):
    px = lambda x, y: f[(y * W + x) * 3:(y * W + x) * 3 + 3]
    idx = sum(1 << k for k in range(8) if px(32 * k + 16, 32)[1] > 128)
    err = max(abs(px(x, 112)[c] - WANT[i][c]) for i, x in enumerate((32, 96, 160, 224)) for c in range(3))
    return idx, err


def main():
    d = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent)
    ok = True
    for name in ("clip-vp9.webm", "clip-vp9.ivf", "clip-av1.webm", "clip-av1.ivf", "clip-h264.mp4", "clip-h264.264",
                 "clip-h264-frag.mp4"):
        fs = frames(d / name)
        got = [read(f) for f in fs]
        bad = [i for i, (idx, _) in enumerate(got) if idx != i]
        worst = max((e for _, e in got), default=None)
        good = len(fs) == N and not bad and worst is not None and worst <= 8
        ok &= good
        print(f"{name:20} frames {len(fs)}  index mismatches {len(bad)}  worst patch error {worst}  {'ok' if good else 'FAIL'}")
    text = (d / "clips.js").read_text()
    clips = json.loads(text[text.index("=") + 1:].strip().rstrip(";"))
    for k, c in clips.items():
        same = base64.b64decode(c["b64"]) == (d / c["file"]).read_bytes()
        ok &= same
        print(f"clips.js {k:5} = {c['file']:20} {'ok' if same else 'FAIL'}")
    print("all fixtures ok" if ok else "FIXTURES BAD")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
