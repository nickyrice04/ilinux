# SPDX-License-Identifier: MIT
"""Watches any command that uses the engine, from a separate process. Started by supervise.sh, which holds the lab lock.

The command's own library checks log, state and request count between steps (strict mode). This process follows the kernel log,
the engine's state and the camera at the same time, ends the command at the first surprise, and never retries.
"""
import json
import os
import select
import signal
import subprocess
import sys
import time

import live
from live import Machine, Refuse, Run, Stop, Stuck


def ready(run, m):
    p = subprocess.run([sys.executable, "-I", "-B", str(live.PREFLIGHT)], capture_output=True, text=True, timeout=60)
    r = json.loads(p.stdout)
    if p.returncode or r["failures"]:
        raise Refuse(f"preflight: {r['failures']}")
    if r["node"]["visible_holders"]:
        raise Refuse(f"another program holds the engine: {r['node']['visible_holders']}")
    if not r["ac_online"]:
        raise Refuse("the charger is not connected")
    run.rep["before"] = {"engine": m.engine(), "camera": m.camera(), "counters": m.counters()}
    now, cam = run.rep["before"]["engine"], run.rep["before"]["camera"]
    if cam["power"] == "active" or cam["linked_to_engine"]:
        raise Refuse("the camera is in use or linked to the engine")
    if now["wedged"] != "0" or now["stage"] != "program":
        raise Refuse(f"engine state is {now['stage']}, wedged {now['wedged']}")


def watch(run, m, limit):
    end = time.monotonic() + limit
    while run.proc.poll() is None:
        select.select([run.log.fd], [], [], 0.25)
        if run.log.poll():
            raise Stop(f"unexpected kernel line: {run.log.bad[0]}")
        now = m.engine()
        if now["wedged"] != "0" or now["stage"] != "program":
            raise Stop(f"engine state is {now['stage']}, wedged {now['wedged']}")
        if m.read("sys/bus/platform/devices/580000000.isp/power/runtime_status") == "active":
            raise Stop("the camera was opened")
        if time.monotonic() > end:
            raise Stop(f"still running after {limit} s")
    if run.proc.returncode:
        raise Stop(f"the command ended with code {run.proc.returncode}")


def main():
    name, limit, command = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    m = Machine()
    run = Run(name, m, None, live.ROOT / "results" / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.json")
    run.rep["command"], code, note = command, 0, None
    try:
        ready(run, m)
        os.sync()
        run.save(doing="the command")
        run.proc = subprocess.Popen(command, stdin=subprocess.PIPE, start_new_session=True,
                                    env=os.environ | {"NEURAL_ENGINE_STRICT": "1", "NEURAL_ENGINE_OFF": "0"})
        watch(run, m, limit)
        run.jobs = m.engine()["jobs"]
        run.rep["park_s"] = round(run.parked("power-off after the end"), 2)
        run.rep["verdict"] = "PASS"
    except Refuse as e:
        run.rep["verdict"], note, code = "REFUSED", str(e), 2
    except (Stop, OSError, ValueError, KeyError, subprocess.SubprocessError, KeyboardInterrupt, SystemExit) as e:
        run.rep["verdict"], note, code = "STOPPED", f"{type(e).__name__}: {e}", 1
        if run.proc and run.proc.poll() is None:
            run.proc.terminate()        # at once: no further request may follow a surprise
    try:
        run.end()
    except Stuck as e:
        run.rep["verdict"], note, code = "STUCK", str(e), 3
    if code != 2:
        run.log.poll()
        after = run.rep["after"] = {"engine": m.engine(), "camera": m.camera(), "counters": m.counters()}
        run.rep["jobs"] = after["engine"]["jobs"] - run.rep["before"]["engine"]["jobs"]
        if code == 0 and (run.log.bad or after["camera"] != run.rep["before"]["camera"] or
                          after["counters"]["recoveries"] != run.rep["before"]["counters"]["recoveries"]):
            run.rep["verdict"], note, code = "STOPPED", f"late change: {run.log.bad[:1]} {after}", 1
    run.rep["reason"] = note
    run.save()
    print(f"supervisor: {run.rep['verdict']}{f' ({note})' if note else ''}, {run.rep.get('jobs', 0)} engine runs, "
          f"{len(run.log.lines)} ordinary kernel lines, {run.out}")
    return code


if __name__ == "__main__":
    sys.exit(main())
