#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Job 113, in the guest, as the desktop account: ilinux-speaker-parity's isolated render.

The real voicing plugin needs this Mac's published parameters, which the VM does not have, so the
module here is a stand-in in the vendor module's shape: builtin gains, the volume on the left path
(capture.volumes, cubic, as the vendor's), and a different gain on each lane (1, 1/2, ... 1/32). The
tool runs as it will on the Mac, from `render --graph`. Each case's six lanes must come out at the
input's level times the lane's gain, times the volume on the left-path lanes: the order of the
lanes, the cubic volume mapping, the links and the recording, all at once.
"""
import json
import math
import os
from pathlib import Path
import subprocess
import sys

W = Path("/tmp/pt")
HOME = W / "home"
OUT = W / "out"
GAINS = (1.0, 0.5, 0.25, 0.125, 0.0625, 0.03125)
results = {"checks": []}
sys.path.insert(0, str(W / "parity"))
import parity_signals as ps  # noqa: E402


def check(name, ok, detail):
    results["checks"].append({"name": name, "result": "pass" if ok else "FAIL", "detail": detail})
    print(("pass  " if ok else "FAIL  ") + name + ": " + detail, flush=True)
    return ok


def standin():
    nodes = ['{ type = builtin name = volL label = linear control = { "Mult" = 1.0 "Add" = 0.0 } }',
             '{ type = builtin name = volR label = linear control = { "Mult" = 1.0 "Add" = 0.0 } }']
    nodes += [f'{{ type = builtin name = d{k} label = linear control = {{ "Mult" = {g} "Add" = 0.0 }} }}'
              for k, g in enumerate(GAINS)]
    links = [f'{{ output = "{"volL" if k % 2 == 0 else "volR"}:Out" input = "d{k}:In" }}' for k in range(6)]
    outputs = " ".join(f'"d{k}:Out"' for k in range(6))
    return f'''    {{ name = libpipewire-module-filter-chain
       flags = [ nofail ]
       args = {{
           node.description = "stand-in voicing"
           media.name = "stand-in voicing"
           filter.graph = {{
               nodes = [ {" ".join(nodes)} ]
               links = [ {" ".join(links)} ]
               inputs = [ "volL:In" "volR:In" ]
               outputs = [ {outputs} ]
               capture.volumes = [ {{ control = "volL:Mult" min = 0.0 max = 1.0 scale = cubic }} ]
           }}
           capture.props = {{
               node.name = "sgv2.voicing.j716"
               media.class = "Audio/Sink"
               audio.rate = 48000
               node.force-rate = 48000
               audio.channels = 2
               audio.position = [ FL FR ]
               node.loop.name = "sgv2-speakers"
               node.loop.class = "sgv2.speakers"
               sgv2.stage = "voicing-pre"
           }}
           playback.props = {{
               node.name = "sgv2.voicing.j716.out"
               target.object = "alsa_output.platform-sound.RawSpeakers"
               audio.rate = 48000
               audio.channels = 6
               audio.position = [ AUX0 AUX1 AUX2 AUX3 AUX4 AUX5 ]
               node.loop.name = "sgv2-speakers"
               node.loop.class = "sgv2.speakers"
               node.passive = true
               stream.dont-remix = true
               channelmix.disable = true
               resample.disable = true
           }}
       }}
    }}
'''


def rms(x):
    return math.sqrt(sum(v * v for v in x) / max(1, len(x)))


def db(x):
    return 20 * math.log10(max(x, 1e-12))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    HOME.mkdir(parents=True, exist_ok=True)
    graph = W / "standin.conf"
    graph.write_text(standin())
    env = {"PATH": "/usr/bin", "HOME": str(HOME), "LC_ALL": "C"}
    done = subprocess.run(["/usr/bin/python3", "-I", "-B", str(W / "parity/ilinux-speaker-parity"), "render",
                           "--graph", str(graph)], env=env, capture_output=True, text=True, timeout=900)
    (OUT / "render.txt").write_text(done.stdout + done.stderr)
    check("render ran", done.returncode == 0, (done.stderr or done.stdout).strip().splitlines()[-1][:200]
          if (done.stderr or done.stdout).strip() else f"exit {done.returncode}")
    folders = sorted(HOME.glob("ilinux-speaker-parity-*"))
    if not folders:
        check("an output folder", False, "none")
        return finish()
    folder = folders[-1]
    manifest = json.loads((folder / "manifest.json").read_text())
    check("ten cases, six links", len(manifest.get("cases", {})) == 10 and len(manifest.get("links", [])) == 6,
          f"{len(manifest.get('cases', {}))} cases; links {manifest.get('links')}")
    inputs = {level: ps.stereo(level) for level in ps.LEVELS}
    worst = 0.0
    for level, volume, name in ps.cases():
        lanes, rate = ps.read_wav(folder / f"{name}.wav")
        left = [f[0] for f in inputs[level]]
        right = [f[1] for f in inputs[level]]
        diffs = []
        for k in range(6):
            lane = lanes[k]
            start = next((i for i, v in enumerate(lane) if abs(v) > 1e-6), 0)
            body = lane[start + int(ps.SETTLE * rate): start + int((ps.SECONDS - 0.2) * rate)]
            source = (left if k % 2 == 0 else right)[int(ps.SETTLE * rate): int((ps.SECONDS - 0.2) * rate)]
            expected = db(rms(source) * GAINS[k] * (volume if k % 2 == 0 else 1.0))
            diffs.append(db(rms(body)) - expected)
        worst = max(worst, max(abs(d) for d in diffs))
        check(f"{name}: each lane at its gain and volume", all(abs(d) < 0.1 for d in diffs),
              "lane errors " + " ".join(f"{d:+.3f}" for d in diffs) + " dB")
    check("every case within 0.1 dB", worst < 0.1, f"worst {worst:.3f} dB")
    return finish()


def finish():
    (OUT / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    failed = [c for c in results["checks"] if c["result"] != "pass"]
    print(f"{len(results['checks']) - len(failed)} of {len(results['checks'])} checks passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
