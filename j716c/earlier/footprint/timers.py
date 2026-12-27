"""Count G17 rescan deadlines on kernel 58. Never store raw timer lists."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from idle import SUMMIT, SYS, event_cost

TIMER = "/proc/timer_list"
CAPACITY = "/sys/kernel/debug/aurora-g17/capacity"
PREFIXES = ("compute_admission_demand=", "render_slots ", "firmware_linked_render_graphs ",
            "drained_render_pairs ", "render_pool_leases ", "failed_kills ", "compute_slots ",
            "scheduler_teardown ", "execution_contexts_fenced ", "poll_state ")
CALLBACK = re.compile(r"asahi_core3g176Shared\w+RawHrTimerCallback3run\w* \[aurora\]")


def deadlines(text):
    dumps = text.split("Timer List Version:")[1:]
    cpus, expires = set(), set()
    seen = 0
    for dump in dumps:
        lines = dump.splitlines()
        cpu = None
        found = False
        for i, line in enumerate(lines):
            if line.startswith("cpu:"):
                cpu = int(line.split()[1])
            if not CALLBACK.search(line):
                continue
            if cpu is None or i+1 == len(lines):
                raise ValueError("incomplete timer record")
            match = re.search(r"expires at (\d+)-\d+ nsecs", lines[i+1])
            if not match:
                raise ValueError("missing timer deadline")
            # Absolute deadlines only. The 'in ...' field is relative to the
            # start of a non-atomic, sequential traversal of all CPUs.
            found = True
            cpus.add(cpu)
            expires.add(int(match[1]))
        if cpu is None:
            raise ValueError("timer dump has no CPUs")
        seen += int(found)
    return dict(reads=len(dumps), present=seen, unique_deadlines=len(expires), cpus=sorted(cpus))


def observe(elevated):
    if os.uname().release != "7.3.0-1-58-ARCH":
        raise RuntimeError("timer symbol and capacity format only checked on kernel 58")
    path, token = event_cost.find_worker()
    if token[2] != "aurora_g17_rt_ev":
        raise ValueError("wrong event worker")
    stats = next((SYS / "class/drm").glob("renderD*/device/agx_stats"))

    def read(paths):
        command = ["/usr/bin/sudo", "-n"] if elevated else []
        return subprocess.run(command + ["/usr/bin/cat", *paths], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=5, check=True).stdout

    def counters():
        lines = read([CAPACITY]).splitlines()
        rows = [line for line in lines if line.startswith(PREFIXES)]
        if not all(sum(s.startswith(key) for s in rows) == 1 for key in PREFIXES[:-1]):
            raise ValueError("incomplete capacity view")
        return rows

    result = dict(kernel=os.uname().release, start=counters(), groups=[])
    for _ in range(5):
        first = event_cost.sample(path, token, stats)
        group = deadlines(read([TIMER] * 8))
        if group["reads"] != 8:
            raise ValueError("timer list unavailable or incomplete")
        time.sleep(0.2)
        diff = event_cost.measure(first, event_cost.sample(path, token, stats))
        for field in ("dispatches_per_s", "one_cpu_pct"):
            group[field] = diff[field]
        result["groups"].append(group)
    result["end"] = counters()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sudo-read", action="store_true",
                        help="noninteractive sudo cat of the two fixed diagnostic files only")
    args = parser.parse_args()
    with (SUMMIT / "rollout/lab.lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(observe(args.sudo_read), indent=2))
