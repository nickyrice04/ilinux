# SPDX-License-Identifier: MIT
"""Supervisor for the two live Neural Engine scripts. Started by live-first.sh and live-repeat.sh.

It never opens the engine itself. worker.py does, one step per line, and this process looks at the
kernel log, the job counter and the engine's state after every step. The first surprise ends the run.
Results go to results/*.json and are flushed to disk before each step, so a hard hang leaves its name.
"""
import argparse
import glob
import json
import os
import re
import select
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROGRAMS = ROOT / "programs"
PREFLIGHT = ROOT.parents[1] / "ane" / "tools" / "preflight.py"
PARK_LIMIT = 15.0       # the driver powers the engine off two seconds after the last request
KILL_WAIT = 5.0
BOOT_LIMIT, STEP_LIMIT = 60.0, 15.0   # firmware commands time out after 3 s each inside the driver

# Lines about the engine, its three address translators and its power switch, and about the camera.
OURS = re.compile(r"508000000\.neural-processor|5098[024]0000\.iommu|ane_t6021|ane_h16|ane_fw|\bANE\b|power-controller@3a8")
CAMERA = re.compile(r"580000000\.isp|apple[-_]isp|5828[ce]0000\.iommu|582900000\.iommu")
BAD = re.compile(r"quarantin|hung|time[d]? ?out|refus|fail|error|\bfault|oops|warn|abort|wedge|stuck|not released|"
                 r"kept until reboot|first bring-up for a request: -", re.I)
KERNEL = re.compile(r"\bBUG\b|Oops|Internal error|SError|Call trace|Unable to handle|rcu.*stall|soft lockup|"
                    r"blocked for more than|hung_task|page allocation failure|apple-dart.*(fault|error)", re.I)


class Stop(Exception):
    """Something unexpected. Nothing more is sent to the engine."""


class Refuse(Exception):
    """The run did not start."""


class Stuck(Exception):
    """The worker could not be ended: the request is stuck inside the kernel."""


class Machine:
    """Where to read the laptop's state. The rehearsal points this at a made-up one."""

    def __init__(self, base="/"):
        self.base = Path(base)
        self.dev = self.base / "sys/class/accel/accel0/device"

    def read(self, path):
        try:
            return (self.base / path).read_text().strip()
        except OSError:
            return None

    def engine(self):
        def rd(name):
            return (self.dev / name).read_text().strip()
        stats = dict(x.split() for x in rd("ane_stats").splitlines())
        return {"stage": rd("firmware_stage"), "wedged": rd("wedged"), "power": rd("power/runtime_status"),
                "jobs": int(stats["jobs"]), "busy_ns": int(stats["busy_ns"])}

    def camera(self):
        names = {Path(p).parent.name: Path(p).read_text().strip()
                 for p in glob.glob(str(self.base / "sys/class/video4linux/*/name"))}
        linked = bool(glob.glob(str(self.base / "sys/firmware/devicetree/base/soc@*/isp@*/apple,ane")))
        return {"node": sorted(k for k, v in names.items() if v == "apple-isp"),
                "power": self.read("sys/bus/platform/devices/580000000.isp/power/runtime_status"),
                "linked_to_engine": linked}

    def counters(self):
        """Firmware-side counters. Root only, so this is optional and read-only."""
        folder = "/sys/kernel/debug/ane-h17/508000000.neural-processor/"
        out = {}
        for name in ("recoveries", "recover_failures", "irq_wakeups", "irq_timeouts", "execute"):
            if self.base != Path("/"):
                out[name] = self.read(folder.lstrip("/") + name)
                continue
            try:
                p = subprocess.run(["sudo", "-n", "cat", folder + name], capture_output=True, text=True, timeout=5)
                out[name] = p.stdout.strip() if p.returncode == 0 else None
            except (OSError, subprocess.TimeoutExpired):
                out[name] = None
        return out


class Log:
    """Follows the kernel log from now on, through /dev/kmsg."""

    def __init__(self, path):
        self.fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        os.lseek(self.fd, 0, os.SEEK_END)
        self.lines, self.bad, self.other, self.rest = [], [], 0, b""

    def poll(self):
        while True:
            try:
                raw = os.read(self.fd, 16384)
            except BlockingIOError:
                break
            except BrokenPipeError:
                self.bad.append("kernel log overflowed; some lines were not seen")
                continue
            if not raw:
                break
            *whole, self.rest = (self.rest + raw).split(b"\n")
            for line in whole:
                self.take(line.decode("utf-8", "replace"))
        return self.bad

    def take(self, line):
        head, sep, text = line.partition(";")
        if not sep or line.startswith(" "):
            return
        fields = head.split(",")
        level, stamp = int(fields[0]) & 7, int(fields[2]) / 1e6
        ours = OURS.search(text) or CAMERA.search(text)
        entry = f"[{stamp:.6f}] <{level}> {text}"
        if (ours and (level <= 4 or BAD.search(text.split(": ", 1)[-1]))) or KERNEL.search(text):
            self.bad.append(entry)
        if ours or KERNEL.search(text):
            self.lines.append(entry)
        else:
            self.other += 1


class Run:
    def __init__(self, name, machine, worker, out):
        self.machine, self.out = machine, out
        self.rep = {"script": name, "verdict": "RUNNING", "boot": machine.read("proc/sys/kernel/random/boot_id"),
                    "kernel": os.uname().release, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "steps": []}
        self.log = Log(machine.base / "dev/kmsg")
        self.worker_args, self.proc, self.jobs = worker, None, 0

    # Reporting
    def say(self, text, mark="ok"):
        print(f"  {mark:<6}{text}", flush=True)
        self.rep["steps"].append({"mark": mark, "text": text})

    def save(self, doing=None):
        self.rep["doing"] = doing
        self.rep["kernel_lines"], self.rep["other_kernel_lines"] = self.log.lines, self.log.other
        tmp = self.out.with_suffix(".part")
        with open(tmp, "w") as f:
            json.dump(self.rep, f, indent=1)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.out)

    # Checks between steps
    def clean(self, what, stages=("program",), settle=0.05):
        time.sleep(settle)
        if self.log.poll():
            raise Stop(f"{what}: unexpected kernel line: {self.log.bad[0]}")
        now = self.machine.engine()
        if now["wedged"] != "0" or now["stage"] not in stages:
            raise Stop(f"{what}: engine state is {now['stage']}, wedged {now['wedged']}")
        if now["jobs"] != self.jobs:
            raise Stop(f"{what}: job counter is {now['jobs']}, expected {self.jobs}")
        return now

    def ask(self, what, limit, **cmd):
        """One step. The kernel log is read while it runs; the step itself is never interrupted early."""
        self.save(doing=what)
        self.proc.stdin.write((json.dumps(cmd) + "\n").encode())
        self.proc.stdin.flush()
        end, got = time.monotonic() + limit, b""
        while not got.endswith(b"\n"):
            self.log.poll()
            if select.select([self.proc.stdout], [], [], 0.02)[0]:
                more = os.read(self.proc.stdout.fileno(), 1 << 20)
                if not more:
                    raise Stop(f"{what}: the worker ended early")
                got += more
            elif time.monotonic() > end:
                raise Stop(f"{what}: no answer within {limit:.0f} s")
        reply = json.loads(got)
        if not reply["ok"]:
            raise Stop(f"{what}: {reply['error']} after {reply['ms']:.0f} ms")
        return reply

    def start(self):
        self.proc = subprocess.Popen(self.worker_args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, start_new_session=True)

    def end(self):
        """Close the worker, which closes the engine. A worker that survives SIGKILL is stuck in the kernel."""
        if not self.proc or self.proc.poll() is not None:
            return
        self.proc.stdin.close()
        for send in (None, signal.SIGTERM, signal.SIGKILL):
            if send:
                self.proc.send_signal(send)
            try:
                self.proc.wait(KILL_WAIT)
                return
            except subprocess.TimeoutExpired:
                pass
        raise Stuck(f"process {self.proc.pid} does not end")

    # Actions
    def run(self, what, runs, limit=STEP_LIMIT):
        reply = self.ask(what, limit, op="run", runs=runs)
        self.jobs += len(reply["times"])
        if reply["wrong"]:
            w = reply["wrong"]
            raise Stop(f"{what}: wrong answer, {w['wrong_values']} of {w['of']} values, {w}")
        self.clean(what)
        return reply

    def load(self, slot, program, what, limit=STEP_LIMIT):
        self.ask(what, STEP_LIMIT, op="open", slot=slot)
        want = json.loads((PROGRAMS / program / "program.json").read_text())["surfaces"]
        reply = self.ask(what, limit, op="load", slot=slot, dir=str(PROGRAMS / program))
        if reply["surfaces"] != want:
            raise Stop(f"{what}: the driver reports buffers {reply['surfaces']}, expected {want}")
        self.clean(what)
        return reply

    def parked(self, what):
        self.save(doing=what)
        start = time.monotonic()
        while time.monotonic() - start < PARK_LIMIT:
            if self.machine.engine()["power"] == "suspended":
                took = time.monotonic() - start
                self.clean(what, settle=0.2)
                return took
            if self.log.poll():
                raise Stop(f"{what}: unexpected kernel line: {self.log.bad[0]}")
            time.sleep(0.05)
        raise Stop(f"{what}: still powered after {PARK_LIMIT:.0f} s")


def spread(times):
    t = sorted(times)
    return {"n": len(t), "median_ms": round(statistics.median(t), 4), "min_ms": t[0],
            "p99_ms": t[min(len(t) - 1, int(0.99 * len(t)))], "max_ms": t[-1]}


def ready(run, m, args, want_state):
    """Everything that can be checked without touching the engine."""
    if args.rehearse:
        now = m.engine()
        state = "pre-bring-up" if now["stage"] == "probe" else "brought-up"
        holders = []
    else:
        p = subprocess.run([sys.executable, "-I", "-B", str(PREFLIGHT)], capture_output=True, text=True, timeout=60)
        r = json.loads(p.stdout)
        run.rep["preflight"] = {k: r.get(k) for k in ("state", "failures", "firmware", "drm_version", "sysfs", "ac_online")}
        if p.returncode or r["failures"]:
            raise Refuse(f"preflight: {r['failures']}")
        state, holders = r["state"], r["node"]["visible_holders"]
    if holders:
        raise Refuse(f"another program holds the engine: {holders}")
    cam = m.camera()
    run.rep["before"] = {"engine": m.engine(), "camera": cam, "counters": m.counters()}
    run.say("this laptop, kernel 58, its driver and the 27.2 engine firmware are what the script expects")
    if cam["power"] == "active":
        raise Refuse("the camera is in use; close it first")
    if cam["linked_to_engine"]:
        raise Refuse("the camera is linked to the engine on this kernel; the plan assumed it is not")
    if state != want_state:
        raise Refuse(f"engine state is {state}, this script needs {want_state}")
    if run.rep["before"]["engine"]["wedged"] != "0":
        raise Refuse("the engine is already marked as wedged")
    run.jobs = run.rep["before"]["engine"]["jobs"]
    run.say("camera is idle and not linked to the engine; nothing else uses the engine")


def first(run, m):
    run.start()
    caps = run.ask("open", STEP_LIMIT, op="open", slot="a")["caps"]
    if (caps["abi"], caps["chip"]) != (3, 17):
        raise Stop(f"unexpected interface {caps}")
    run.clean("open", stages=("probe",))
    run.say("opened the engine: interface 3, H17; its firmware is still off")
    run.save(doing="first firmware start and load")
    reply = run.ask("first firmware start and load", BOOT_LIMIT, op="load", slot="a", dir=str(PROGRAMS / "add128"))
    if reply["surfaces"] != [[256, 1], [256, 1], [256, 2]]:
        raise Stop(f"unexpected buffers {reply['surfaces']}")
    run.clean("first firmware start and load")
    run.rep["start_ms"] = reply["ms"]
    run.say(f"firmware started and the addition program loaded in {reply['ms']:.0f} ms")
    before = m.engine()["busy_ns"]
    reply = run.run("one addition", [["a", 0]])
    busy = m.engine()["busy_ns"] - before
    run.rep["first_run_ms"], run.rep["busy_ns"] = reply["times"][0], busy
    run.say(f"one addition: {reply['values']} of {reply['values']} values exact, {reply['times'][0]:.3f} ms")
    if busy <= 0:
        raise Stop("the engine's busy time did not move")
    run.say(f"counters: 1 job, engine busy {busy / 1e6:.3f} ms, not wedged")
    run.ask("close", STEP_LIMIT, op="close", slot="a")
    run.rep["park_s"] = round(run.parked("return to idle"), 2)
    run.say(f"engine powered itself off {run.rep['park_s']:.1f} s after the program closed")


def repeat(run, m, provoke):
    run.start()
    timing = run.rep["timing"] = {}
    load = run.load("a", "add128", "wake and load addition", BOOT_LIMIT)
    timing["wake_and_load_ms"] = load["ms"]
    for i in range(20):
        reply = run.run(f"addition {i + 1} of 20", [["a", i + 1]])
        timing.setdefault("first_twenty", []).append(reply["times"][0])
    run.say(f"20 additions, new numbers each time: all exact (woke and loaded in {load['ms']:.0f} ms)")
    timing["addition"] = spread(run.run("200 additions", [["a", i] for i in range(200)])["times"])
    run.say(f"200 more back to back: all exact, median {timing['addition']['median_ms']:.3f} ms")

    run.parked("idle with a program loaded")
    reply = run.run("addition after idle", [["a", 3]], BOOT_LIMIT)
    timing["wake_and_run_ms"] = reply["times"][0]
    run.say(f"slept with the program loaded, woke and ran it again: exact, {reply['times'][0]:.0f} ms")

    load = run.load("d", "dncnn20", "load the denoiser beside the addition")
    timing["load_denoiser_ms"] = load["ms"]
    for i in range(10):
        run.run(f"switch {i + 1} of 10", [["a", i], ["d", i]])
    run.say("two programs loaded together, switched 20 times: all exact")
    timing["denoiser"] = spread(run.run("200 denoiser runs", [["d", i] for i in range(200)])["times"])
    both = run.run("200 switches", [["ad"[i % 2], i // 2] for i in range(200)])["times"]
    timing["addition_switching"], timing["denoiser_switching"] = spread(both[0::2]), spread(both[1::2])
    run.say(f"denoiser median {timing['denoiser']['median_ms']:.3f} ms alone, "
            f"{timing['denoiser_switching']['median_ms']:.3f} ms when switching every run")

    for i in range(3):
        for slot, program in (("b", "sub128"), ("a", "add128")):
            run.ask("close a program", STEP_LIMIT, op="close", slot="a" if slot == "b" else "b")
            run.parked(f"power-off before replacement {i + 1}")
            load = run.load(slot, program, f"replacement {i + 1}: load {program}", BOOT_LIMIT)
            timing.setdefault("replace_ms", []).append(load["ms"])
            run.run(f"replacement {i + 1}: run {program}", [[slot, i], ["d", i]], BOOT_LIMIT)
    run.say("replaced one program by another 6 times, each after the engine had powered off: all exact")

    if provoke:
        for i in range(20):
            slot, program = (("b", "sub128"), ("a", "add128"))[i % 2]
            run.ask("close a program", STEP_LIMIT, op="close", slot="a" if slot == "b" else "b")
            run.load(slot, program, f"direct replacement {i + 1} of 20: load {program}")
            run.run(f"direct replacement {i + 1} of 20: run {program}", [[slot, i], ["d", i]])
        run.say("replaced programs 20 times without waiting: all exact, the reported fault did not appear")
        run.ask("close", STEP_LIMIT, op="close", slot="a")
    else:
        run.ask("close", STEP_LIMIT, op="close", slot="a")
    run.ask("close", STEP_LIMIT, op="close", slot="d")
    run.rep["park_s"] = round(run.parked("return to idle"), 2)
    run.say(f"everything closed; engine powered itself off after {run.rep['park_s']:.1f} s")


def passed_first(boot, results):
    for p in sorted(results.glob("first-*.json"), reverse=True):
        r = json.loads(p.read_text())
        if r.get("boot") == boot:
            return r["verdict"] == "PASS"
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script", choices=("first", "repeat"))
    ap.add_argument("--provoke", action="store_true")
    ap.add_argument("--rehearse", metavar="SCENARIO")
    args = ap.parse_args()
    os.umask(0o077)

    def ended(*_):
        raise KeyboardInterrupt
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, ended)
    if args.rehearse:
        sys.path.insert(0, str(ROOT / "test"))
        import fake
        m, worker, results = fake.build(args.script, args.rehearse)
    else:
        m, results = Machine(), ROOT / "results"
        worker = [sys.executable, "-I", "-B", "-c",
                  f"import sys; sys.path.insert(0, {str(HERE)!r}); import worker; worker.main()"]
    out = results / f"{args.script}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    run = Run(args.script, m, worker, out)
    code, note = 0, None
    try:
        if args.script == "repeat" and not passed_first(run.rep["boot"], results):
            raise Refuse("live-first.sh has not passed since the laptop was started")
        ready(run, m, args, "pre-bring-up" if args.script == "first" else "brought-up")
        first(run, m) if args.script == "first" else repeat(run, m, args.provoke)
        cam = m.camera()
        if cam != run.rep["before"]["camera"]:
            raise Stop(f"the camera's state changed: {run.rep['before']['camera']} to {cam}")
        talk = [x for x in run.log.lines if CAMERA.search(x)]
        run.say("camera device still there and still idle" + (f"; it logged {len(talk)} ordinary lines" if talk else ", and it logged nothing"))
        run.rep["verdict"] = "PASS"
    except Refuse as e:
        run.rep["verdict"], note, code = "REFUSED", str(e), 2
    except (Stop, OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        run.rep["verdict"], note, code = "STOPPED", f"{e}" if isinstance(e, Stop) else f"{type(e).__name__}: {e}", 1
    except KeyboardInterrupt:
        run.rep["verdict"], note, code = "STOPPED", "interrupted", 1
    if note:
        run.rep["reason"] = note
        run.say(note, "STOP" if code == 1 else "no")
    try:
        run.end()
    except Stuck as e:
        run.rep["verdict"], run.rep["stuck"], code = "STUCK", str(e), 3
        run.say(f"{e}: the request is stuck in the kernel. Save your work and restart the laptop.", "STOP")
    if code != 2:
        if code == 1:
            time.sleep(0 if args.rehearse else 5)   # give the driver's own recovery time to report
        run.log.poll()
        run.rep["after"] = {"engine": m.engine(), "camera": m.camera(), "counters": m.counters()}
    if run.rep["verdict"] == "PASS" and run.log.bad:
        run.rep["verdict"], run.rep["reason"], code = "STOPPED", f"late kernel line: {run.log.bad[0]}", 1
        run.say(run.rep["reason"], "STOP")
    if code == 1:
        after = run.rep["after"]["engine"]
        healthy = after["wedged"] == "0" and after["stage"] in ("probe", "program")
        run.rep["advice"] = ("The engine recovered or was never affected. No restart is needed. Do not run this again before the report is read."
                             if healthy else
                             "The engine is out of service until the laptop restarts. Everything else keeps working; restart when convenient.")
        run.say(run.rep["advice"], "")
    run.save()
    print(f"{run.rep['verdict']}  {out}")
    return code


if __name__ == "__main__":
    sys.exit(main())
