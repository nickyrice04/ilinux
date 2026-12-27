#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Guarded, bounded browser graphics and video trial for summit/webapps.

  python3 -I -B runner/trial.py [--modes software,default,angle-gl,angle-vulkan]
                                [--pages webgl2,canvas2d,webgpu,video,webcodecs]
                                [--window 06:47-07:03] [--budget 420] [--out DIR] [--dry-run]

Runs the installed Chromium with --headless (its private virtual display), one
mode at a time, each in a new bubblewrap sandbox: new user, PID, network, IPC
and UTS namespaces (no network but loopback, no ports), a throwaway HOME and
profile on tmpfs, no /run/user (no session bus, Wayland, PipeWire or portal),
no device nodes except the GPU render nodes in GPU modes (never the display
nodes), a fake machine-id and hostname, only the test pages and fixtures
visible from the home directory. Chromium's own sandbox stays on and is read
back from chrome://sandbox. DevTools runs over --remote-debugging-pipe (fds
3 and 4). No unsafe flag is ever passed (see DENY); the GPU blocklist is
never bypassed.

Before any browser starts (exit 3 if one fails): inside --window
(America/New_York), the shared lock taken non-blocking and exclusive
(/run/user/UID/eyelinux-v10.lock, flock), mains power online, SoC die below
60 C, kernel log readable and free of GPU/DRM trouble for 15 minutes.
While running (exit 4, browser killed at once): SoC die above 70 C, any new
kernel line from the GPU driver or a DRM/DART/DCP error line, a Chromium GPU
process crash, or the window or --budget running out. A GPU process that
fails to initialise and falls back is a result, not an abort.

Results: OUT/results.json, OUT/summary.txt, OUT/guard.json and, per mode,
OUT/MODE.chromium.log holding only graphics/media/sandbox/error lines (hex
values redacted). No unfiltered kernel or browser log is kept.
Exit: 0 completed (failed checks are findings, see summary.txt), 2 usage or
tool error, 3 refused, 4 aborted.
"""
import argparse
import datetime as dt
import fcntl
import glob
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TZ = ZoneInfo("America/New_York")
PAGES = ("webgl2", "canvas2d", "webgpu", "video", "webcodecs")
OPTIONAL = ("webwork","video-events")
PAGE_TIMEOUT = {"video": 45, "webgpu": 40}
PAGE_TIMEOUT_DEFAULT = 25
MODE_MIN_S = 60          # do not start a mode with less time than this left
EXTRA_RO = []            # extra read-only binds (tests only)
COMMON = ["--headless", "--remote-debugging-pipe", "--user-data-dir=/tmp/home/profile", "--no-first-run",
          "--no-default-browser-check", "--password-store=basic", "--disable-background-networking",
          "--disable-component-update", "--disable-sync", "--disable-extensions", "--mute-audio",
          "--deny-permission-prompts", "--host-resolver-rules=MAP * ~NOTFOUND", "--window-size=800,600",
          "--enable-logging=stderr", "--log-level=1"]
# Each mode is a choice a user could make for one app; none is a bypass.
MODES = {
    "software": {"gpu": False, "flags": ["--disable-gpu"],
                 "why": "no GPU device in the sandbox, GPU disabled: CPU raster and compositing"},
    # Headless forces software rendering unless --enable-gpu (docs/gpu/using-gpu-hardware-in-headless-chrome.md);
    # the flag only lifts that, the GPU blocklist still applies. Headless hands EGL_DEFAULT_DISPLAY to EGL, and
    # Mesa's default platform is X11, which does not exist here: EGL_PLATFORM=surfaceless (Mesa/glvnd) stands in
    # for the Wayland display of a desktop session. It changes no Chromium policy.
    "default": {"gpu": True, "flags": ["--enable-gpu"], "env": {"EGL_PLATFORM": "surfaceless"},
                "why": "Chromium's own GPU choice (headless: --enable-gpu, nothing forced)"},
    "angle-gl": {"gpu": True, "flags": ["--enable-gpu", "--use-gl=angle", "--use-angle=gl-egl"],
                 "env": {"EGL_PLATFORM": "surfaceless"},
                 "why": "ANGLE on Mesa OpenGL through EGL, the path --use-angle=gl takes on Wayland"},
    "angle-vulkan": {"gpu": True, "flags": ["--enable-gpu", "--use-gl=angle", "--use-angle=vulkan", "--enable-features=Vulkan",
                                            "--disable-vulkan-surface"], "env": {"EGL_PLATFORM": "surfaceless"},
                     "why": "ANGLE and Skia on Mesa Vulkan (headless form from the Chromium docs: no presentation surface)"},
}
# Mirror only the two known Omarchy features, never arbitrary live configuration.
OMARCHY = "TouchpadOverscrollHistoryNavigation,OverlayScrollbar"
SURFACE = {
    "wl-default": ("wayland", [], "", "Omarchy Wayland default"),
    "wl-early": ("wayland", ["--gpu-sandbox-start-early"], "", "Engage GPU sandbox before driver initialization"),
    "wl-early-vk": ("wayland", ["--gpu-sandbox-start-early","--use-angle=vulkan"],
                    ",Vulkan,VulkanFromANGLE,DefaultANGLEVulkan", "Early GPU sandbox and ANGLE Vulkan"),
    "wl-gl": ("wayland", ["--use-angle=gl"], "", "ANGLE desktop GL"),
    "wl-egl": ("wayland", ["--use-gl=angle","--use-angle=gl-egl"], "", "ANGLE EGL"),
    "wl-vulkan": ("wayland", ["--use-angle=vulkan"], ",Vulkan,VulkanFromANGLE,DefaultANGLEVulkan",
                  "Vulkan with a presentation surface"),
    "wl-minimal": ("wayland", [], ",Vulkan", "Enable Vulkan with default ANGLE"),
    "wl-dual": ("wayland", ["--use-angle=vulkan"], ",Vulkan", "Enable Vulkan and select ANGLE Vulkan"),
    "wl-angle": ("wayland", ["--use-angle=vulkan"], "", "Select ANGLE Vulkan only"),
    "wl-compute": ("wayland", ["--use-gl=angle","--use-angle=vulkan","--disable-vulkan-surface"],
                   ",Vulkan", "Vulkan without direct presentation"),
    "x11": ("x11", [], "", "Default ANGLE on private XWayland"),
}
for key,(platform,flags,features,desc) in SURFACE.items():
    MODES[key] = dict(gpu=True, surface=platform, why=desc,
                      flags=["--ozone-platform=" + platform, "--ozone-platform-hint=wayland",
                             "--enable-features=" + OMARCHY + features, *flags])
for key, ref in (("wl-sync","wl-default"), ("wl-sync-vk","wl-vulkan")):
    MODES[key] = dict(MODES[ref],env={"MESA_SHADER_CACHE_DISABLE":"true","mesa_glthread":"false"},
                      why="Test GPU sandbox activation without threaded GL or the Mesa disk cache")
DENY = re.compile(r"^--(no-sandbox|disable-gpu-sandbox|disable-setuid-sandbox|disable-namespace-sandbox|"
                  r"disable-seccomp-filter-sandbox|no-zygote|single-process|in-process-gpu|ignore-gpu-blocklist|"
                  r"ignore-gpu-blacklist|enable-unsafe-webgpu|enable-unsafe-swiftshader|disable-web-security|"
                  r"allow-file-access-from-files|allow-file-access|disable-site-isolation-trials|"
                  r"use-fake-ui-for-media-stream|use-fake-device-for-media-stream|remote-debugging-port|"
                  r"remote-debugging-address|remote-allow-origins|disable-gpu-driver-bug-workarounds|"
                  r"disable-gpu-watchdog|gpu-no-context-lost|test-type)(=|$)")
FEATURE_KEYS = ("2d_canvas", "gpu_compositing", "webgl", "webgl2", "webgpu", "rasterization", "video_decode",
                "video_encode", "opengl", "vulkan", "multiple_raster_threads", "skia_graphite", "canvas_oop_rasterization")

# Kernel lines. Firewall lines carry addresses: never even matched.
KMSG_SKIP = re.compile(r"UFW|MAC=|SRC=|DST=")
KMSG_GPU = re.compile(r"\b(aurora|asahi|agx)\b", re.I)            # the GPU driver: any new line aborts
PROBLEM = r"(fault\w*|err|errors?|time ?outs?|timed out|hang|hung|resets?|lost|fail\w*|oops|bug|crash\w*|panic|warn\w*|abort\w*)"
KMSG_DRM = re.compile(rf"\b(drm|dart|iommu|gpu)\b.*\b{PROBLEM}\b", re.I)
# The display coprocessor logs routine RTKit lines (some say "reset"); only clear failures count.
KMSG_DCP = re.compile(r"\b(dcp|apple-dcp)\b.*\b(crash\w*|panic|fault\w*|time ?outs?|timed out|oops|bug|fail\w*|err|errors?)\b", re.I)
KMSG_SPLAT = re.compile(r"^(WARNING:|BUG:|Oops|Kernel panic|Unable to handle|Internal error|Call trace)", re.I)
HEX = re.compile(r"0x[0-9a-fA-F]{4,}")

# Chromium 153: a GPU process whose initialisation fails logs "gpu initialization completed init_success:0"
# (gpu_main.cc) and exits with RESULT_CODE_GPU_DEAD_ON_ARRIVAL (4); the browser then logs "GPU process exited
# unexpectedly: exit_code=N" where N is the raw wait status (base/process/kill_posix.cc): 4 << 8 = 1024 for that
# exit, below 256 for death by a signal (11/139 SIGSEGV, 5/133 SIGTRAP, 6/134 SIGABRT, 31/159 SIGSYS, ...).
GPU_INIT_FAIL = re.compile(r"init_success:0|Exiting GPU process due to errors during initialization|"
                           r"GPU process failed to initialize|GPU initialization failed", re.I)
GPU_EXIT = re.compile(r"GPU process exited unexpectedly: exit_code=(-?\d+)")
DEAD_ON_ARRIVAL_RAW = 4 << 8
GPU_FATAL = re.compile(r"GPU process isn't usable|GPU process launch failed|GPU process crashed", re.I)
BROWSER_KEEP = re.compile(r"gpu|angle|egl|vulkan|mesa|dawn|webgpu|viz|skia|media|decod|vaapi|v4l2|sandbox|zygote|"
                          r"bwrap|:ERROR:|:FATAL:|Check failed", re.I)
SANDBOX_KEYS = ("Layer 1 Sandbox", "PID namespaces", "Network namespaces", "Seccomp-BPF sandbox",
                "Seccomp-BPF sandbox supports TSYNC", "Ptrace Protection with Yama LSM")
SHADOW_TEXT_JS = """(() => {
  const parts = [document.body ? document.body.innerText : ''];
  const visit = (root) => { for (const el of root.querySelectorAll('*')) if (el.shadowRoot) {
    for (const c of el.shadowRoot.children) if (c.innerText) parts.push(c.innerText);
    visit(el.shadowRoot); } };
  visit(document);
  return parts.join('\\n');
})()"""


class Abort(Exception):
    pass


# ---------------- guards ----------------

def read_text(p):
    try:
        return Path(p).read_text().strip()
    except OSError:
        return None


def soc_die_c(sysfs="/sys"):
    for z in sorted(glob.glob(f"{sysfs}/class/thermal/thermal_zone*")):
        if "soc_die" in (read_text(f"{z}/type") or ""):
            v = read_text(f"{z}/temp")
            if v and v.lstrip("-").isdigit():
                return int(v) / 1000
    for h in sorted(glob.glob(f"{sysfs}/class/hwmon/hwmon*")):
        if "soc_die" in (read_text(f"{h}/name") or ""):
            v = read_text(f"{h}/temp1_input")
            if v and v.lstrip("-").isdigit():
                return int(v) / 1000
    return None


def all_temps_max_c(sysfs="/sys"):
    """Every hwmon temperature once (SMC reads are slow): start and end only, reported, never a gate."""
    vals = []
    for f in glob.glob(f"{sysfs}/class/hwmon/hwmon*/temp*_input"):
        v = read_text(f)
        if v and v.lstrip("-").isdigit() and 0 < int(v) < 150000:
            vals.append(int(v) / 1000)
    return max(vals) if vals else None


def on_mains(sysfs="/sys"):
    return any(read_text(f"{p}/type") == "Mains" and read_text(f"{p}/online") == "1"
               for p in glob.glob(f"{sysfs}/class/power_supply/*"))


def parse_window(spec, now):
    a, b = spec.split("-")
    day = now.astimezone(TZ).date()
    mk = lambda hm: dt.datetime.combine(day, dt.time(*map(int, hm.split(":"))), TZ)
    return mk(a), mk(b)


def kmsg_trouble(line, any_gpu_line=True):
    if KMSG_SKIP.search(line):
        return False
    if any_gpu_line and KMSG_GPU.search(line):
        return True
    if KMSG_GPU.search(line) and re.search(rf"\b{PROBLEM}\b", line, re.I):
        return True
    return bool(KMSG_DRM.search(line) or KMSG_DCP.search(line) or KMSG_SPLAT.search(line))


def redact(line, n=200):
    return HEX.sub("0x…", line)[:n]


def kernel_gpu_lines(since_epoch, any_gpu_line=True):
    """Kernel lines since the time that look like GPU/DRM trouble, redacted. None if the log is unreadable."""
    try:
        r = subprocess.run(["journalctl", "-k", "--since", f"@{int(since_epoch)}", "-o", "cat", "--no-pager", "-q"],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return [redact(ln) for ln in r.stdout.splitlines() if kmsg_trouble(ln, any_gpu_line)]


def lock_held_elsewhere(path):
    """Non-invasive check for --dry-run: is any flock on this file listed in /proc/locks?"""
    try:
        ino = os.stat(path).st_ino
    except OSError:
        return False
    for ln in (read_text("/proc/locks") or "").splitlines():
        f = ln.split()
        if "FLOCK" in f and any(x.count(":") == 2 and x.rsplit(":", 1)[1] == str(ino) for x in f):
            return True
    return False


class Guard:
    def __init__(self, args, sysfs="/sys"):
        self.args = args
        self.sysfs = sysfs
        self.t_start = time.time()
        self.deadline = self.t_start + args.budget
        self.lock_fd = None
        self.kmsg = []
        self.max_die = None
        self.samples = 0
        self.last_temp = 0.0
        self.last_k = 0.0
        self.log = {"window": args.window, "lock": args.lock, "budget_s": args.budget}

    def preflight(self, dry=False):
        now = dt.datetime.now(TZ)
        start, end = parse_window(self.args.window, now)
        self.log["now"] = now.isoformat(timespec="seconds")
        in_window = start <= now < end
        self.log["in_window"] = in_window
        self.deadline = min(end.timestamp(), time.time() + self.args.budget)
        problems = []
        if not in_window:
            problems.append(f"outside the authorised window {self.args.window} America/New_York (now {now:%H:%M})")
        elif end.timestamp() - time.time() < 90:
            problems.append("less than 90 s of the window left")
        mains = on_mains(self.sysfs)
        self.log["mains_online"] = mains
        if not mains:
            problems.append("not on mains power")
        die = soc_die_c(self.sysfs)
        self.log["soc_die_c_start"] = die
        self.log["all_sensors_max_c_start"] = all_temps_max_c(self.sysfs)
        if die is None:
            problems.append("SoC die temperature not readable")
        elif die >= 60:
            problems.append(f"SoC die {die:.1f} C: not a cold start (needs < 60 C)")
        recent = kernel_gpu_lines(time.time() - 900, any_gpu_line=False)
        self.log["kernel_log_readable"] = recent is not None
        if recent is None:
            problems.append("kernel log not readable, GPU messages cannot be watched")
        elif recent:
            self.log["kernel_gpu_lines_before"] = recent[:5]
            problems.append(f"GPU/DRM kernel trouble in the last 15 minutes: {recent[0]}")
        if not shutil.which("bwrap"):
            problems.append("bwrap missing")
        if not os.access(self.args.chromium, os.X_OK):
            problems.append(f"{self.args.chromium} missing")
        if dry:
            held = lock_held_elsewhere(self.args.lock)
            self.log["lock_held_elsewhere"] = held
            if held:
                problems.append(f"lock {self.args.lock} is held by another job")
        elif not self.take_lock():
            problems.append(f"lock {self.args.lock} is held by another job")
        self.log["lock_taken"] = self.lock_fd is not None
        self.log["refused"] = problems
        return problems

    def take_lock(self):
        try:
            fd = os.open(self.args.lock, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        except OSError:
            return False
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self.lock_fd = fd
        return True

    def tick(self):
        """Called several times a second while a browser runs; raises Abort."""
        now = time.time()
        if now > self.deadline:
            raise Abort("time budget or window exhausted")
        if now - self.last_temp >= 1:
            self.last_temp = now
            die = soc_die_c(self.sysfs)
            self.samples += 1
            if die is not None:
                self.max_die = die if self.max_die is None else max(self.max_die, die)
                if die > 70:
                    raise Abort(f"SoC die {die:.1f} C > 70 C")
        if now - self.last_k >= 2:
            self.last_k = now
            lines = kernel_gpu_lines(self.t_start - 1)
            if lines is None:
                raise Abort("kernel log became unreadable")
            if lines:
                self.kmsg = lines
                raise Abort(f"kernel GPU/DRM message: {lines[0]}")

    def finish(self):
        self.log["soc_die_c_max"] = self.max_die
        self.log["soc_die_c_end"] = soc_die_c(self.sysfs)
        self.log["all_sensors_max_c_end"] = all_temps_max_c(self.sysfs)
        self.log["temperature_samples"] = self.samples
        self.log["kernel_gpu_lines"] = self.kmsg[:20]
        self.log["duration_s"] = round(time.time() - self.t_start, 1)
        if self.lock_fd is not None:
            fcntl.flock(self.lock_fd, fcntl.LOCK_UN)
            os.close(self.lock_fd)
            self.lock_fd = None
        return self.log


# ---------------- sandbox, browser and DevTools pipe ----------------

def render_nodes():
    return sorted(glob.glob("/dev/dri/renderD*"))


def bwrap_cmd(mode, chromium, fake_machine_id, dri=None, extra_ro=(), compositor="pixman", refresh=60):
    m = MODES[mode]
    cmd = ["bwrap", "--unshare-user", "--unshare-pid", "--unshare-net", "--unshare-ipc", "--unshare-uts",
           "--unshare-cgroup-try", "--hostname", "webapps-lab", "--die-with-parent", "--new-session",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/bin", "/bin",
           "--symlink", "usr/bin", "/sbin", "--ro-bind", "/etc", "/etc",
           "--ro-bind", str(fake_machine_id), "/etc/machine-id",
           "--dev", "/dev", "--tmpfs", "/dev/shm", "--proc", "/proc", "--ro-bind", "/sys", "/sys",
           "--tmpfs", "/run", "--tmpfs", "/tmp", "--tmpfs", "/var",
           "--ro-bind-try", "/var/cache/fontconfig", "/var/cache/fontconfig",
           "--tmpfs", "/home", "--tmpfs", "/root", "--tmpfs", "/mnt", "--tmpfs", "/srv", "--tmpfs", "/opt",
           "--ro-bind", str(ROOT / "pages"), str(ROOT / "pages"),
           "--ro-bind", str(ROOT / "fixtures"), str(ROOT / "fixtures")]
    for p in extra_ro:
        cmd += ["--ro-bind", str(p), str(p)]
    cmd += ["--dir", "/tmp/home", "--dir", "/tmp/home/.config", "--dir", "/tmp/home/.cache"]
    if m["gpu"]:
        for node in (render_nodes() if dri is None else dri):
            cmd += ["--dev-bind", node, node]
    cmd += ["--chdir", "/tmp/home", "--clearenv",
            "--setenv", "PATH", "/usr/bin", "--setenv", "LANG", "C.UTF-8", "--setenv", "HOME", "/tmp/home",
            "--setenv", "XDG_CONFIG_HOME", "/tmp/home/.config", "--setenv", "XDG_CACHE_HOME", "/tmp/home/.cache",
            "--setenv", "XDG_RUNTIME_DIR", "/tmp/home", "--setenv", "TMPDIR", "/tmp"]
    for k, v in m.get("env", {}).items():
        cmd += ["--setenv", k, v]
    flags = COMMON
    if m.get("surface"):
        if chromium != "/usr/bin/chromium":
            raise ValueError("private compositor expects the packaged browser")
        cmd += ["--setenv", "EYE_COMPOSITOR", compositor, "--setenv", "EYE_REFRESH", str(refresh),
                "--ro-bind", str(ROOT.parent/"desktop/lab/deps"), "/fixture/deps",
                "--ro-bind", str(HERE/"surface_guest.py"), "/fixture/surface_guest.py",
                "/usr/bin/python3", "-IBu", "/fixture/surface_guest.py", m["surface"]]
        flags = [f for f in COMMON if f != "--headless"]
    cmd += [chromium] + flags + m["flags"] + ["about:blank"]
    return cmd


def check_flags(flags):
    bad = [f for f in flags if DENY.match(f)]
    if bad:
        raise SystemExit(f"refusing unsafe flags: {bad}")


SPAWN = 'a=$1 b=$2; shift 2; exec "$@" 3<&"$a" 4>&"$b" {a}<&- {b}>&-'


def spawn_with_pipe(cmd, log_path):
    """Start cmd with fd 3 = our commands, fd 4 = its replies (Chromium's --remote-debugging-pipe)."""
    to_r, to_w = os.pipe()
    from_r, from_w = os.pipe()
    hi = [fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 10) for fd in (to_r, from_w)]
    os.close(to_r)
    os.close(from_w)
    with open(log_path, "wb") as logf:
        proc = subprocess.Popen(["/usr/bin/bash", "-c", SPAWN, "bash", str(hi[0]), str(hi[1])] + cmd,
                                pass_fds=tuple(hi), stdin=subprocess.DEVNULL, stdout=logf, stderr=subprocess.STDOUT,
                                start_new_session=True)
    for fd in hi:
        os.close(fd)
    return proc, to_w, from_r


class BrowserGone(Exception):
    pass


class CDP:
    def __init__(self, wfd, rfd, tick):
        self.w, self.r, self.tick = wfd, rfd, tick
        self.buf = b""
        self.next_id = 0
        self.events = 0

    def call(self, method, params=None, session=None, timeout=15):
        self.next_id += 1
        mid = self.next_id
        msg = {"id": mid, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        data = json.dumps(msg).encode() + b"\0"
        try:
            while data:
                data = data[os.write(self.w, data):]
        except BrokenPipeError as e:
            raise BrowserGone(f"browser gone before {method}") from e
        deadline = time.monotonic() + timeout
        while True:
            while b"\0" in self.buf:
                raw, self.buf = self.buf.split(b"\0", 1)
                m = json.loads(raw)
                if m.get("id") == mid:
                    if "error" in m:
                        raise RuntimeError(f"{method}: {m['error'].get('message')}")
                    return m.get("result", {})
                self.events += 1
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"{method} timed out")
            ready, _, _ = select.select([self.r], [], [], min(0.25, left))
            self.tick()
            if ready:
                chunk = os.read(self.r, 1 << 20)
                if not chunk:
                    raise BrowserGone(f"browser closed the pipe during {method}")
                self.buf += chunk


class LogWatch:
    """Reads the browser's stderr file incrementally; keeps at most 4 MB in memory."""

    def __init__(self, path):
        self.path, self.pos, self.text = path, 0, ""

    def poll(self):
        try:
            with open(self.path, "rb") as f:
                f.seek(self.pos)
                new = f.read(1 << 22)
        except OSError:
            return
        self.pos += len(new)
        self.text = (self.text + new.decode("utf-8", "replace"))[-(1 << 22):]


def gpu_process_verdict(text):
    """'crash' (abort), 'init_fallback' (a result) or 'ok', and the line that decided it.
    A signal death is always a crash; any other unexpected exit is a fallback only when it is the
    dead-on-arrival exit or the GPU process said its initialisation failed."""
    init = GPU_INIT_FAIL.search(text)
    doa = None
    for m in GPU_EXIT.finditer(text):
        raw = int(m.group(1))
        if raw < 256:
            return "crash", m.group(0)
        if raw == DEAD_ON_ARRIVAL_RAW:
            doa = doa or m
        elif not init:
            return "crash", m.group(0)
    m = GPU_FATAL.search(text)
    if m and not (init or doa):
        return "crash", m.group(0)
    if init or doa:
        return "init_fallback", (init or doa).group(0)
    return "ok", ""


def sandbox_status(text):
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    st = {}
    for k in SANDBOX_KEYS:
        for i, ln in enumerate(lines):
            if ln == k or ln.startswith(k + "\t") or ln.startswith(k + " "):
                rest = ln[len(k):].strip() or (lines[i + 1] if i + 1 < len(lines) else "")
                st[k] = rest[:60]
                break
    st["adequate"] = "You are adequately sandboxed" in text
    return st


def gpu_page_sections(text):
    """Problems Detected, Video Acceleration Information and Log Messages from chrome://gpu, capped and redacted."""
    heads = ("Graphics Feature Status", "Problems Detected", "ANGLE Features", "DAWN Info", "Version Information",
             "Driver Information", "Compositor Information", "GpuMemoryBuffers Status", "Display(s) Information",
             "Video Acceleration Information", "Vulkan Information", "Device Performance Information", "Log Messages",
             "Workarounds", "Driver Bug Workarounds", "Content Rendering Policy")
    out, cur = {}, None
    for ln in (x.strip() for x in text.splitlines()):
        if not ln:
            continue
        if ln in heads:
            cur = ln if ln in ("Problems Detected", "Log Messages", "Video Acceleration Information") else None
            if cur and cur not in out:
                out[cur] = []
            continue
        if cur and len(out[cur]) < 30:
            out[cur].append(redact(ln, 240))
    return out


def page_result(cdp, sess, name, mode, timeout, tick):
    page = "video" if name == "video-events" else name
    url = (ROOT / "pages" / f"{page}.html").as_uri() + f"?mode={mode}"
    if page != name:
        url += "&events=1"
    nav = cdp.call("Page.navigate", {"url": url}, sess)
    if nav.get("errorText"):
        return {"page": name, "error": nav["errorText"], "checks": [], "passed": 0, "failed": 1}
    limit = time.monotonic() + timeout
    while time.monotonic() < limit:
        v = cdp.call("Runtime.evaluate", {"expression": "window.__result ? JSON.stringify(window.__result) : ''",
                                          "returnByValue": True}, sess)
        s = (v.get("result") or {}).get("value")
        if s:
            result = json.loads(s)
            # Navigation commits asynchronously. Never attribute the previous
            # page's pixels to the next case.
            if (result.get("schema") == "webapps-page/1" and result.get("page") == page
                    and result.get("mode") == mode):
                if name == "video-events" and any(d.get("pixels_read") or
                        d.get("read_error") != "timing control, no readback"
                        for d in result["metrics"].values()):
                    time.sleep(.05)
                    tick()
                    continue
                return result
        time.sleep(0.2)
        tick()
    return {"page": name, "timeout": True, "checks": [], "passed": 0, "failed": 1}


def eval_text(cdp, sess, url, expect, tries=25, expr=SHADOW_TEXT_JS):
    cdp.call("Page.navigate", {"url": url}, sess)
    text = ""
    for _ in range(tries):
        time.sleep(0.2)
        text = (cdp.call("Runtime.evaluate", {"expression": expr, "returnByValue": True}, sess).get("result") or {}).get("value") or ""
        if expect in text:
            break
    return text


def system_info(cdp):
    gpu = cdp.call("SystemInfo.getInfo", timeout=20).get("gpu", {})
    aux = gpu.get("auxAttributes", {})
    return {"feature_status": {k: v for k, v in gpu.get("featureStatus", {}).items() if k in FEATURE_KEYS},
            "devices": [{k: d.get(k) for k in ("vendorString", "deviceString", "driverVendor", "driverVersion")}
                        for d in gpu.get("devices", [])],
            "aux": {k: aux.get(k) for k in ("glRenderer", "glVersion", "glVendor", "glImplementationParts", "displayType",
                                            "skiaBackendType", "passthroughCmdDecoder", "sandboxed", "inProcessGpu") if k in aux},
            "driver_bug_workarounds": len(gpu.get("driverBugWorkarounds", [])),
            "video_decoding": sorted({d.get("profile", "") for d in gpu.get("videoDecoding", [])}),
            "video_encoding": sorted({d.get("profile", "") for d in gpu.get("videoEncoding", [])})}


def run_mode(mode, pages, chromium, guard, out, fake_mid, dri=None, extra_ro=None, spawn=spawn_with_pipe,
             compositor="pixman", refresh=60):
    """Run every page in one fresh browser. Never raises for browser trouble: see res['errors'] and res['aborted']."""
    flags = MODES[mode]["flags"]
    check_flags(COMMON + flags)
    log_path = out / f"{mode}.chromium.raw.log"
    cmd = bwrap_cmd(mode, chromium, fake_mid, dri, EXTRA_RO if extra_ro is None else extra_ro, compositor, refresh)
    res = {"mode": mode, "why": MODES[mode]["why"], "flags": flags, "env": MODES[mode].get("env", {}), "pages": {},
           "errors": [], "aborted": None}
    t0 = time.time()
    proc, w, r = spawn(cmd, log_path)
    watch = LogWatch(log_path)
    closing = [False]

    def tick():
        watch.poll()
        guard.tick()
        if not closing[0]:
            verdict, line = gpu_process_verdict(watch.text)
            if verdict == "crash":
                raise Abort(f"Chromium GPU process crash in mode {mode}: {line}")

    cdp = CDP(w, r, tick)
    graceful, grace = False, 0.01
    try:
        v = cdp.call("Browser.getVersion", timeout=30)
        res["browser"] = {k: v.get(k) for k in ("product", "revision", "jsVersion")}
        targets = cdp.call("Target.getTargets")["targetInfos"]
        page = next(t for t in targets if t["type"] == "page")
        sess = cdp.call("Target.attachToTarget", {"targetId": page["targetId"], "flatten": True})["sessionId"]
        for name in pages:
            b = time.time()
            res["pages"][name] = page_result(cdp, sess, name, mode, PAGE_TIMEOUT.get(name, PAGE_TIMEOUT_DEFAULT), tick)
            res["pages"][name]["wall_s"] = round(time.time() - b, 1)
        for key, fn in (("sandbox", lambda: sandbox_status(eval_text(cdp, sess, "chrome://sandbox", "sandboxed",
                                                                      expr="document.body ? document.body.innerText : ''"))),
                        ("gpu_page", lambda: gpu_page_sections(eval_text(cdp, sess, "chrome://gpu", "Problems Detected"))),
                        ("gpu", lambda: system_info(cdp))):
            try:
                res[key] = fn()
            except (TimeoutError, RuntimeError, ValueError) as e:
                res["errors"].append(f"{key}: {type(e).__name__}: {e}"[:300])
        closing[0] = True
        try:
            cdp.call("Browser.close", timeout=10)
        except (BrowserGone, TimeoutError, RuntimeError):
            pass
        graceful = True
    except Abort as e:
        res["aborted"] = str(e)
    except (BrowserGone, TimeoutError, RuntimeError, StopIteration, KeyError, ValueError) as e:
        res["errors"].append(f"{type(e).__name__}: {e}"[:300])
        grace = 3
    finally:
        try:
            proc.wait(timeout=10 if graceful else grace)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=10)
        for fd in (w, r):
            try:
                os.close(fd)
            except OSError:
                pass
        res["exit_code"] = proc.returncode
        res["wall_s"] = round(time.time() - t0, 1)
        watch.poll()
        verdict, line = gpu_process_verdict(watch.text)
        res["gpu_process"] = {"verdict": verdict, "line": redact(line, 160)}
        if MODES[mode].get("surface"):
            res["compositor"] = compositor
            res["refresh"] = refresh
            match = re.search(rf"^EYE-SURFACE (xdg_shell|xwayland) 1280x800@{refresh}$",watch.text,re.M)
            res["surface"] = match.group(1) if match else None
            if not match:
                res["errors"].append("Unverified presentation route")
        kept = [redact(ln, 240) for ln in watch.text.splitlines() if BROWSER_KEEP.search(ln)][:300]
        (out / f"{mode}.chromium.log").write_text("\n".join(kept) + ("\n" if kept else ""))
        log_path.unlink(missing_ok=True)
    return res


# ---------------- evaluation ----------------

def page_status(p):
    if p is None:
        return "not run"
    if p.get("timeout"):
        return "timeout"
    if p.get("error"):
        return "error"
    if p.get("failed"):
        return "fail"
    if not p.get("passed"):
        return "unavailable"
    return "pass"


def classify(r):
    fs = (r.get("gpu") or {}).get("feature_status", {})
    w = r["pages"].get("webgl2") or {}
    ren = w.get("renderer") or {}
    webgl = "unavailable" if not ren else ("software" if ren.get("software") else "hardware")
    g = r["pages"].get("webgpu") or {}
    ad = g.get("adapter")
    webgpu = "unavailable" if not ad else ("software" if ad.get("software") else "hardware")
    v = (r["pages"].get("video") or {}).get("available", {})
    power = {c: ((v.get(c) or {}).get("media-source") or {}).get("powerEfficient") for c in ("vp9", "av1", "h264")}
    comp = fs.get("gpu_compositing", "?")
    return {"webgl2": webgl, "webgl_renderer": (ren.get("renderer") or "")[:120], "webgpu": webgpu,
            "webgpu_adapter": " ".join(x for x in ((ad or {}).get("vendor"), (ad or {}).get("architecture")) if x),
            "gpu_compositing": comp, "canvas2d": fs.get("2d_canvas", "?"), "rasterization": fs.get("rasterization", "?"),
            "video_decode": fs.get("video_decode", "?"), "power_efficient_decode": power,
            "gpu_process": (r.get("gpu_process") or {}).get("verdict"),
            "accelerated": webgl == "hardware" and str(comp).startswith("enabled")}


def page_extra(name, m):
    pace = m.get("raf_interval_ms") or {}
    if pace.get("n"):
        return f"  rAF median {pace.get('median')} ms p95 {pace.get('p95')} jank {pace.get('jank_pct')}%"
    if name == "video":
        return "  " + " ".join(f"{k} {(v.get('presentation_interval_ms') or {}).get('median')} ms drop {v.get('dropped')}"
                               for k, v in m.items() if isinstance(v, dict))
    if name == "webcodecs":
        return "  " + " ".join(f"{k} {v.get('fps')} fps" for k, v in m.items() if isinstance(v, dict))
    return ""


def summarize(results, glog):
    lines = [f"webapps trial {glog.get('now')}  window {glog.get('window')}  mains {glog.get('mains_online')}  "
             f"SoC die {glog.get('soc_die_c_start')} -> max {glog.get('soc_die_c_max')} -> end {glog.get('soc_die_c_end')} C  "
             f"aborted: {glog.get('aborted') or 'no'}"]
    for r in results:
        c = r.get("class", {})
        lines.append(f"== {r['mode']} ({' '.join(r['flags']) or 'no flags'}): {r['why']}")
        lines.append(f"   {r.get('browser', {}).get('product', '?')}  exit {r.get('exit_code')}  "
                     f"sandbox adequate: {r.get('sandbox', {}).get('adequate')} "
                     f"({r.get('sandbox', {}).get('Layer 1 Sandbox', '?')})  gpu process: {c.get('gpu_process')}  "
                     f"errors: {'; '.join(r['errors']) or 'none'}" + (f"  ABORTED: {r['aborted']}" if r.get("aborted") else ""))
        lines.append(f"   ACCELERATED: {'yes' if c.get('accelerated') else 'no'}  webgl2 {c.get('webgl2')} [{c.get('webgl_renderer')}]  "
                     f"webgpu {c.get('webgpu')} [{c.get('webgpu_adapter')}]")
        lines.append(f"   compositing {c.get('gpu_compositing')}  canvas {c.get('canvas2d')}  raster {c.get('rasterization')}  "
                     f"video_decode {c.get('video_decode')}  powerEfficient {c.get('power_efficient_decode')}")
        for name, p in r["pages"].items():
            fails = [ch["name"] for ch in p.get("checks", []) if not ch["pass"]]
            extra = page_extra(name, p.get("metrics") or {})
            lines.append(f"   {name:9} {page_status(p):11} {p.get('passed', 0)} pass {p.get('failed', 0)} fail  "
                         f"{p.get('wall_s', '?')} s{extra}" + (f"  failed: {'; '.join(fails)[:240]}" if fails else ""))
    return "\n".join(lines) + "\n"


def input_hashes():
    import hashlib
    files = sorted(ROOT.glob("pages/*")) + [ROOT / "fixtures/SHA256SUMS", HERE / "trial.py", HERE/"surface_guest.py"]
    return {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()[:16] for f in files if f.is_file()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--modes", default="software,default,angle-gl,angle-vulkan")
    ap.add_argument("--pages", default=",".join(PAGES))
    ap.add_argument("--compositor", choices=("pixman","gles2"), default="pixman")
    ap.add_argument("--refresh", type=int, choices=(60,120), default=60)
    ap.add_argument("--window", default="06:47-07:03")
    ap.add_argument("--budget", type=int, default=420, help="seconds, hard cap for the whole job (max 600)")
    ap.add_argument("--lock", default=f"/run/user/{os.getuid()}/eyelinux-v10.lock")
    ap.add_argument("--chromium", default="/usr/bin/chromium")
    ap.add_argument("--out", default=None)
    ap.add_argument("--dry-run", action="store_true", help="check the guards and print the commands; start nothing")
    args = ap.parse_args(argv)
    modes = [m for m in args.modes.split(",") if m]
    pages = [p for p in args.pages.split(",") if p]
    if not modes or any(m not in MODES for m in modes) or any(p not in PAGES + OPTIONAL for p in pages) or not 60 <= args.budget <= 600:
        print(f"modes: {', '.join(MODES)}; pages: {', '.join(PAGES + OPTIONAL)}; budget 60-600 s", file=sys.stderr)
        return 2
    for m in modes:
        check_flags(COMMON + MODES[m]["flags"])
    if os.geteuid() == 0:
        print("run as the desktop user, not root", file=sys.stderr)
        return 2
    guard = Guard(args)
    problems = guard.preflight(dry=args.dry_run)
    if args.dry_run:
        print(json.dumps(guard.log, indent=1))
        for m in modes:
            print(f"\n# {m}: {MODES[m]['why']}\n" + " ".join(bwrap_cmd(m, args.chromium, "/tmp/FAKE-machine-id",
                                                                       compositor=args.compositor,refresh=args.refresh)))
        print("\nwould refuse: " + ("; ".join(problems) if problems else "nothing, all guards pass now"))
        return 0
    if problems:
        guard.finish()
        print("refused: " + "; ".join(problems), file=sys.stderr)
        return 3
    out = Path(args.out) if args.out else ROOT / "evidence" / ("trial-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    out.mkdir(parents=True, exist_ok=False)
    guard.log["inputs_sha256"] = input_hashes()
    results, aborted = [], None

    def on_term(signum, frame):
        raise Abort(f"signal {signum}")

    old_handlers = {s: signal.signal(s, on_term) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        with tempfile.TemporaryDirectory(prefix="webapps-trial-") as tmp:
            mid = Path(tmp) / "machine-id"
            mid.write_text("0eb0a99500000000000000000000beef\n")
            for m in modes:
                if guard.deadline - time.time() < MODE_MIN_S:
                    aborted = f"not enough time left for mode {m}"
                    break
                guard.tick()
                r = run_mode(m, pages, args.chromium, guard, out, mid, compositor=args.compositor,refresh=args.refresh)
                r["class"] = classify(r)
                results.append(r)
                if r.get("aborted"):
                    aborted = r["aborted"]
                    break
    except Abort as e:
        aborted = str(e)
    except KeyboardInterrupt:
        aborted = "interrupted"
    finally:
        for sig, h in old_handlers.items():
            signal.signal(sig, h)
    glog = guard.finish()
    glog["aborted"] = aborted
    glog["modes_run"] = [r["mode"] for r in results]
    glog["modes_not_run"] = [m for m in modes if m not in glog["modes_run"]]
    text = summarize(results, glog)
    (out / "results.json").write_text(json.dumps({"schema": "webapps-trial/1", "modes": results}, indent=1) + "\n")
    (out / "guard.json").write_text(json.dumps(glog, indent=1) + "\n")
    (out / "summary.txt").write_text(text)
    print(text + f"evidence: {out}")
    if aborted:
        return 4
    return 0 if any(r.get("browser") for r in results) else 2


if __name__ == "__main__":
    sys.exit(main())
