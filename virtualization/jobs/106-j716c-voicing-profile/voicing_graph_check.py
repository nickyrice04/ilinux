#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Job 106, in the guest: the capped voicing profile in an isolated PipeWire graph.

Runs in the kit v9 root as the desktop account. Every PipeWire instance here is its own: its own
runtime directory, no sound card, no session manager (links are made with pw-link), and a null
sink named like the protect stage's input as the only output.

1. Generator: speakerguardd's own gen.py makes this Mac's file (protect stage plus voicing sink)
   from the preflight's wiring record; make_voicing_profile.py turns it into stage A. The protect
   stage must come out byte-identical.
2. Real plugin: the profile's voicing module loads with the real sgv2 voicing plugin. Each slider
   position is set as a channel volume (cubic), and the chain's volume control is read back.
3. Stand-in: the same profile text with the voicing plugin replaced by builtin gains (one per
   lane, and the slider control on the left input) plays a test signal into the null sink, which
   is recorded: the volume mapping, the ceilings with over-range input in both polarities, and
   frame-exact pass-through below them. A variant adds the optional bass trim.
"""

import json
import math
import os
import re
import signal
import struct
import subprocess
import sys
import time

W = "/tmp/vg"
OUT = os.path.join(W, "out")
FS = 48000
sys.path.insert(0, W)
import make_voicing_profile as mvp  # noqa: E402

results = {"checks": []}


def check(name, ok, detail):
    results["checks"].append({"name": name, "result": "pass" if ok else "FAIL", "detail": detail})
    print(("pass  " if ok else "FAIL  ") + name + ": " + detail, flush=True)
    return ok


# ---------------------------------------------------------------- WAV (float32)

def write_wav(path, frames, channels):
    data = struct.pack("<%df" % (len(frames) * channels), *[v for f in frames for v in f])
    hdr = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE" + b"fmt " +
           struct.pack("<IHHIIHH", 16, 3, channels, FS, FS * 4 * channels, 4 * channels, 32) +
           b"data" + struct.pack("<I", len(data)))
    with open(path, "wb") as f:
        f.write(hdr + data)


def read_wav(path):
    b = open(path, "rb").read()
    assert b[:4] == b"RIFF" and b[8:12] == b"WAVE"
    i, fmt, data = 12, None, None
    while i + 8 <= len(b):
        cid, size = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", b[i + 8:i + 24])
        elif cid == b"data":
            data = b[i + 8:i + 8 + size]
        i += 8 + size + (size & 1)
    tag, ch, rate, _, _, bits = fmt
    if tag == 0xFFFE:  # extensible: the subformat decides; pw-cat float is IEEE
        tag = 3
    if tag != 3 or bits != 32:
        raise RuntimeError(f"{path}: not float32 ({tag}, {bits})")
    n = len(data) // (4 * ch)
    flat = struct.unpack("<%df" % (n * ch), data[: n * ch * 4])
    return [list(flat[c::ch]) for c in range(ch)], rate


# ---------------------------------------------------------------- PipeWire helpers

DATA_LOOPS = """context.properties = {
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
    context.data-loops = [
        { loop.rt-prio = -1 loop.class = data.rt thread.name = data-loop.0 }
        { loop.rt-prio = -1 loop.class = sgv2.speakers thread.name = sgv2-speakers }
    ]
}
context.spa-libs = {
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}
"""

BASE_MODULES = """    { name = libpipewire-module-protocol-native }
    { name = libpipewire-module-access }
    { name = libpipewire-module-metadata }
    { name = libpipewire-module-client-node }
    { name = libpipewire-module-adapter }
    { name = libpipewire-module-link-factory }
"""

NULL_SINK = """context.objects = [
    { factory = adapter
        args = {
            factory.name = support.null-audio-sink
            node.name = "alsa_output.platform-sound.RawSpeakers"
            media.class = "Audio/Sink"
            audio.rate = 48000
            audio.channels = 6
            audio.position = [ AUX0 AUX1 AUX2 AUX3 AUX4 AUX5 ]
            node.driver = true
            priority.driver = 1000
            monitor.channel-volumes = false
            node.loop.name = "sgv2-speakers"
        }
    }
]
"""


class PipeWire:
    def __init__(self, tag, module_text):
        self.dir = os.path.join(W, tag)
        os.makedirs(self.dir, exist_ok=True)
        conf = DATA_LOOPS + "context.modules = [\n" + BASE_MODULES + module_text + "\n]\n" + NULL_SINK
        self.conf = os.path.join(self.dir, "pipewire.conf")
        open(self.conf, "w").write(conf)
        self.env = dict(os.environ, XDG_RUNTIME_DIR=self.dir, PIPEWIRE_RUNTIME_DIR=self.dir, HOME=W,
                        PIPEWIRE_DEBUG="3")
        self.tag = tag
        self.log = open(os.path.join(self.dir, "pipewire.log"), "w")
        self.proc = subprocess.Popen(["pipewire", "-c", self.conf], env=self.env, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(100):
            if os.path.exists(os.path.join(self.dir, "pipewire-0")):
                break
            time.sleep(0.1)
        self.wplog = open(os.path.join(self.dir, "wireplumber.log"), "w")
        self.wp = subprocess.Popen(["wireplumber"], env=dict(self.env, WIREPLUMBER_DEBUG="2"),
                                   stdout=self.wplog, stderr=subprocess.STDOUT)
        time.sleep(3.0)

    def run(self, *cmd, timeout=10):
        try:
            return subprocess.run(list(cmd), env=self.env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            print(f"timeout: {' '.join(cmd)}", flush=True)
            return subprocess.CompletedProcess(list(cmd), -1, "", "timeout")

    def dump(self):
        r = self.run("pw-dump")
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []

    def node(self, name):
        for o in self.dump():
            if o.get("type") == "PipeWire:Interface:Node" and o.get("info", {}).get("props", {}).get("node.name") == name:
                return o
        return None

    def controls(self, name):
        o = self.node(name)
        if not o:
            return None
        vals = {}
        for p in o.get("info", {}).get("params", {}).get("Props", []) or []:
            ps = p.get("params")
            if isinstance(ps, list):
                for i in range(0, len(ps) - 1, 2):
                    vals[ps[i]] = ps[i + 1]
            for k in ("channelVolumes", "mute", "volume"):
                if k in p:
                    vals[k] = p[k]
        return vals

    def set_slider(self, name, x):
        """The slider as the desktop and the staged tool set it: wpctl's cubic value."""
        o = self.node(name)
        if not o:
            return subprocess.CompletedProcess([], -1, "", "no node")
        r = self.run("wpctl", "set-volume", str(o["id"]), f"{x:.6f}")
        if r.returncode != 0:
            print(f"wpctl set-volume failed: {r.stderr.strip()[-300:]}", flush=True)
        return r

    def ports(self):
        r = self.run("pw-link", "-o", "-i")
        return r.stdout

    def link(self, out_port, in_port):
        r = self.run("pw-link", out_port, in_port)
        if r.returncode != 0 and "File exists" not in r.stderr:
            raise RuntimeError(f"pw-link {out_port} {in_port}: {r.stderr.strip()}")

    def close(self):
        for proc in (self.wp,):
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        self.wplog.close()
        try:
            data = open(os.path.join(self.dir, "wireplumber.log"), errors="replace").read()
            open(os.path.join(OUT, f"wireplumber-{self.tag}.log"), "w").write(data[-100000:])
        except OSError:
            pass
        self.proc.send_signal(signal.SIGTERM)
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.log.close()
        try:
            data = open(os.path.join(self.dir, "pipewire.log"), errors="replace").read()
            open(os.path.join(OUT, f"pipewire-{self.tag}.log"), "w").write(data[-200000:])
        except OSError:
            pass


def wait_ports(pw, prefix, count, timeout=10):
    t0 = time.time()
    while time.time() - t0 < timeout:
        names = [l.strip() for l in pw.ports().splitlines() if l.strip().startswith(prefix + ":")]
        if len(names) >= count:
            return names
        time.sleep(0.1)
    raise RuntimeError(f"ports of {prefix} did not appear: {pw.ports()}")


def play_and_record(pw, filt_capture, filt_playback, stim_path, rec_path, seconds):
    """Record the null sink's monitor and play the stimulus into the filter; WirePlumber links both
    streams from their targets, and the filter's playback from its own target (the null sink)."""
    rec = subprocess.Popen(["pw-cat", "--record", "--target", "alsa_output.platform-sound.RawSpeakers",
                            "--format", "f32", "--rate", str(FS), "--channels", "6",
                            "--channel-map", "AUX0,AUX1,AUX2,AUX3,AUX4,AUX5",
                            "-P", "{ node.name = vg.rec stream.capture.sink = true }", rec_path],
                           env=pw.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(1.5)
    play = subprocess.Popen(["pw-cat", "--playback", "--target", filt_capture, "-P", "{ node.name = vg.play }", stim_path],
                            env=pw.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        play.wait(timeout=seconds + 20)
    except subprocess.TimeoutExpired:
        play.kill()
        raise RuntimeError("playback did not finish: " + pw.run("pw-link", "-l").stdout[-2000:])
    time.sleep(0.8)
    links = pw.run("pw-link", "-l").stdout
    rec.send_signal(signal.SIGINT)
    rec.wait(timeout=10)
    open(rec_path + ".links.txt", "w").write(links)
    return read_wav(rec_path)[0]


# ---------------------------------------------------------------- signals and analysis

def stimulus(seconds, left, right):
    n = int(seconds * FS)
    fade = int(0.01 * FS)
    frames = []
    for i in range(n):
        g = min(1.0, i / fade, (n - 1 - i) / fade)
        frames.append((left(i) * g, right(i) * g))
    return frames


def rms(x):
    return math.sqrt(sum(v * v for v in x) / max(1, len(x)))


def align(rec, expect, probe=4800):
    """Offset of `expect` inside `rec` by the first clearly nonzero sample, refined by least squares."""
    first = lambda x: next(i for i, v in enumerate(x) if abs(v) > 1e-3)
    base = first(rec) - first(expect)
    best, err = base, None
    for d in range(base - 64, base + 65):
        lo = max(0, -d)
        e = sum((rec[i + d] - expect[i]) ** 2 for i in range(lo + 1000, lo + 1000 + probe) if 0 <= i + d < len(rec))
        if err is None or e < err:
            best, err = d, e
    return best


def biquad_lowshelf_db(f, f0, q, gain_db, fs=FS):
    """RBJ cookbook low shelf magnitude (dB) at f."""
    a = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * f0 / fs
    alpha = math.sin(w0) / (2 * q)
    cs = math.cos(w0)
    b0 = a * ((a + 1) - (a - 1) * cs + 2 * math.sqrt(a) * alpha)
    b1 = 2 * a * ((a - 1) - (a + 1) * cs)
    b2 = a * ((a + 1) - (a - 1) * cs - 2 * math.sqrt(a) * alpha)
    a0 = (a + 1) + (a - 1) * cs + 2 * math.sqrt(a) * alpha
    a1 = -2 * ((a - 1) + (a + 1) * cs)
    a2 = (a + 1) + (a - 1) * cs - 2 * math.sqrt(a) * alpha
    w = 2 * math.pi * f / fs
    z1, z2 = complex(math.cos(-w), math.sin(-w)), complex(math.cos(-2 * w), math.sin(-2 * w))
    h = (b0 + b1 * z1 + b2 * z2) / (a0 + a1 * z1 + a2 * z2)
    return 20 * math.log10(abs(h))


def standin(profile_module):
    """The profile's voicing module with the sgv2 voicing plugin replaced by builtin gains."""
    nodes = ['{ type = builtin name = volL label = linear control = { "Mult" = 1.0 "Add" = 0.0 } }',
             '{ type = builtin name = volR label = linear control = { "Mult" = 1.0 "Add" = 0.0 } }']
    nodes += [f'{{ type = builtin name = d{k} label = linear control = {{ "Mult" = 1.0 "Add" = 0.0 }} }}' for k in range(6)]
    links = [f'{{ output = "{"volL" if k % 2 == 0 else "volR"}:Out" input = "d{k}:In" }}' for k in range(6)]
    t = re.sub(r'\{ type = lv2 name = voicing plugin = "[^"]+" \}', " ".join(nodes), profile_module, count=1)
    t = re.sub(r'"voicing:out_(\d+)"', r'"d\1:Out"', t)
    t = t.replace('"voicing:in_0" "voicing:in_1"', '"volL:In" "volR:In"')
    t = t.replace('control = "voicing:volume"', 'control = "volL:Mult"')
    t = re.sub(r"(links = \[)", r"\1 " + " ".join(links), t, count=1)
    t = t.replace('node.name = "sgv2.voicing.j716"', 'node.name = "vg.filter"')
    t = t.replace('node.name = "sgv2.voicing.j716.out"', 'node.name = "vg.filter.out"')
    if "voicing:" in t or "lv2" in t:
        raise RuntimeError("stand-in still names the voicing plugin")
    return t


def diagnose(module_text):
    """Which PipeWire client calls finish against an isolated instance (stderr kept)."""
    pw = PipeWire("diag", module_text)
    lines = []
    try:
        for cmd in (["pw-cli", "info", "0"], ["pw-cli", "ls", "Node"], ["pw-link", "-o", "-i"],
                    ["pw-dump", "-N"], ["pw-dump", "-N", "vg.filter"]):
            env = dict(pw.env, PIPEWIRE_DEBUG="4")
            t0 = time.time()
            try:
                r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=6)
                lines.append(f"$ {' '.join(cmd)}  -> exit {r.returncode} in {time.time() - t0:.1f}s\n{r.stdout[-3000:]}\n--- stderr\n{r.stderr[-4000:]}")
            except subprocess.TimeoutExpired as e:
                err = (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
                out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
                lines.append(f"$ {' '.join(cmd)}  -> TIMEOUT\n{out[-2000:]}\n--- stderr\n{err[-6000:]}")
    finally:
        pw.close()
        open(os.path.join(OUT, "diag.txt"), "w").write("\n\n".join(lines))


def real_plugin_part(pv, s_cap, ceilings):
    # the real plugin: the slider reaches the chain's control as s_cap * x
    pw = PipeWire("real", pv)
    try:
      try:
        ctl = pw.controls("sgv2.voicing.j716")
        loaded = ctl is not None
        check("real plugin: voicing sink loads", loaded, "node sgv2.voicing.j716 present" if loaded else open(os.path.join(pw.dir, "pipewire.log")).read()[-1500:])
        if loaded:
            json.dump(ctl, open(os.path.join(OUT, "real-controls-initial.json"), "w"), indent=1)
            got_ceilings = [(ctl.get(f"ilc{k}:Min"), ctl.get(f"ilc{k}:Max")) for k in range(6)]
            ok = all(lo is not None and abs(hi - ceilings[k]) < 1e-6 and abs(lo + ceilings[k]) < 1e-6 for k, (lo, hi) in enumerate(got_ceilings))
            check("real plugin: ceilings in the live graph", ok, json.dumps(got_ceilings))
            # the graph maps volume to its control once it runs: keep a quiet stream playing meanwhile
            hold = os.path.join(W, "hold.wav")
            write_wav(hold, stimulus(20.0, lambda i: 0.01 * math.sin(2 * math.pi * 1000 * i / FS), lambda i: 0.0), 2)
            player = subprocess.Popen(["pw-cat", "--playback", "--target", "sgv2.voicing.j716", "-P", "{ node.name = vg.hold }", hold],
                                      env=pw.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(2.0)
            rows = []
            try:
                # pw-dump's Props keep a snapshot of this control (speakerguardd's README says so);
                # the filter graph logs every write it makes, so the check reads those
                log = os.path.join(pw.dir, "pipewire.log")
                for x in (1.0, 0.8, 0.5, 0.2, 0.05, 0.0):
                    pw.set_slider("sgv2.voicing.j716", x)
                    time.sleep(0.6)
                    pw.log.flush()
                    writes = re.findall(r"\('volume'\) from \S+ to (\S+)", open(log, errors="replace").read())
                    rows.append((x, float(writes[-1]) if writes else None))
                open(os.path.join(OUT, "real-links.txt"), "w").write(pw.run("pw-link", "-l").stdout)
            finally:
                player.kill()
                player.wait()
            ok = all(v is not None and abs(v - s_cap * x) < 1e-5 for x, v in rows)
            check("real plugin: slider to chain control", ok,
                  "; ".join(f"slider {x:.2f} -> {v} (want {s_cap * x:.6f})" for x, v in rows))
      except Exception as e:
        check("real plugin: ran", False, f"{type(e).__name__}: {e}")
    finally:
        pw.close()


def main():
    os.makedirs(OUT, exist_ok=True)
    stage = "A"
    s_cap, wdb, tdb, _ = mvp.STAGES[stage]
    wc, tc = 10 ** (wdb / 20), 10 ** (tdb / 20)
    ceilings = [wc] * 4 + [tc] * 2

    # 1. the vendor's generator and the profile
    sys.path.insert(0, "/usr/lib/speakerguardd-v2")
    import gen
    d = json.load(open(os.path.join(W, "wiring.json")))
    w, c = d["wiring"], dict(d["machine"], aid=d["wiring"]["aid"])
    wt = (w["unit_channels"], w["sense_ports"], w["hash"])
    vendor_full = gen.pipewire_conf("j716", c, wt, voicing_pre=True)
    open(os.path.join(OUT, "vendor-j716.conf"), "w").write(vendor_full)
    prof_full = mvp.profile(vendor_full, stage)
    open(os.path.join(OUT, "profile-j716-stage-A.conf"), "w").write(prof_full)
    vb, vv, va = mvp.split_voicing(vendor_full)
    pb, pv, pa = mvp.split_voicing(prof_full)
    check("generator: protect stage unchanged", pb.startswith(vb) and pa == va and len(re.findall(r'sgv2\.stage\s*=\s*"protect"', vb)) == 1,
          f"text before the voicing module {len(vb)} bytes, identical; after {len(va)} bytes, identical")
    check("generator: vendor mapping", 'outputs = [ "voicing:out_0" "voicing:out_1" "voicing:out_2" "voicing:out_3" "voicing:out_4" "voicing:out_5" ]' in vv,
          "unit lanes 0..5 on AUX0..5 (wiring " + w["hash"] + ")")
    variants = {"A": pv, "A-trim": mvp.split_voicing(mvp.profile(vendor_full, stage, bass_trim_db=-6.0))[1]}

    diagnose(standin(variants["A"]))

    # 3. the stand-in: recorded audio
    n_sec = 2.0
    n = int(n_sec * FS)
    ramp = lambda i: 2.0 * (i / n) * math.sin(2 * math.pi * 997 * i / FS)
    tone = lambda i: 0.5 * math.sin(2 * math.pi * 1000 * i / FS)
    stim = stimulus(n_sec, tone, ramp)
    stim_path = os.path.join(W, "stim.wav")
    write_wav(stim_path, stim, 2)
    left = [f[0] for f in stim]
    right = [f[1] for f in stim]
    for name in ("A",):
        pw = PipeWire("standin-" + name, standin(variants[name]))
        try:
          try:
            if not pw.node("vg.filter"):
                check(f"stand-in {name}: loads", False, open(os.path.join(pw.dir, "pipewire.log")).read()[-1500:])
                continue
            mapping = []
            for x in (1.0, 0.5):
                pw.set_slider("vg.filter", x)
                time.sleep(0.3)
                lanes = play_and_record(pw, "vg.filter", "vg.filter.out", stim_path, os.path.join(pw.dir, f"rec-{x}.wav"), n_sec)
                # volume: lane 0 carries the left tone through the slider control (below its ceiling)
                d0 = align(lanes[0], [v * s_cap * x for v in left])
                seg = lanes[0][d0 + n // 4: d0 + 3 * n // 4]
                got = rms(seg) / rms(left[n // 4: 3 * n // 4])
                mapping.append((x, got))
                # ceilings and pass-through: lanes 1, 3, 5 carry the right ramp, no volume, up to 2.0 peak
                for k in (1, 3, 5):
                    expect = [max(-ceilings[k], min(ceilings[k], v)) for v in right]
                    dk = align(lanes[k], expect)
                    span = range(max(0, -dk), min(len(expect), len(lanes[k]) - dk))
                    err = max(abs(lanes[k][i + dk] - expect[i]) for i in span)
                    pk_pos, pk_neg = max(lanes[k]), min(lanes[k])
                    clipped = sum(1 for v in right if abs(v) > ceilings[k])
                    check(f"stand-in {name}, slider {x}: lane {k} ceiling", abs(pk_pos - ceilings[k]) < 1e-6 and abs(pk_neg + ceilings[k]) < 1e-6 and err < 1e-6,
                          f"peaks {pk_pos:+.7f}/{pk_neg:+.7f} (ceiling {ceilings[k]:.7f} = {20 * math.log10(ceilings[k]):.2f} dBFS); "
                          f"{len(span)} frames match the clipped input within {err:.1e}; {clipped} input frames above the ceiling")
                # tweeter lane 4 carries the left tone: clipped exactly when 0.5 * s_cap * x exceeds its ceiling
                d4 = align(lanes[4], [max(-tc, min(tc, v * s_cap * x)) for v in left])
                pk4 = max(abs(v) for v in lanes[4])
                want4 = min(tc, 0.5 * s_cap * x)
                check(f"stand-in {name}, slider {x}: lane 4 level", abs(pk4 - want4) < 2e-4, f"peak {pk4:.6f}, want {want4:.6f}")
            check(f"stand-in {name}: recorded slider mapping", all(abs(g - s_cap * x) < 1e-4 for x, g in mapping),
                  "; ".join(f"slider {x}: gain {g:.6f} (want {s_cap * x:.6f})" for x, g in mapping))
          except Exception as e:  # record and go on to the next variant
            check(f"stand-in {name}: ran", False, f"{type(e).__name__}: {e}")
        finally:
            pw.close()

    # 4. the bass trim variant: lane 0 (woofer, trimmed) against lane 4 (tweeter, untrimmed)
    pw = PipeWire("standin-A-trim", standin(variants["A-trim"]))
    try:
      try:
        if pw.node("vg.filter"):
            rows = []
            for f in (40.0, 80.0, 150.0, 300.0, 1000.0):
                sig = lambda i, f=f: 0.2 * math.sin(2 * math.pi * f * i / FS)
                st = stimulus(1.5, sig, lambda i: 0.0)
                p = os.path.join(W, f"trim-{int(f)}.wav")
                write_wav(p, st, 2)
                pw.set_slider("vg.filter", 1.0)
                lanes = play_and_record(pw, "vg.filter", "vg.filter.out", p, os.path.join(pw.dir, f"rec-trim-{int(f)}.wav"), 1.5)
                s0 = max(range(len(lanes[4])), key=lambda i: abs(lanes[4][i]))
                a0 = rms(lanes[0][s0 - 12000: s0 + 12000]) if s0 > 12000 else rms(lanes[0])
                a4 = rms(lanes[4][s0 - 12000: s0 + 12000]) if s0 > 12000 else rms(lanes[4])
                got = 20 * math.log10(a0 / a4)
                want = biquad_lowshelf_db(f, 150.0, 0.707, -6.0)
                rows.append((f, got, want))
            check("stand-in A-trim: woofer low shelf matches the RBJ shelf", all(abs(g - w_) < 0.1 for _, g, w_ in rows),
                  "; ".join(f"{f:.0f} Hz {g:+.2f} dB (RBJ {w_:+.2f})" for f, g, w_ in rows))
        else:
            check("stand-in A-trim: loads", False, open(os.path.join(pw.dir, "pipewire.log")).read()[-1500:])
      except Exception as e:
        check("stand-in A-trim: ran", False, f"{type(e).__name__}: {e}")
    finally:
        pw.close()

    # last: the real plugin (it needs this Mac's published parameters, which a VM does not have)
    real_plugin_part(variants["A"], s_cap, ceilings)

    json.dump(results, open(os.path.join(OUT, "results.json"), "w"), indent=1)
    failed = [c for c in results["checks"] if c["result"] != "pass"]
    print(f"{len(results['checks']) - len(failed)} passed, {len(failed)} failed")
    if not failed:
        print("VOICING_PROFILE_CHECKS_PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
