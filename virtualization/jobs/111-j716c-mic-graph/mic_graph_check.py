#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Job 111, in the guest: the J716 microphone graph (tools/usb1-omarchy/desktop/) in isolated PipeWire.

Runs in the kit v9 root as the desktop account. No sound card: a three-channel null node stands in
for the microphones.

0. install-desktop, the real installer, writes the add-ons into a fresh home (only its sound-card
   check is pointed at a stand-in; the limiter check is the real one, against this root).
1. Exact files: PipeWire with a stand-in named and tagged like the card's capture device
   (alsa_input.platform-sound.RawMics, api.alsa.path hw:AppleJ716HPAI,0), and WirePlumber with the
   installed rule. WirePlumber must build the filter from mic-j716.json, make its output the default
   source, and hide the raw device, with no graph error in its log.
2. Gain: the same graph (its filter.graph unchanged) loaded by PipeWire with its capture aimed at a
   stand-in that can be fed. A 1 kHz tone on all three channels must come out 36.1 dB louder (two 8x
   boosts of the three-microphone average), less the output's own volume; a loud tone must stop at
   the limiter's 0.891 threshold.
"""
import importlib.machinery
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import signal
import struct
import subprocess
import sys
import time

W = "/tmp/mt"
HOME = os.path.join(W, "home")
OUT = os.path.join(W, "out")
FS = 48000
results = {"checks": []}


def check(name, ok, detail):
    results["checks"].append({"name": name, "result": "pass" if ok else "FAIL", "detail": detail})
    print(("pass  " if ok else "FAIL  ") + name + ": " + detail, flush=True)
    return ok


def write_wav(path, frames, channels):
    data = struct.pack("<%df" % (len(frames) * channels), *[v for f in frames for v in f])
    hdr = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE" + b"fmt " +
           struct.pack("<IHHIIHH", 16, 3, channels, FS, FS * 4 * channels, 4 * channels, 32) +
           b"data" + struct.pack("<I", len(data)))
    with open(path, "wb") as f:
        f.write(hdr + data)


def read_wav(path):
    b = open(path, "rb").read()
    i, fmt, data = 12, None, None
    while i + 8 <= len(b):
        cid, size = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", b[i + 8:i + 24])
        elif cid == b"data":
            data = b[i + 8:i + 8 + size]
        i += 8 + size + (size & 1)
    tag, ch, _, _, _, bits = fmt
    if tag == 0xFFFE:
        tag = 3
    if tag != 3 or bits != 32:
        raise RuntimeError(f"{path}: not float32 ({tag}, {bits})")
    n = len(data) // (4 * ch)
    flat = struct.unpack("<%df" % (n * ch), data[: n * ch * 4])
    return [list(flat[c::ch]) for c in range(ch)]


def db(x):
    return 20 * math.log10(max(x, 1e-12))


def rms(x):
    return math.sqrt(sum(v * v for v in x) / max(1, len(x)))


CONTEXT = """context.properties = {
    default.clock.rate = 48000
    default.clock.allowed-rates = [ 48000 ]
    default.clock.quantum = 512
    default.clock.min-quantum = 512
    default.clock.max-quantum = 512
    core.daemon = true
    core.name = pipewire-0
    support.dbus = false
    mem.allow-mlock = false
    log.level = 2
}
context.spa-libs = {
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}
"""
MODULES = """    { name = libpipewire-module-protocol-native }
    { name = libpipewire-module-access }
    { name = libpipewire-module-metadata }
    { name = libpipewire-module-client-node }
    { name = libpipewire-module-adapter }
    { name = libpipewire-module-link-factory }
"""


def mics(name, extra=""):
    return f"""    {{ factory = adapter
        args = {{
            factory.name = support.null-audio-sink
            node.name = "{name}"
            node.description = "stand-in microphones"
            media.class = "Audio/Source/Virtual"
            audio.rate = 48000
            audio.channels = 3
            audio.position = [ AUX0 AUX1 AUX2 ]
            node.driver = true
            priority.driver = 1000
            {extra}
        }}
    }}
"""


class PipeWire:
    def __init__(self, tag, modules="", objects=""):
        self.tag = tag
        self.dir = os.path.join(W, tag)
        os.makedirs(self.dir, exist_ok=True)
        conf = (CONTEXT + "context.modules = [\n" + MODULES + modules + "\n]\n" +
                "context.objects = [\n" + objects + "\n]\n")
        self.conf = os.path.join(self.dir, "pipewire.conf")
        open(self.conf, "w").write(conf)
        self.env = dict(os.environ, XDG_RUNTIME_DIR=self.dir, PIPEWIRE_RUNTIME_DIR=self.dir, HOME=HOME,
                        PIPEWIRE_DEBUG="3")
        self.env.pop("XDG_CONFIG_HOME", None)
        self.log = open(os.path.join(self.dir, "pipewire.log"), "w")
        self.proc = subprocess.Popen(["pipewire", "-c", self.conf], env=self.env, stdout=self.log,
                                     stderr=subprocess.STDOUT)
        for _ in range(100):
            if os.path.exists(os.path.join(self.dir, "pipewire-0")):
                break
            time.sleep(0.1)
        self.wplog = open(os.path.join(self.dir, "wireplumber.log"), "w")
        self.wp = subprocess.Popen(["wireplumber"], env=dict(self.env, WIREPLUMBER_DEBUG="3"),
                                   stdout=self.wplog, stderr=subprocess.STDOUT)
        time.sleep(4.0)

    def run(self, *cmd, timeout=15):
        try:
            return subprocess.run(list(cmd), env=self.env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(list(cmd), -1, "", "timeout")

    def dump(self):
        r = self.run("pw-dump")
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []

    def node(self, name):
        for o in self.dump():
            if o.get("type") == "PipeWire:Interface:Node" and o.get("info", {}).get("props", {}).get("node.name") == name:
                return o
        return None

    def volumes(self, name):
        o = self.node(name)
        for p in (o or {}).get("info", {}).get("params", {}).get("Props", []) or []:
            if "channelVolumes" in p:
                return p["channelVolumes"], p.get("mute")
        return None, None

    def ports(self, node_name, direction):
        r = self.run("pw-link", "-o" if direction == "out" else "-i")
        return [l.strip() for l in r.stdout.splitlines() if l.strip().startswith(node_name + ":")]

    def close(self):
        for proc, log in ((self.wp, self.wplog), (self.proc, self.log)):
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            log.close()
        for name in ("wireplumber.log", "pipewire.log"):
            try:
                data = open(os.path.join(self.dir, name), errors="replace").read()
                open(os.path.join(OUT, f"{self.tag}-{name}"), "w").write(data[-200000:])
            except OSError:
                pass

    def wplog_text(self):
        self.wplog.flush()
        return open(os.path.join(self.dir, "wireplumber.log"), errors="replace").read()


def tone(seconds, level_db_rms, channels=3, freq=1000.0):
    amplitude = 10 ** (level_db_rms / 20) * math.sqrt(2)
    n, fade = int(seconds * FS), int(0.02 * FS)
    frames = []
    for i in range(n):
        g = min(1.0, i / fade, (n - 1 - i) / fade)
        v = amplitude * g * math.sin(2 * math.pi * freq * i / FS)
        frames.append((v,) * channels)
    return frames


def install():
    loader = importlib.machinery.SourceFileLoader("install_desktop", os.path.join(W, "install-desktop"))
    spec = importlib.util.spec_from_loader("install_desktop", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    card = Path(W) / "stand-in-card" / "AppleJ716HPAI"
    card.mkdir(parents=True, exist_ok=True)
    module.CARD = card  # the limiter check stays the real one
    home = module.Home(HOME)
    files = module.files_from(folder=W)
    module.install(home, files, "job 111", restart=False)
    return module, home


def phase1(home):
    pw = PipeWire("exact", objects=mics("alsa_input.platform-sound.RawMics",
                                        'api.alsa.path = "hw:AppleJ716HPAI,0"\n            node.nick = "RawMics"'))
    try:
        time.sleep(2.0)
        out = pw.node("effect_output.j716-mic")
        cap = pw.node("audio_effect.j716-mic")
        props = (out or {}).get("info", {}).get("props", {})
        check("the filter's output source exists", bool(out) and props.get("media.class") == "Audio/Source",
              f"media.class {props.get('media.class')}, priority.session {props.get('priority.session')}")
        check("the filter's capture stream exists", bool(cap),
              f"target {((cap or {}).get('info', {}).get('props', {})).get('target.object')}")
        default = pw.run("wpctl", "inspect", "@DEFAULT_AUDIO_SOURCE@").stdout
        name = re.search(r'node\.name = "([^"]+)"', default)
        check("it is the default source", bool(name) and name.group(1) == "effect_output.j716-mic",
              name.group(1) if name else default.strip()[:200])
        visible = [o.get("info", {}).get("props", {}).get("node.name") for o in pw.dump()
                   if o.get("type") == "PipeWire:Interface:Node"]
        check("the raw device is hidden from applications", "alsa_input.platform-sound.RawMics" not in visible,
              ", ".join(n for n in visible if n))
        log = pw.wplog_text()
        bad = [l for l in log.splitlines() if re.search(r"Unable to load filter graph|filter-chain.*(error|fail)|lv2.*(fail|error)", l, re.I)]
        check("WirePlumber loaded the graph without an error", not bad, "; ".join(bad[:3]) or "no graph errors")
        links = pw.run("pw-link", "-l").stdout
        open(os.path.join(OUT, "exact-links.txt"), "w").write(links)
    finally:
        pw.close()


def phase2(module, home):
    graph = json.loads(Path(home.audio).read_text())
    graph["capture.props"]["target.object"] = "ilinux.test-mics"
    args = json.dumps(graph)
    pw = PipeWire("gain", modules=f"    {{ name = libpipewire-module-filter-chain args = {args} }}\n",
                  objects=mics("ilinux.test-mics"))
    try:
        time.sleep(1.0)
        for label, level, seconds in (("quiet", -60.0, 3.0), ("loud", -20.0, 3.0)):
            stim = os.path.join(W, f"{label}.wav")
            rec_path = os.path.join(OUT, f"{label}-recorded.wav")
            write_wav(stim, tone(seconds, level), 3)
            rec = subprocess.Popen(["pw-cat", "--record", "--target", "effect_output.j716-mic", "--format", "f32",
                                    "--rate", str(FS), "--channels", "1", "-P", "{ node.name = mt.rec }", rec_path],
                                   env=pw.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            time.sleep(1.5)
            play = subprocess.Popen(["pw-cat", "--playback", "--format", "f32", "--rate", str(FS), "--channels", "3",
                                     "--channel-map", "AUX0,AUX1,AUX2",
                                     "-P", "{ node.name = mt.play node.autoconnect = false }", stim],
                                    env=pw.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            outs, ins = [], []
            for _ in range(50):
                outs, ins = pw.ports("mt.play", "out"), pw.ports("ilinux.test-mics", "in")
                if len(outs) == 3 and len(ins) == 3:
                    break
                time.sleep(0.1)
            for o, i in zip(sorted(outs), sorted(ins)):
                pw.run("pw-link", o, i)
            play.wait(timeout=seconds + 20)
            time.sleep(0.8)
            links = pw.run("pw-link", "-l").stdout
            open(os.path.join(OUT, f"{label}-links.txt"), "w").write(links)
            volume, mute = pw.volumes("effect_output.j716-mic")
            rec.send_signal(signal.SIGINT)
            rec.wait(timeout=10)
            samples = read_wav(rec_path)[0]
            vol = (volume or [1.0])[0]
            if label == "quiet":
                loudest = max(range(0, max(1, len(samples) - FS), FS // 10), key=lambda s: rms(samples[s:s + FS // 10]))
                middle = samples[loudest:loudest + FS // 2]
                gain = db(rms(middle)) - level
                expected = db(64.0) + db(vol)
                check("a quiet tone comes out 36.1 dB louder, less the output's volume",
                      abs(gain - expected) < 1.0 and not mute,
                      f"measured {gain:+.2f} dB, expected {expected:+.2f} dB (output volume {vol:.3f}, mute {mute})")
            else:
                peak = max((abs(v) for v in samples), default=0.0)
                ceiling = 0.891 * vol
                check("a loud tone stops at the limiter", 0.5 * ceiling < peak <= ceiling * 1.06,
                      f"peak {peak:.4f} ({db(peak):+.1f} dBFS), ceiling {ceiling:.4f} (0.891 x volume {vol:.3f})")
    finally:
        pw.close()


def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(HOME, exist_ok=True)
    try:
        module, home = install()
        check("install-desktop installed the add-ons", Path(home.rule).exists() and Path(home.audio).exists(),
              f"rule {home.rule}")
        phase1(home)
        phase2(module, home)
    except Exception as error:  # noqa: BLE001 - every failure must land in the report
        check("the check ran to the end", False, f"{type(error).__name__}: {error}")
    open(os.path.join(OUT, "results.json"), "w").write(json.dumps(results, indent=1) + "\n")
    failed = [c for c in results["checks"] if c["result"] != "pass"]
    print(f"{len(results['checks']) - len(failed)} of {len(results['checks'])} checks passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
