# SPDX-License-Identifier: MIT
"""Is the engine fit to use, and did the last step go as expected? Reads sysfs and the kernel log, never polls in the background."""
import fcntl
import glob
import os
import re
import time
from pathlib import Path

ROOT = Path("/")                        # the tests point this at a made-up machine
DEVICE = "sys/class/accel/accel0/device"
PARK_LIMIT = 6.0                        # the driver powers the engine off two seconds after the last request

# Lines about the engine, its address translators and its power switch, and lines that mean trouble anywhere.
OURS = re.compile(r"508000000\.neural-processor|5098[024]0000\.iommu|ane_t6021|ane_h16|ane_fw|\bANE\b|power-controller@3a8")
BAD = re.compile(r"quarantin|hung|time[d]? ?out|refus|fail|error|\bfault|oops|warn|abort|wedge|stuck|not released|"
                 r"kept until reboot|first bring-up for a request: -", re.I)
KERNEL = re.compile(r"\bBUG\b|Oops|Internal error|SError|Call trace|Unable to handle|rcu.*stall|soft lockup|"
                    r"blocked for more than|hung_task|apple-dart.*(fault|error)", re.I)


class Unfit(Exception):
    """The engine cannot be used now. Nothing was sent to it."""


class Surprise(Exception):
    """Something unexpected happened on the engine. Nothing more is sent to it."""


class Log:
    """The kernel log from now on."""

    def __init__(self):
        self.fd = os.open(ROOT / "dev/kmsg", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        os.lseek(self.fd, 0, os.SEEK_END)
        self.lines, self.bad, self.rest = [], [], b""

    def poll(self):
        while True:
            try:
                raw = os.read(self.fd, 16384)
            except BlockingIOError:
                break
            except BrokenPipeError:
                self.bad.append("the kernel log overflowed; some lines were not seen")
                continue
            if not raw:
                break
            *whole, self.rest = (self.rest + raw).split(b"\n")
            for line in whole:
                head, sep, text = line.decode("utf-8", "replace").partition(";")
                if not sep or head.startswith(" "):
                    continue
                level = int(head.split(",")[0]) & 7
                ours = OURS.search(text)
                if (ours and (level <= 4 or BAD.search(text.split(": ", 1)[-1]))) or KERNEL.search(text):
                    self.bad.append(text)
                if ours or KERNEL.search(text):
                    self.lines.append(text)
        return self.bad

    def close(self):
        os.close(self.fd)


def state():
    def rd(name):
        return (ROOT / DEVICE / name).read_text().strip()
    try:
        jobs = dict(x.split() for x in rd("ane_stats").splitlines())["jobs"]
        return {"stage": rd("firmware_stage"), "wedged": rd("wedged"), "power": rd("power/runtime_status"), "jobs": int(jobs)}
    except (OSError, KeyError, ValueError):
        raise Unfit("this kernel shows no Neural Engine")


def camera_busy():
    for p in glob.glob(str(ROOT / "sys/bus/platform/devices/580000000.isp/power/runtime_status")):
        return Path(p).read_text().strip() == "active"
    return False


class Guard:
    """Holds the engine for this process. One process at a time: replacing programs while the engine is powered can hang
    a load on this kernel (upstream report 7437), and that can only be avoided if one process knows all programs."""

    def __init__(self):
        run = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        self.lock = self.log = None
        if os.environ.get("NEURAL_ENGINE_OFF") == "1":
            raise Unfit("NEURAL_ENGINE_OFF is set")
        now = state()
        if now["wedged"] != "0" or now["stage"] not in ("probe", "program"):
            raise Unfit(f"the engine is out of service until the laptop restarts (state {now['stage']})")
        if camera_busy() and os.environ.get("NEURAL_ENGINE_WITH_CAMERA") != "1":
            raise Unfit("the camera is in use, and engine and camera together have not been tested on this kernel")
        self.lock = os.open(run / "neural-engine.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.close()
            raise Unfit("another program is using the engine")
        try:
            self.log = Log()
        except OSError:
            self.close()
            raise Unfit("the kernel log cannot be read, so trouble would go unnoticed")
        self.jobs, self.freed = now["jobs"], True      # an earlier process may just have freed its programs
        self.strict = os.environ.get("NEURAL_ENGINE_STRICT") == "1"

    def may_load(self):
        """After a program was freed, new ones wait for the engine to power off (report 7437)."""
        end = time.monotonic() + PARK_LIMIT
        while self.freed:
            power = state()["power"]
            if power == "suspended":
                self.freed = False
            elif time.monotonic() > end:
                raise Unfit("the engine did not power off, so loading another program is not safe now")
            else:
                time.sleep(0.05)

    def check(self, what, jobs=0):
        """Call after a step that made this many requests."""
        if self.strict:
            time.sleep(0.05)            # give late kernel lines time to arrive
        if self.log.poll():
            raise Surprise(f"{what}: kernel said: {self.log.bad[0]}")
        now = state()
        if now["wedged"] != "0" or now["stage"] != "program":
            raise Surprise(f"{what}: the engine's state is {now['stage']}, wedged {now['wedged']}")
        self.jobs += jobs
        if now["jobs"] < self.jobs or (self.strict and now["jobs"] != self.jobs):
            raise Surprise(f"{what}: the engine counted {now['jobs']} requests, expected {self.jobs}")

    def close(self):
        if self.log:
            self.log.close()
        if self.lock is not None:
            os.close(self.lock)
        self.log = self.lock = None
