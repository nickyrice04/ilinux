#!/usr/bin/env python3
"""QEMU bench for the summit/sleep suspend diagnostics.

Boots the build-58-source test kernel (build/kvirt) on QEMU's arm64 "virt"
machine under TCG, with bench/init.c as a console command server, and runs
scenarios that make a device PM callback hang, oops or spin during the same
s2idle + pm_test=devices sequence that hung on the J716c. A guest reboot or a
monitor system_reset keeps guest RAM (a warm reset); restarting QEMU loses it
(a cold reset). Each scenario checks what survives: the eyepmwd flight
recorder, ramoops/pstore and the upstream persistent trace instance.

Everything runs inside QEMU at nice 19; nothing touches the host's power
state. Results go to results/qemu/<run>/.
"""
import argparse
import base64
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

S = Path(__file__).resolve().parent.parent
QEMU = S / "build/qemu-src/build/qemu-system-aarch64"
IMAGE = S / "build/kvirt/arch/arm64/boot/Image"
INITRD = S / "build/bench/initramfs.cpio.gz"
sys.path.insert(0, str(S / "tools"))
import pmrec  # noqa: E402

# reserve_mem regions: eyepmwd recorder, ramoops, persistent trace buffer.
# The trace instance is created without events so a reboot does not clear
# the previous boot's data; eyeprev is a read-only copy made at boot.
CMDLINE = ("console=ttyAMA0 rdinit=/init loglevel=8 panic={panic} "
           "reserve_mem=2M:16K:eyepmwd reserve_mem=1M:16K:eyeoops "
           "reserve_mem=4M:16K:eyetrace "
           "trace_instance=eyepm^traceoff@eyetrace trace_instance=eyeprev=eyepm "
           "{extra}")

RAMOOPS = ("mem_name=eyeoops record_size=0x40000 console_size=0x40000 "
           "pmsg_size=0x10000 max_reason=2 ecc=16")

TRACE_EVENTS = ["power/suspend_resume", "power/device_pm_callback_start",
                "power/device_pm_callback_end", "printk/console"]


class Timeout(Exception):
    pass


class VM:
    def __init__(self, workdir, name, smp=2, mem=1024, panic=3, extra=""):
        self.workdir = Path(workdir)
        self.name = name
        self.sock = self.workdir / f"{name}.mon"
        self.log = open(self.workdir / f"{name}.console.log", "a", buffering=1)
        self.lines = []
        self.cond = threading.Condition()
        self.cmdline = CMDLINE.format(panic=panic, extra=extra).strip()
        self.args = ["nice", "-n", "19", str(QEMU), "-M", "virt", "-cpu", "max,pauth-impdef=on",
                     "-accel", "tcg", "-smp", str(smp), "-m", str(mem),
                     "-display", "none", "-serial", "stdio",
                     "-qmp", f"unix:{self.sock},server=on,wait=off",
                     "-kernel", str(IMAGE), "-initrd", str(INITRD),
                     "-append", self.cmdline]
        self.proc = None
        self.seq = 0
        self.boots = 0

    # -- process and console
    def start(self):
        if self.sock.exists():
            self.sock.unlink()
        self.log.write(f"### start {time.strftime('%H:%M:%S')} {' '.join(self.args)}\n")
        self.proc = subprocess.Popen(self.args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, bufsize=0)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        return self

    def _read(self):
        buf = b""
        while True:
            chunk = self.proc.stdout.read1(65536) if hasattr(self.proc.stdout, "read1") \
                else os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", "replace").rstrip("\r")
                self.log.write(line + "\n")
                with self.cond:
                    if line.startswith("@@ READY"):
                        self.boots += 1
                    self.lines.append(line)
                    self.cond.notify_all()
        with self.cond:
            self.lines.append("### qemu exited")
            self.cond.notify_all()

    def mark(self):
        with self.cond:
            return len(self.lines)

    def wait(self, pattern, timeout, start=0):
        """Wait for a console line matching pattern after index start."""
        rx = re.compile(pattern)
        end = time.monotonic() + timeout
        with self.cond:
            i = start
            while True:
                while i < len(self.lines):
                    m = rx.search(self.lines[i])
                    if m:
                        return i, m
                    if self.lines[i] == "### qemu exited":
                        raise Timeout(f"{pattern}: qemu exited")
                    i += 1
                left = end - time.monotonic()
                if left <= 0:
                    raise Timeout(pattern)
                self.cond.wait(left)

    def since(self, start):
        with self.cond:
            return list(self.lines[start:])

    def ready(self, timeout=180, start=None):
        return self.wait(r"^@@ READY", timeout, self.mark() if start is None else start)

    def cmd(self, text, timeout=60, check=True):
        self.seq += 1
        cid = f"c{self.seq}"
        start = self.mark()
        self.proc.stdin.write(f"{cid} {text}\n".encode())
        self.proc.stdin.flush()
        i, m = self.wait(rf"^@@ (OK|ERR) {cid}\b(.*)", timeout, start)
        out = self.since(start)[: i - start]
        body = []
        inside = False
        for line in out:
            if line == f"@@ BEGIN {cid}":
                inside = True
            elif line == f"@@ END {cid}":
                inside = False
            elif inside:
                body.append(line)
        if check and m.group(1) != "OK":
            raise RuntimeError(f"{text}: {m.group(2).strip()}")
        return m.group(1) == "OK", body

    def send(self, text):
        """Fire a command without waiting (it may never return)."""
        self.seq += 1
        self.proc.stdin.write(f"c{self.seq} {text}\n".encode())
        self.proc.stdin.flush()

    def read_text(self, path, check=True):
        ok, body = self.cmd(f"r {path}", check=check)
        return "\n".join(body) if ok else None

    def read_bin(self, path):
        _, body = self.cmd(f"b64 {path}", timeout=120)
        return base64.b64decode("".join(body))

    def monitor(self, command):
        """Run a QMP command (system_reset, quit, ...)."""
        s = socket.socket(socket.AF_UNIX)
        s.connect(str(self.sock))
        s.settimeout(5)
        f = s.makefile("rwb", buffering=0)
        f.readline()                                    # greeting
        for cmd in ("qmp_capabilities", command):
            f.write(json.dumps({"execute": cmd}).encode() + b"\n")
            while True:
                try:
                    reply = json.loads(f.readline() or b"{}")
                except (socket.timeout, ValueError):
                    reply = {}
                if "event" not in reply:
                    break
        s.close()
        self.log.write(f"### qmp {command}: {reply}\n")
        return reply

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.monitor("quit")
            except OSError:
                pass
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.log.write(f"### stop {time.strftime('%H:%M:%S')}\n")


# ---------------------------------------------------------------- helpers

def load_diag(vm, eyepm="warn_ms=2000 stall_ms=8000", ramoops=True):
    if ramoops:
        vm.cmd("insmod /lib/modules/reed_solomon.ko")
        vm.cmd(f"insmod /lib/modules/ramoops.ko {RAMOOPS}")
    vm.cmd(f"insmod /lib/modules/eyepmwd.ko region=eyepmwd {eyepm}")


def arm_trace(vm):
    base = "/sys/kernel/tracing/instances/eyepm"
    for ev in TRACE_EVENTS:
        vm.cmd(f"w {base}/events/{ev}/enable 1")
    vm.cmd(f"w {base}/tracing_on 1")


def collect(vm, outdir, tag):
    """Everything a post-reset boot can recover."""
    out = {}
    blob = vm.read_bin("/sys/kernel/debug/eyepmwd/previous")
    (outdir / f"{tag}.recorder.bin").write_bytes(blob)
    out["recorder"] = pmrec.summarize(pmrec.parse(blob))
    _, files = vm.cmd("ls /sys/fs/pstore")
    out["pstore"] = {}
    for f in files:
        text = vm.read_text(f"/sys/fs/pstore/{f}", check=False) or ""
        (outdir / f"{tag}.pstore.{f}").write_text(text)
        out["pstore"][f] = len(text)
    prev = vm.read_text("/sys/kernel/tracing/instances/eyeprev/trace", check=False) or ""
    (outdir / f"{tag}.trace.txt").write_text(prev)
    out["trace_lines"] = sum(1 for line in prev.splitlines() if not line.startswith("#"))
    out["last_boot_info"] = (vm.read_text(
        "/sys/kernel/tracing/instances/eyeprev/last_boot_info", check=False) or "").strip()
    return out


def pstore_text(res, outdir, tag, kind):
    for name in res["pstore"]:
        if name.startswith(kind):
            return (outdir / f"{tag}.pstore.{name}").read_text()
    return ""


def suspend_devices(vm, delay=None):
    vm.cmd("w /sys/power/pm_print_times 1")
    vm.cmd("w /sys/power/pm_test devices")
    if delay is not None:
        vm.cmd(f"w /sys/module/suspend/parameters/pm_test_delay {delay}", check=False)


# ---------------------------------------------------------------- scenarios
# Each returns (passed, details). They assert on what the next boot can read.

def sc_baseline(vm, outdir):
    """No fault: the test completes, the recorder of the next boot is valid
    and contains no open callback."""
    vm.start().ready()
    load_diag(vm)
    arm_trace(vm)
    vm.cmd("insmod /lib/modules/pmhang.ko devices=3")
    suspend_devices(vm)
    t0 = time.monotonic()
    vm.cmd("w /sys/power/state freeze", timeout=120)
    took = time.monotonic() - t0
    status = vm.read_text("/sys/kernel/debug/eyepmwd/status")
    mark = vm.mark()
    vm.send("reboot")
    vm.ready(start=mark)
    load_diag(vm)
    res = collect(vm, outdir, "boot2")
    rec = res["recorder"]
    ok = (rec["valid"] and not rec["open"] and rec["transitions"] == 1
          and rec["callbacks_done"] > 0 and res["trace_lines"] > 0)
    return ok, {"suspend_s": round(took, 1), "status": status, **res}


def _hang(vm, outdir, phase, mode, eyepm, reset, async_=False, extra_mod=""):
    vm.start().ready()
    load_diag(vm, eyepm)
    arm_trace(vm)
    vm.cmd(f"insmod /lib/modules/pmhang.ko devices=3 hang_dev=1 hang_phase={phase} "
           f"hang_mode={mode} async={int(async_)} {extra_mod}".strip())
    suspend_devices(vm)
    mark = vm.mark()
    vm.send("w /sys/power/state freeze")
    detail = {}
    if reset == "panic":
        # eyepmwd panics; panic=N reboots; RAM is kept (warm)
        i, _ = vm.wait(r"^@@ READY", 240, mark)
        detail["reboot_after_s"] = None
    else:
        try:
            vm.wait(r"^@@ READY", 25, mark)
            return False, {"error": "rebooted on its own"}
        except Timeout:
            pass
        if reset == "warm":
            vm.monitor("system_reset")
            vm.ready(start=mark)
        else:                      # cold: new QEMU process, RAM lost
            vm.stop()
            again = vm.mark()
            vm.start()
            vm.ready(start=again)
    first_boot = vm.since(mark)
    detail["first_boot_tail"] = [l for l in first_boot if "eyepmwd" in l][-12:]
    load_diag(vm, "warn_ms=2000")
    res = collect(vm, outdir, "boot2")
    return True, {**detail, **res}


def sc_hang_suspend_panic(vm, outdir):
    """D-state hang in .suspend; eyepmwd panics after 6 s; panic=3 reboots.
    Recorder, ramoops dmesg and the trace instance must all name pmhang.1."""
    _, d = _hang(vm, outdir, "suspend", "sleep",
                 "warn_ms=2000 fatal_ms=6000 panic_on_fatal=1", "panic")
    rec = d["recorder"]
    dmesg = pstore_text(d, outdir, "boot2", "dmesg")
    trace = (outdir / "boot2.trace.txt").read_text()
    ok = (any(o["dev"] == "pmhang.1" and o["phase"] == "dpm_suspend" for o in rec["open"])
          and "stuck in dpm_suspend" in dmesg and "pmhang.1" in trace)
    d["dmesg_has_fatal"] = "stuck in dpm_suspend" in dmesg
    return ok, d


def sc_hang_resume_warm(vm, outdir):
    """Hang in .resume, no panic; the harness resets the VM (forced restart
    that keeps RAM). The recorder must show the open resume callback."""
    _, d = _hang(vm, outdir, "resume", "sleep", "warn_ms=2000", "warm")
    rec = d["recorder"]
    ok = any(o["dev"] == "pmhang.1" and o["phase"] == "dpm_resume" for o in rec["open"])
    return ok, d


def sc_hang_cold(vm, outdir):
    """Same hang, then a cold restart (new QEMU, RAM lost): the next boot
    must report no previous record rather than stale or invented data."""
    _, d = _hang(vm, outdir, "suspend", "sleep", "warn_ms=2000", "cold")
    ok = not d["recorder"]["valid"] and d["trace_lines"] == 0
    return ok, d


def sc_spin_irqsoff_panic(vm, outdir):
    """A CPU spins with interrupts masked in .suspend: the watchdog thread on
    the other CPU must still report and panic."""
    _, d = _hang(vm, outdir, "suspend", "spin_irqsoff",
                 "warn_ms=2000 fatal_ms=6000 panic_on_fatal=1", "panic")
    dmesg = pstore_text(d, outdir, "boot2", "dmesg")
    ok = (any(o["dev"] == "pmhang.1" for o in d["recorder"]["open"])
          and "stuck in dpm_suspend" in dmesg)
    return ok, d


def sc_oops_async_panic(vm, outdir):
    """An async .suspend oopses (panic_on_oops=0 as on the J716c): the PM
    core waits forever for it; the watchdog reports the dead worker."""
    _, d = _hang(vm, outdir, "suspend", "oops",
                 "warn_ms=2000 fatal_ms=6000 panic_on_fatal=1", "panic", async_=True)
    dmesg = pstore_text(d, outdir, "boot2", "dmesg")
    ok = ("exited inside the callback" in dmesg or "Unable to handle" in dmesg) \
        and any(o["dev"] == "pmhang.1" for o in d["recorder"]["open"])
    return ok, d


def sc_stall_probe(vm, outdir):
    """An async probe that never ends blocks wait_for_device_probe() at the
    start of dpm_prepare: no callback is in flight, the stall check must fire."""
    _, d = _hang(vm, outdir, "suspend", "sleep",
                 "warn_ms=2000 stall_ms=7000 fatal_ms=10000 panic_on_fatal=1", "panic",
                 extra_mod="probe_hang=1 async_probe=1")
    dmesg = pstore_text(d, outdir, "boot2", "dmesg")
    ok = "no PM progress" in dmesg and "pmhang_probe_stuck" in dmesg
    return ok, d


def sc_retention_reboot(vm, outdir):
    """No PM at all: load, write a note, reboot; the record must survive.
    This is the Stage 0 test proposed for the J716c (no suspend involved)."""
    vm.start().ready()
    load_diag(vm, ramoops=False)
    vm.cmd("w /sys/kernel/debug/eyepmwd/note stage0-marker")
    mark = vm.mark()
    vm.send("reboot")
    vm.ready(start=mark)
    vm.cmd("insmod /lib/modules/eyepmwd.ko region=eyepmwd")
    blob = vm.read_bin("/sys/kernel/debug/eyepmwd/previous")
    (outdir / "boot2.recorder.bin").write_bytes(blob)
    rec = pmrec.summarize(pmrec.parse(blob))
    ok = rec["valid"] and any("stage0-marker" in n for n in rec["notes"])
    return ok, {"recorder": rec}


# ------------------------------------------------- opt-in s2idle WD2 net (patches/0001)
# kmod/wdnetsim runs the patch's own net code against an emulated WD2 and real PM
# transitions; pmhang injects the device-phase faults. The emulated WD2 resets the VM
# (PSCI SYSTEM_RESET, RAM kept) when a routed bark fires. Its count advances in 100 ms
# steps that are not aligned to the arming, so a bark comes within +-100 ms of the timeout.

def _wdnet_status(vm):
    text = vm.read_text("/sys/kernel/debug/wdnetsim/status")
    return {k: int(v, 0) for k, v in re.findall(r"(\w+) (0x[0-9a-f]+|\d+)", text)}, text


def _wdnet(vm, outdir, secs, hang=None, mode="sleep", delay_ms=0, quiet=25):
    vm.start().ready()
    load_diag(vm, "warn_ms=2000 stall_ms=60000")       # records, never panics
    arm_trace(vm)
    vm.cmd(f"insmod /lib/modules/wdnetsim.ko s2idle_wdt_secs={secs}")
    args = "devices=3"
    if hang:
        args += f" hang_dev=1 hang_phase={hang} hang_mode={mode}"
        if mode == "delay":
            args += f" delay_ms={delay_ms}"
    vm.cmd(f"insmod /lib/modules/pmhang.ko {args}")
    suspend_devices(vm)
    st0, _ = _wdnet_status(vm)
    d = {"secs": secs, "hang": hang, "mode": mode, "ready_at_load": st0.get("ready")}
    mark = vm.mark()
    t0 = time.monotonic()
    if not hang or mode == "delay":                       # comes back on its own
        vm.cmd("w /sys/power/state freeze", timeout=180)
        d["suspend_s"] = round(time.monotonic() - t0, 1)
        d["status"], d["status_text"] = _wdnet_status(vm)
        d["reset"] = False
        return d
    vm.send("w /sys/power/state freeze")
    try:
        vm.wait(r"^@@ READY", quiet if secs == 0 else secs + 120, mark)
        d["reset"] = True
        d["reset_after_s"] = round(time.monotonic() - t0, 1)
    except Timeout:
        d["reset"] = False                                # stuck: the operator's power button
        vm.monitor("system_reset")
        vm.ready(start=mark)
    load_diag(vm, "warn_ms=2000")
    res = collect(vm, outdir, "boot2")
    trace = (outdir / "boot2.trace.txt").read_text()
    m = re.search(r"wdnetsim: WD2 bark routed to a cold reset, (\d+) ms after \.begin", trace)
    d["bark_ms"] = int(m.group(1)) if m else None
    return {**d, **res}


def _open_in(rec, phase):
    return any(o["dev"] == "pmhang.1" and o["phase"] == phase for o in rec["open"])


def sc_wdnet_ok(vm, outdir):
    """Net on (10 s), no fault: armed across the device phases, released at .end before
    the alarm, the routing word put back, WD2 handed back."""
    d = _wdnet(vm, outdir, 10)
    st = d["status"]
    ok = (d["ready_at_load"] == 1 and st.get("begins") == 1 and st.get("ends") == 1
          and st.get("net") == 0 and st.get("owned") == 0 and st.get("barks") == 0
          and st.get("ctl") == 0 and st.get("route") == 0x2f
          and st.get("alarm") == 10 * 24000000
          and 0 < st.get("count", 0) < 10 * 24000000)
    return ok, d


def sc_wdnet_slow_ok(vm, outdir):
    """Net on (20 s), a callback slow by 8 s but healthy: no reset."""
    d = _wdnet(vm, outdir, 20, hang="suspend", mode="delay", delay_ms=8000)
    st = d["status"]
    ok = (not d["reset"] and st.get("barks") == 0 and st.get("owned") == 0
          and st.get("count", 0) > 8 * 24000000 and st.get("route") == 0x2f)
    return ok, d


def sc_wdnet_hang_suspend(vm, outdir):
    """Net on (10 s), .suspend never returns: the routed bark resets the machine about
    10 s after .begin; the next boot finds the bark and the open callback."""
    d = _wdnet(vm, outdir, 10, hang="suspend")
    ok = (d["reset"] and d["bark_ms"] is not None and 9900 <= d["bark_ms"] <= 12000
          and _open_in(d["recorder"], "dpm_suspend"))
    return ok, d


def sc_wdnet_hang_resume(vm, outdir):
    """Net on (10 s), .resume never returns after the 5 s pm_test delay: reset about 10 s
    after .begin, the open callback in dpm_resume."""
    d = _wdnet(vm, outdir, 10, hang="resume")
    ok = (d["reset"] and d["bark_ms"] is not None and 9900 <= d["bark_ms"] <= 12000
          and _open_in(d["recorder"], "dpm_resume"))
    return ok, d


def sc_wdnet_off_hang(vm, outdir):
    """The default (s2idle_wdt_secs=0): no net, the same hang stays stuck until the harness
    resets the VM, and no bark is recorded: the default PM path is the shipped one."""
    d = _wdnet(vm, outdir, 0, hang="suspend")
    ok = (d["ready_at_load"] == 0 and not d["reset"] and d["bark_ms"] is None
          and _open_in(d["recorder"], "dpm_suspend"))
    return ok, d


SCENARIOS = {
    "baseline": sc_baseline,
    "retention-reboot": sc_retention_reboot,
    "hang-suspend-panic": sc_hang_suspend_panic,
    "hang-resume-warm": sc_hang_resume_warm,
    "hang-cold": sc_hang_cold,
    "spin-irqsoff-panic": sc_spin_irqsoff_panic,
    "oops-async-panic": sc_oops_async_panic,
    "stall-probe": sc_stall_probe,
    "wdnet-ok": sc_wdnet_ok,
    "wdnet-slow-ok": sc_wdnet_slow_ok,
    "wdnet-hang-suspend": sc_wdnet_hang_suspend,
    "wdnet-hang-resume": sc_wdnet_hang_resume,
    "wdnet-off-hang": sc_wdnet_off_hang,
}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("scenarios", nargs="*",
                    default=[n for n in SCENARIOS if not n.startswith("wdnet")])
    ap.add_argument("--out", default=None)
    ap.add_argument("--smp", type=int, default=2)
    args = ap.parse_args()
    run = Path(args.out) if args.out else S / "results/qemu" / time.strftime("%Y%m%d-%H%M%S")
    run.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name in args.scenarios:
        outdir = run / name
        outdir.mkdir(exist_ok=True)
        vm = VM(outdir, "vm", smp=args.smp)
        t0 = time.monotonic()
        try:
            ok, detail = SCENARIOS[name](vm, outdir)
        except Exception as e:  # report and continue with the next scenario
            ok, detail = False, {"error": f"{type(e).__name__}: {e}"}
        finally:
            vm.stop()
        detail["seconds"] = round(time.monotonic() - t0, 1)
        (outdir / "result.json").write_text(json.dumps({"pass": ok, **detail}, indent=1, default=str))
        summary[name] = ok
        print(f"{'PASS' if ok else 'FAIL'} {name} ({detail['seconds']} s)", flush=True)
    (run / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"results in {run}")
    return 0 if all(summary.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
