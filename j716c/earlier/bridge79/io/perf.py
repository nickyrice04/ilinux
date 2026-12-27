#!/usr/bin/python3
"""Manual storage performance candidate: synthetic data, measured write cap, refuses when risky.

    python3 -IB summit/bridge79/io/perf.py plan [--mib N] [--supervised-79]
    python3 -IB summit/bridge79/io/perf.py run --mib N --confirm-write-mib N [--supervised-79]

`plan` is read-only: it runs the io probe and every gate and prints what `run` would do.
`run` is manual only, never part of a screening lane or the 79 trial. When every gate passes it
writes N MiB of os.urandom data (default 256, hard maximum 1024) into a private scratch directory
inside summit/bridge79/io, measures write+fsync and cold read throughput, verifies a SHA-256 of
every byte, measures small-fsync latency, deletes everything and reports. The device's own
written-sector counter is the cap: if the NVMe namespace records more than 2*N MiB + 128 MiB of
writes during the run, or the die heats past 85 C, or 120 s pass, it stops, deletes the data
and reports `aborted`. Exit 0 plan ok or run verified, 1 data mismatch or I/O error (an
integrity regression), 2 refused or aborted. It never runs as root and never touches a device
node, another directory or the network. Output never contains paths below the io folder.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
SCHEMA = "eyelinux.bridge79.io.perf/1"
HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.path.dirname(HERE)
MIB = 1 << 20
GIB = 1 << 30
DEFAULT_MIB, MIN_MIB, MAX_MIB = 256, 16, 1024
CHUNK = 4 * MIB
TIME_LIMIT_S = 120
START_DIE_MC = 70000          # refuse to start above this (perf adds heat)
ABORT_DIE_MC = 85000          # power probe DIE_RISK_MC
MIN_BATTERY = 30
MAX_IO_PRESSURE = 5.0         # /proc/pressure/io some avg10 (%)
MIN_UNALLOCATED = 8 * GIB
FSYNC_SAMPLES = 64
SCRATCH_PREFIX = "perf-scratch"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def device_cap(mib):
    return 2 * mib * MIB + 128 * MIB


def die_reading(power, root="/"):
    """Die temperature only: one hwmon name lookup, as the power probe does it, not a full SMC sweep.
    Returns (mC, None) or (None, reason). The power Reader's deadline raises TimeoutError, an OSError
    subclass: it must end the run as `aborted`, never as an I/O error (a false integrity regression)."""
    try:
        r = power.Reader(root)
        for h in r.ls("sys/class/hwmon"):
            if r.text(f"sys/class/hwmon/{h}/name") == "macsmc_soc_die":
                mc = r.int(f"sys/class/hwmon/{h}/temp1_input")
                return (mc, None) if isinstance(mc, int) else (None, "die temperature unreadable")
        return None, "no die sensor"
    except (OSError, ValueError) as exc:
        return None, f"die read failed ({type(exc).__name__})"


# ----------------------------------------------------------------------------- observation
def observe(root="/", journal=None):
    """Everything the gates need, read-only. Fixture roots are allowed (tests); `run` refuses them."""
    probe_mod = load("io_probe", os.path.join(HERE, "probe.py"))
    power = load("power_probe", os.path.join(BRIDGE, "power", "probe.py"))
    screening = load("screening", os.path.join(BRIDGE, "screening.py"))
    pr = probe_mod.Probe(root, journal)
    doc, code = pr.run("auto")
    reader = power.Reader(root)
    ctx = power.context(reader)
    obs = {"root": root, "euid": os.geteuid(), "probe_verdict": doc.get("verdict"), "probe_exit": code,
           "probe_failed": [c["id"] for c in doc.get("checks", []) if c["status"] == "fail"],
           "probe_skipped": [c["id"] for c in doc.get("checks", []) if c["status"] == "skip"],
           "build": (doc.get("kernel") or {}).get("build"),
           "ac_online": ctx.get("ac_online"), "battery_percent": ctx.get("battery_percent"),
           "die_mC": ctx.get("die_mC"), "max_mC": ctx.get("max_mC")}
    btrfs = (doc.get("filesystems") or {}).get("btrfs") or {}
    obs["unallocated_gib"] = btrfs.get("unallocated_gib")
    obs["metadata_used"] = btrfs.get("metadata_used")
    obs["root_free_pct"] = (doc.get("filesystems") or {}).get("root_free_pct")
    obs["io_pressure"] = io_pressure(pr.text("/proc/pressure/io"))
    cmdline = (pr.text("/proc/cmdline") or "").split()  # only flag presence is kept; values are not printed
    obs["trial_boot"] = any(f in cmdline for f in screening.TRIAL_FLAGS)
    up = pr.text("/proc/uptime")
    obs["uptime_s"] = float(up.split()[0]) if up else None
    obs["settle_s"] = screening.SETTLE
    obs["device_counter"] = sectors_written(pr) is not None
    obs["scratch_leftover"] = sorted(n for n in os.listdir(HERE) if n.startswith(SCRATCH_PREFIX))
    target = target_mount(pr)
    obs.update(target)
    obs["_probe"] = pr
    return obs


def io_pressure(text):
    m = re.search(r"some avg10=([\d.]+)", text or "")
    return float(m.group(1)) if m else None


def sectors_written(pr):
    stat = pr.text("/sys/block/nvme0n1/stat")
    f = (stat or "").split()
    return int(f[6]) if len(f) >= 7 and f[6].isdigit() else None


def target_mount(pr):
    """Filesystem of the scratch directory: longest mount prefix of the io folder (path never printed)."""
    real = os.path.realpath(HERE)
    best = None
    for line in (pr.text("/proc/self/mounts") or "").splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        mp = parts[1].replace("\\040", " ")
        if (real == mp or real.startswith(mp.rstrip("/") + "/")) and (best is None or len(mp) > len(best[0])):
            best = (mp, parts[2], parts[0], parts[3].split(","))
    if best is None:
        return {"target_mount": None, "target_fs": None, "target_on_nvme": False, "target_rw": False}
    mp, fs, src, opts = best
    known = ("/", "/home")
    return {"target_mount": mp if mp in known else "other", "target_fs": fs,
            "target_on_nvme": bool(re.fullmatch(r"/dev/nvme0n1p\d+", src)), "target_rw": "rw" in opts}


# ----------------------------------------------------------------------------- gates
def decide(obs, mib, confirm=None, supervised_79=False, mode="plan"):
    """Return the list of refusals (empty: allowed). Pure: tests feed synthetic observations."""
    refuse = []

    def no(gid, value, why):
        refuse.append({"gate": gid, "value": value, "reason": why})

    if mode == "run" and confirm != mib:
        no("confirm", confirm, "run needs --confirm-write-mib equal to --mib")
    if mode == "run" and obs.get("root") != "/":
        no("live_root", "fixture", "run only on the live system; --root is for plan tests")
    if not isinstance(mib, int) or not MIN_MIB <= mib <= MAX_MIB:
        no("size", mib, f"--mib must be {MIN_MIB}..{MAX_MIB}")
    if obs.get("euid") == 0:
        no("user", 0, "never as root: a root-owned scratch file could survive and the cap must not be bypassable")
    if obs.get("probe_verdict") == "pass" and obs.get("probe_skipped"):
        no("probe", obs["probe_skipped"], "an io probe check could not be evaluated (journal unreadable?): "
                                          "a clean result is required, not a partial one")
    if obs.get("probe_verdict") != "pass":
        no("probe", obs.get("probe_failed") or obs.get("probe_verdict"),
           "io probe is not clean (storage, filesystem or identity); fix that first")
    build = obs.get("build")
    if build not in ("58", "79"):
        no("build", build, "unknown build")
    if obs.get("trial_boot"):
        no("trial", True, "this is an automated 79 trial boot (watchdog and trial flags on the command line)")
    if build == "79" and not supervised_79:
        no("build79", build, "79 changes the btrfs and NVMe data paths: run only in a supervised session "
                             "with --supervised-79 after a fresh backup")
    up, settle = obs.get("uptime_s"), obs.get("settle_s") or 240
    if up is None or up < settle:
        no("settle", up, f"wait until {settle} s after boot")
    if obs.get("ac_online") != 1:
        no("ac", obs.get("ac_online"), "on battery: a power loss mid-write is the risk this test must not add")
    if not isinstance(obs.get("battery_percent"), int) or obs["battery_percent"] < MIN_BATTERY:
        no("battery", obs.get("battery_percent"), f"battery below {MIN_BATTERY}%")
    die = obs.get("die_mC")
    if not isinstance(die, int) or die >= START_DIE_MC:
        no("thermal", die, f"die temperature unknown or >= {START_DIE_MC // 1000} C")
    psi = obs.get("io_pressure")
    if psi is None or psi > MAX_IO_PRESSURE:
        no("io_pressure", psi, "other I/O is running: numbers would be noise and the cap could trip")
    unalloc = obs.get("unallocated_gib")
    if unalloc is None or unalloc * GIB < max(MIN_UNALLOCATED, 4 * (mib or 0) * MIB):
        no("space", unalloc, "btrfs unallocated space too low for a safe temporary file")
    # Metadata chunks run ~90% full in normal use (58 live: 0.899); only a problem with little left to allocate.
    if (obs.get("metadata_used") or 0) > 0.95 and (unalloc or 0) < 16:
        no("metadata", obs.get("metadata_used"), "btrfs metadata over 95% used with under 16 GiB unallocated")
    if obs.get("target_fs") != "btrfs" or not obs.get("target_on_nvme") or not obs.get("target_rw"):
        no("target", [obs.get("target_mount"), obs.get("target_fs")], "scratch would not land on the internal btrfs")
    if not obs.get("device_counter"):
        no("device_counter", None, "nvme0n1 write counter unreadable: the measured cap cannot be enforced")
    if obs.get("scratch_leftover"):
        no("leftover", len(obs["scratch_leftover"]), "a previous scratch directory or lock exists; inspect and remove it")
    return refuse


# ----------------------------------------------------------------------------- run (manual only)
class Abort(Exception):
    pass


def execute(pr, mib):
    """Write, verify and delete synthetic data. Only reached after decide() returned no refusals."""
    lock = os.path.join(HERE, SCRATCH_PREFIX + ".lock")
    fd_lock = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    scratch = os.path.join(HERE, f"{SCRATCH_PREFIX}-{os.getpid()}")
    data_path = os.path.join(scratch, "data.bin")
    small_path = os.path.join(scratch, "fsync.bin")
    power = load("power_probe", os.path.join(BRIDGE, "power", "probe.py"))
    cap = device_cap(mib)
    t0 = time.monotonic()
    w0 = sectors_written(pr)
    res = {"mib": mib, "device_cap_bytes": cap}

    def guard():
        dw = (sectors_written(pr) - w0) * 512
        if dw > cap:
            raise Abort(f"device wrote {dw} bytes, cap {cap}")
        if time.monotonic() - t0 > TIME_LIMIT_S:
            raise Abort("time limit")
        die, err = die_reading(power)
        if err:
            raise Abort(f"thermal: {err}")
        if die >= ABORT_DIE_MC:
            raise Abort(f"die {die} mC")

    try:
        os.mkdir(scratch, 0o700)
        h = hashlib.sha256()
        fd = os.open(data_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            ts = time.monotonic()
            for i in range(mib * MIB // CHUNK):
                buf = os.urandom(CHUNK)
                h.update(buf)
                os.write(fd, buf)
                if i % 8 == 7:
                    guard()
            tf = time.monotonic()
            os.fsync(fd)
            te = time.monotonic()
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
        res["write_MBps"] = round(mib * MIB / 1e6 / (te - ts), 1)
        res["final_fsync_ms"] = round((te - tf) * 1000, 1)
        guard()
        h2 = hashlib.sha256()
        fd = os.open(data_path, os.O_RDONLY)
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            ts = time.monotonic()
            while True:
                b = os.read(fd, CHUNK)
                if not b:
                    break
                h2.update(b)
            res["read_MBps"] = round(mib * MIB / 1e6 / (time.monotonic() - ts), 1)
        finally:
            os.close(fd)
        res["verified"] = h.digest() == h2.digest()
        lat = []
        fd = os.open(small_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            for i in range(FSYNC_SAMPLES):
                os.pwrite(fd, os.urandom(4096), (i % 16) * 4096)
                ts = time.monotonic()
                os.fsync(fd)
                lat.append((time.monotonic() - ts) * 1000)
        finally:
            os.close(fd)
        lat.sort()
        res["fsync_4k_ms"] = {"p50": round(lat[len(lat) // 2], 2), "p99": round(lat[int(len(lat) * 0.99) - 1], 2),
                              "max": round(lat[-1], 2)}
        guard()
        res["status"] = "verified" if res["verified"] else "mismatch"
    except Abort as exc:
        res["status"], res["abort"] = "aborted", str(exc)
    except OSError as exc:
        res["status"], res["error"] = "io_error", f"{type(exc).__name__} errno {exc.errno}"
    finally:
        for p in (data_path, small_path):
            try:
                os.unlink(p)
            except FileNotFoundError:
                pass
        with contextlib.suppress(FileNotFoundError):
            os.rmdir(scratch)
        os.close(fd_lock)
        os.unlink(lock)
        res["device_written_bytes"] = (sectors_written(pr) - w0) * 512
        res["write_amplification"] = round(res["device_written_bytes"] / (mib * MIB), 2)
        res["elapsed_s"] = round(time.monotonic() - t0, 1)
    return res


# ----------------------------------------------------------------------------- main
def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("mode", choices=("plan", "run"))
    a.add_argument("--mib", type=int, default=DEFAULT_MIB)
    a.add_argument("--confirm-write-mib", type=int, default=None)
    a.add_argument("--supervised-79", action="store_true")
    a.add_argument("--pretty", action="store_true")
    a.add_argument("--root", default="/", help=argparse.SUPPRESS)          # fixtures (plan tests only)
    a.add_argument("--journal-file", default=None, help=argparse.SUPPRESS)  # fixtures (plan tests only)
    args = a.parse_args(argv)
    journal = None
    if args.journal_file:
        with open(args.journal_file, "rb") as f:
            journal = f.read().decode("utf-8", "replace")
    obs = observe(args.root, journal)
    pr = obs.pop("_probe")
    refusals = decide(obs, args.mib, args.confirm_write_mib, args.supervised_79, args.mode)
    doc = {"schema": SCHEMA, "mode": args.mode, "mib": args.mib, "device_cap_bytes": device_cap(args.mib),
           "time_limit_s": TIME_LIMIT_S, "observed": {k: v for k, v in obs.items() if k != "root"},
           "refusals": refusals}
    if refusals:
        doc.update(verdict="refused", exit=2)
    elif args.mode == "plan":
        doc.update(verdict="would_run", exit=0,
                   plan=[f"write {args.mib} MiB of random data in {CHUNK // MIB} MiB chunks, fsync",
                         "drop the file from the page cache, read it back, compare SHA-256",
                         f"{FSYNC_SAMPLES} x 4 KiB write+fsync latency samples",
                         "delete the scratch directory and lock; report the device write delta"])
    else:
        res = execute(pr, args.mib)
        code = {"verified": 0, "mismatch": 1, "io_error": 1}.get(res["status"], 2)
        doc.update(verdict=res["status"], exit=code, result=res)
    sys.stdout.write(json.dumps(doc, indent=1 if args.pretty else None, sort_keys=True) + "\n")
    return doc["exit"]


if __name__ == "__main__":
    sys.exit(main())
