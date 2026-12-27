"""Shared parts of the live camera scripts: kernel log watch, power and CPU sampling,
the capture tool and a headless browser check. Nothing here saves an image."""
import glob, http.server, json, os, re, secrets, shutil, signal, statistics, subprocess, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CAMSTAT = os.path.join(HERE, "camstat")
CHROMIUM = "/usr/lib/chromium/chromium"
KERNEL = "7.3.0-1-58-ARCH"


class Stop(Exception):
    """Something unexpected: end the run, put everything back, report."""


def read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


# ---------------------------------------------------------------- kernel log
FAULT = re.compile(r"Oops|BUG:|WARNING:|SError|Unable to handle|Internal error|hung task|blocked for more than|"
                   r"soft lockup|rcu.*stall|Kernel panic|(dart|iommu|smmu).*(fault|error)|translation fault", re.I)
ISP_EXPECTED = re.compile(r"ch \d+: sensor 0x|per-module LSC|software camera indicator|no ANE endpoint, no MLVNR|"
                          r"noise filter gains not computed")


def template(msg):
    return re.sub(r"\d+", "#", re.sub(r"0x[0-9a-f]+|\b[0-9a-f]{6,}\b", "#", msg, flags=re.I))


class KernelLog:
    def __init__(self):
        lines = self._journal([])
        if not lines:
            raise Stop("cannot read the kernel log, so a fault could not be noticed")
        self.known = {template(m["MESSAGE"]) for m in lines if isinstance(m.get("MESSAGE"), str)}
        self.cursor = lines[-1]["__CURSOR"]
        self.notes = []

    @staticmethod
    def _journal(extra):
        out = subprocess.run(["journalctl", "-k", "-o", "json", "--no-pager",
                              "--output-fields=MESSAGE,PRIORITY,__CURSOR"] + extra,
                             capture_output=True, text=True, timeout=20).stdout
        return [json.loads(l) for l in out.splitlines() if l.startswith("{")]

    def check(self, step):
        time.sleep(0.4)
        new = self._journal(["--after-cursor=" + self.cursor])
        for m in new:
            self.cursor = m["__CURSOR"]
            msg, prio = m.get("MESSAGE"), int(m.get("PRIORITY", 6))
            if not isinstance(msg, str):
                continue
            isp, fresh = "apple-isp" in msg, template(msg) not in self.known
            if isp or (fresh and prio <= 4):
                self.notes.append({"step": step, "priority": prio, "message": msg[:300]})
            bad = FAULT.search(msg) or (isp and prio <= 4 and not ISP_EXPECTED.search(msg)) or \
                (fresh and prio <= 3 and not isp)
            if bad:
                raise Stop(f"unexpected kernel message during {step}: {msg[:200]}")


# ---------------------------------------------------------------- power, CPU
def hwmon(name, label):
    for d in glob.glob("/sys/class/hwmon/hwmon*"):
        if read(d + "/name") == name:
            for f in glob.glob(d + "/power*_label"):
                if read(f) == label:
                    return f[:-5] + "input"
    return None


def cpu_ticks():
    v = [int(x) for x in read("/proc/stat").splitlines()[0].split()[1:9]]
    return sum(v), sum(v) - v[3] - v[4]


class Sampler(threading.Thread):
    """Every half second: whole-machine power, CPU time and whether the camera has power."""

    def __init__(self, isp):
        super().__init__(daemon=True)
        self.isp, self.rows, self.done = isp, [], threading.Event()
        self.psys = hwmon("macsmc_hwmon", "Total System Power")

    def run(self):
        while not self.done.is_set():
            total, busy = cpu_ticks()
            p = read(self.psys) if self.psys else None
            self.rows.append((time.monotonic(), int(p) / 1e6 if p else None, total, busy,
                              self.isp.powered() if self.isp else None))
            self.done.wait(0.5)

    def window(self, t0, t1):
        rows = [r for r in self.rows if t0 <= r[0] <= t1]
        if len(rows) < 3:
            return None
        w = [r[1] for r in rows if r[1] is not None]
        cores = os.cpu_count() * (rows[-1][3] - rows[0][3]) / max(1, rows[-1][2] - rows[0][2])
        return {"seconds": round(rows[-1][0] - rows[0][0], 1), "samples": len(w),
                "watts_mean": round(statistics.fmean(w), 3) if w else None,
                "watts_median": round(statistics.median(w), 3) if w else None,
                "watts_sd": round(statistics.stdev(w), 3) if len(w) > 1 else None,
                "busy_cores": round(cores, 3)}


# ---------------------------------------------------------------- the camera
class Camera:
    def __init__(self, rehearse=False):
        self.rehearse, self.env = rehearse, dict(os.environ)
        if rehearse:
            self.dev, self.sys = "/dev/fakecam", None
            self.state = os.path.join(ROOT, "rehearsal", "used")
            self.env.update(LD_PRELOAD=os.path.join(ROOT, "rehearsal", "fakecam.so"), FAKECAM_STATE=self.state)
            return
        found = [d for d in glob.glob("/sys/class/video4linux/video*")
                 if os.path.basename(os.path.realpath(d + "/device/driver")) == "apple-isp"]
        if len(found) != 1:
            raise Stop(f"expected one built-in camera, found {len(found)}")
        self.dev, self.sys = "/dev/" + os.path.basename(found[0]), os.path.realpath(found[0] + "/device")

    def detected(self):
        """The driver learns about the camera at its first start. Reading this does not wake it."""
        if self.rehearse:
            return os.path.exists(self.state)
        return read(self.sys + "/sensor") is not None

    def powered(self):
        return None if self.rehearse else read(self.sys + "/power/runtime_status")

    def run(self, *args, timeout=15):
        p = subprocess.Popen([CAMSTAT, *map(str, args)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, env=self.env)
        try:
            out, _ = p.communicate(timeout=timeout)
        except BaseException:
            p.kill()
            try:
                p.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            raise Stop(f"camera tool did not finish: {' '.join(map(str, args))}")
        try:
            return json.loads(out)
        except ValueError:
            raise Stop(f"camera tool ended early (code {p.returncode}): {' '.join(map(str, args))}")

    def info(self):
        r = self.run("info", self.dev)
        if not r["ok"]:
            raise Stop(f"camera did not answer: {r}")
        return r

    def set(self, w, h, fps, **controls):
        r = self.run("set", self.dev, w, h, fps, *[f"{k[1:]}={v}" for k, v in controls.items()])
        if not r["ok"]:
            raise Stop(f"could not set the camera: {r}")
        return r

    def stream(self, w, h, fps, seconds, every, start=0):
        r = self.run("stream", self.dev, w, h, fps, seconds, every, start, timeout=seconds + 25)
        if not r["ok"]:
            raise Stop("stream failed: " + json.dumps({k: v for k, v in r.items() if k not in ("ts", "seq", "stats")}))
        return r


def percentile(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))]


def timing(r):
    """Frame timing from the driver's own timestamps, skipping the first second."""
    ts = [t for t in r["ts"] if t >= 1000] or r["ts"]
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    if not gaps:
        return None
    return {"fps": round(1000 * len(gaps) / (ts[-1] - ts[0]), 2), "gap_ms_median": round(statistics.median(gaps), 2),
            "gap_ms_p99": round(percentile(gaps, .99), 2), "gap_ms_max": round(max(gaps), 2),
            "lost": r["seq"][-1] - r["seq"][0] + 1 - len(r["seq"]), "bad": len(r["bad"])}


KEYS = ("gain", "exposure_100us", "y", "p05", "p50", "p95", "clip_hi", "clip_lo", "cb", "cr",
        "noise_space", "noise_time", "sharp", "bands")


def picture(r, start_ms=0):
    rows = [s for s in r["stats"] if r["ts"][s["n"]] >= start_ms]
    out = {"measured_frames": len(rows)}
    for k in KEYS:
        v = [s[k] for s in rows if s[k] >= 0]
        out[k] = round(statistics.median(v), 4) if v else None
    return out


# ---------------------------------------------------------------- browser
PAGE = """<!doctype html><meta charset=utf-8><video id=v muted playsinline></video><script>
(async () => {
  const r = {};
  try {
    r.cameras = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'videoinput').length;
    const t0 = performance.now();
    const s = await navigator.mediaDevices.getUserMedia({video: %s});
    r.opened_ms = Math.round(performance.now() - t0);
    const t = s.getVideoTracks()[0], g = t.getSettings();
    r.settings = {width: g.width, height: g.height, frameRate: g.frameRate, resizeMode: g.resizeMode};
    v.srcObject = s; v.play();
    await Promise.race([new Promise(k => v.requestVideoFrameCallback(k)), new Promise((_, k) => setTimeout(() => k(new Error('no frame in 8 s')), 8000))]);
    r.first_frame_ms = Math.round(performance.now() - t0);
    await new Promise(k => setTimeout(k, 1000));
    t.stop(); r.ok = true;
  } catch (e) { r.ok = false; r.error = e.name; r.constraint = e.constraint; r.message = String(e.message).slice(0, 120); }
  await fetch(location.pathname, {method: 'POST', body: JSON.stringify(r)});
})();
</script>"""


def browser(constraints, fake=False, seconds=25):
    """Ask Chromium for the camera the way a call page does. No window, no microphone, own empty profile."""
    path, box, got = "/" + secrets.token_hex(8), {}, threading.Event()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            ok = self.path == path
            body = (PAGE % json.dumps(constraints)).encode() if ok else b""
            self.send_response(200 if ok else 404)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            data = self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 65536))
            self.send_response(204)
            self.end_headers()
            if self.path == path:
                box.update(json.loads(data))
                got.set()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    profile = os.path.join(ROOT, "scratch", "chromium-" + secrets.token_hex(4))
    cmd = [CHROMIUM, "--headless=new", "--user-data-dir=" + profile, "--no-first-run", "--no-default-browser-check",
           "--disable-background-networking", "--disable-component-update", "--disable-sync", "--mute-audio",
           "--password-store=basic", "--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream"]
    if fake:
        cmd.append("--use-fake-device-for-media-stream")
    p = subprocess.Popen(cmd + [f"http://127.0.0.1:{srv.server_port}{path}"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        if not got.wait(seconds):
            return {"ok": False, "error": "no answer from the browser"}
        return box
    finally:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, sig)
                p.wait(3)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                pass
        srv.shutdown()
        shutil.rmtree(profile, ignore_errors=True)


# ---------------------------------------------------------------- the run
def preflight(rehearse):
    if not rehearse and os.uname().release != KERNEL:
        raise Stop(f"written for kernel {KERNEL}, this is {os.uname().release}")
    lid = subprocess.run(["busctl", "get-property", "org.freedesktop.login1", "/org/freedesktop/login1",
                          "org.freedesktop.login1.Manager", "LidClosed"], capture_output=True, text=True).stdout.strip()
    if lid != "b false":
        raise Stop("the lid is closed or its state is unknown")


def save(name, result):
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    path = os.path.join(ROOT, "results", f"{name}-{time.strftime('%Y%m%dT%H%M%S')}.json")
    with open(path + ".tmp", "w") as f:
        json.dump(result, f, indent=1)
    os.rename(path + ".tmp", path)
    return path


def on_signals():
    def stop(num, _):
        raise Stop(f"signal {num}")
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, stop)
