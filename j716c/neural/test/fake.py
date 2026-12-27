# SPDX-License-Identifier: MIT
"""A made-up engine, kernel log and sysfs for rehearsals. It cannot reach the real device.

The fake replaces open, close and ioctl inside the worker. It reads the same packed structures and
user pointers the kernel would, checks the same rules (build-58 ane_h16_accel.c), and answers from the
packaged test programs. State lives in files under work/fake, shaped like /sys, /proc and /dev/kmsg.
"""
import ctypes
import errno
import hashlib
import json
import os
import shutil
import struct
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = ROOT / "work" / "fake"
IDLE = 0.25          # stands in for the driver's two seconds
SCENARIOS = {
    "clean": "everything works", "noisy": "an unrelated Wi-Fi warning appears; must not stop the run",
    "bringup": "the firmware does not start", "load": "the first load times out and the driver recovers",
    "wrong": "one value is wrong in the first run", "stale": "an execution returns without writing the output",
    "late-wrong": "a wrong value on job 9", "run": "an execution times out on job 9 and the driver recovers",
    "warning": "the driver warns while powering off", "awake": "the engine never powers off",
    "camera": "the camera driver logs an error", "camera-busy": "the camera is in use before the start",
    "used": "the engine was already started before the first script", "counter": "the job counter stays still",
    "churn": "the fault of kernel report 7437: a load right after a close times out",
    "hang": "a request never returns; the worker can be ended", "died": "the worker disappears",
}


class Engine:
    def __init__(self, scenario):
        self.s, self.fds, self.next = scenario, {}, 1000
        self.lock, self.last, self.closed_at = threading.RLock(), time.monotonic(), 0
        self.known = {}
        for d in (ROOT / "programs").iterdir():
            spec = json.loads((d / "program.json").read_text())
            self.known[spec["sha256"]["program.hwx"]] = (spec, {
                tuple(spec["sha256"][n] for n in c["inputs"]): (d / c["expected"]).read_bytes() for c in spec["cases"]})
        threading.Thread(target=self.idle, daemon=True).start()

    def put(self, name, value):
        (BASE / "sys/class/accel/accel0/device" / name).write_text(value + "\n")

    def get(self, name):
        return (BASE / "sys/class/accel/accel0/device" / name).read_text().strip()

    def log(self, level, text, dev="ane_t6021 508000000.neural-processor: "):
        with open(BASE / "dev/kmsg", "a") as f:
            f.write(f"{level},1,{int(time.monotonic() * 1e6)},-;{dev}{text}\n SUBSYSTEM=platform\n")

    def idle(self):
        while True:
            time.sleep(0.02)
            with self.lock:
                if self.get("power/runtime_status") == "active" and time.monotonic() - self.last > IDLE and self.s != "awake":
                    if self.s == "warning":
                        self.log(4, "H17 ANE: telemetry busy before the stop: 0x1")
                    self.log(6, "H17 ANE: SUSPEND acknowledged, wrapper status 0x1")
                    self.log(6, "H17 ANE: idle: parked until the next request")
                    self.put("power/runtime_status", "suspended")
                    self.closed_at = 0

    def wake(self):
        if self.get("wedged") == "1":
            raise OSError(errno.EIO, "quarantined")
        if self.get("firmware_stage") == "probe":
            self.log(6, "ANE map: reserved preload, SID0 on three DARTs, DAPF verified")
            if self.s == "bringup":
                self.log(3, "ANE quarantined (-110); mappings and power retained, reboot required")
                self.log(6, "H17 ANE: first bring-up for a request: -110")
                self.put("firmware_stage", "quarantined")
                self.put("wedged", "1")
                raise OSError(errno.ETIMEDOUT, "bring-up")
            self.log(6, "H17 ANE: first bring-up for a request: 0")
            self.put("firmware_stage", "program")
        elif self.get("power/runtime_status") == "suspended":
            self.log(6, "H17 ANE: up for a request")
        self.put("power/runtime_status", "active")
        if self.s == "noisy":
            self.log(4, "Unexpected roam event", "brcmfmac: ")
        if self.s == "camera":
            self.log(3, "firmware stopped answering, error -110", "apple-isp 580000000.isp: ")

    def timeout(self):
        time.sleep(0.3)
        self.log(4, "H17 ANE: session quarantined (-110); restarting the engine")
        self.log(6, "H17 ANE: firmware recovered after a hung request in 312 ms (off 100 ms), 0 programs replayed; "
                    "recovery 1 of 5 within 60 s")
        raise OSError(errno.ETIMEDOUT, "firmware")

    def open(self, path, flags, *rest):
        assert path == "/dev/accel/accel0" and flags & os.O_RDWR
        self.next += 1
        self.fds[self.next] = None
        return self.next

    def close(self, fd):
        with self.lock:
            if self.fds.pop(fd) is not None:
                self.last = self.closed_at = time.monotonic()

    def ioctl(self, fd, number, arg):
        if self.s == "hang" and number & 0xFF == 0x48:
            time.sleep(3600)
        if self.s == "died" and number & 0xFF == 0x48:
            os._exit(1)
        with self.lock:
            size = number >> 16 & 0x3FFF
            assert len(arg) == size and fd in self.fds
            answer = {0x40: self.caps, 0x47: self.load, 0x48: self.execute}[number & 0xFF](fd, bytes(arg))
            self.last = time.monotonic()
            if answer is not None:
                arg[:] = answer

    def caps(self, fd, arg):
        if any(arg):
            raise OSError(errno.EINVAL, "flags")
        return struct.pack("<8I", 0, 32, 3, 17, 16, 0, 16, 0)

    def load(self, fd, arg):
        hwx_at, hwx_len, table_at, count, flags, _, pad, *_ = struct.unpack("<QQQIIII4Q4I", arg)
        if flags or pad:
            raise OSError(errno.EINVAL, "flags")
        self.wake()                 # before any check of the file, as in the driver
        if self.fds[fd] is not None:
            raise OSError(errno.EBUSY, "one program per file")
        hwx = ctypes.string_at(hwx_at, hwx_len)
        spec, answers = self.known[hashlib.sha256(hwx).hexdigest()]
        if count != 4:
            raise OSError(errno.EINVAL, "sections")
        for i, name in enumerate(("generic.bin", "operation.bin", "procedure.bin", "text-properties.bin")):
            kind, length, at = struct.unpack("<IIQ", ctypes.string_at(table_at + 16 * i, 16))
            if kind != i + 1 or not 0x28 <= length <= 0x10000 or length % 4:
                raise OSError(errno.EINVAL, "section")
            assert hashlib.sha256(ctypes.string_at(at, length)).hexdigest() == spec["sha256"][name]
        if self.s == "load" or (self.s == "churn" and self.closed_at):
            self.timeout()
        self.fds[fd] = (spec, answers)
        sizes = [x[0] for x in spec["surfaces"]] + [0] * 4
        ways = [x[1] for x in spec["surfaces"]] + [0] * 4
        return struct.pack("<QQQIIII4Q4I", hwx_at, hwx_len, table_at, count, 0, len(spec["surfaces"]), 0, *sizes[:4], *ways[:4])

    def execute(self, fd, arg):
        spec, answers = self.fds[fd]
        table_at, count, flags = struct.unpack("<QII", arg)
        if count != len(spec["surfaces"]) or flags:
            raise OSError(errno.EINVAL, "count")
        self.wake()
        jobs = int(self.get("ane_stats").split()[3]) + 1
        if self.s == "run" and jobs == 9:
            self.timeout()
        inputs, out = [], None
        for i, (size, way) in enumerate(spec["surfaces"]):
            at, length = struct.unpack("<QQ", ctypes.string_at(table_at + 16 * i, 16))
            if length != size:
                raise OSError(errno.EINVAL, "size")
            if way == 1:
                inputs.append(hashlib.sha256(ctypes.string_at(at, length)).hexdigest())
            else:
                out = at
        want = bytearray(answers[tuple(inputs)])
        if self.s == "wrong" or (self.s == "late-wrong" and jobs == 9):
            want[6] ^= 1
        if self.s != "stale":
            ctypes.memmove(out, bytes(want), len(want))
        time.sleep(0.0001)
        if self.s != "counter":
            busy = int(self.get("ane_stats").split()[1]) + 100000
            self.put("ane_stats", f"busy_ns {busy}\njobs {jobs}")


def worker():
    """Entry point of the rehearsal's worker: the real worker.py on top of the fake engine."""
    sys.path.insert(0, str(ROOT / "live"))
    import engine
    import worker as real
    fake = Engine(sys.argv[1])
    engine.sys_open, engine.sys_close, engine.ioctl = fake.open, fake.close, fake.ioctl
    real.main()


def build(script, scenario):
    import live
    if scenario not in SCENARIOS:
        sys.exit("scenarios:\n" + "\n".join(f"  {k:<12} {v}" for k, v in SCENARIOS.items()))
    print(f"  REHEARSAL '{scenario}' on a made-up engine: {SCENARIOS[scenario]}")
    shutil.rmtree(BASE, ignore_errors=True)
    dev = BASE / "sys/class/accel/accel0/device"
    for d in (dev / "power", BASE / "dev", BASE / "proc/sys/kernel/random", BASE / "sys/class/video4linux/video0",
              BASE / "sys/bus/platform/devices/580000000.isp/power", BASE / "results"):
        d.mkdir(parents=True)
    started = script == "repeat" or scenario == "used"
    for name, value in {"firmware_stage": "program" if started else "probe", "wedged": "0", "power/runtime_status": "suspended",
                        "ane_stats": "busy_ns 400000\njobs 1" if started else "busy_ns 0\njobs 0"}.items():
        (dev / name).write_text(value + "\n")
    (BASE / "dev/kmsg").write_text("6,0,0,-;an old line with ANE error that must be ignored\n")
    (BASE / "proc/sys/kernel/random/boot_id").write_text("rehearsal\n")
    (BASE / "sys/class/video4linux/video0/name").write_text("apple-isp\n")
    (BASE / "sys/bus/platform/devices/580000000.isp/power/runtime_status").write_text(
        "active\n" if scenario == "camera-busy" else "suspended\n")
    if script == "repeat":
        (BASE / "results/first-1.json").write_text(json.dumps({"boot": "rehearsal", "verdict": "PASS"}))
    if scenario == "hang":
        live.STEP_LIMIT, live.KILL_WAIT = 1.0, 0.5
    if scenario == "awake":
        live.PARK_LIMIT = 1.0
    argv = [sys.executable, "-I", "-B", "-c", f"import sys; sys.path.insert(0, {str(HERE)!r}); import fake; fake.worker()", scenario]
    return live.Machine(BASE), argv, BASE / "results"
