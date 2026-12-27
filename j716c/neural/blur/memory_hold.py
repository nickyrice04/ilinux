# SPDX-License-Identifier: MIT
"""How often does the kernel's performance controller hold memory (dcs) and the chip's interconnect (soc) up, and does it say
that engine work is the reason? Reads its status file 20 times a second as root; changes nothing."""
import collections
import json
import re
import subprocess
import sys
import threading
import time

import arms
import pictures

STATUS = "/sys/kernel/debug/286806000.power-management:performance-controller@1/status"
seen, where = [], {"now": None}
reader = subprocess.Popen(["sudo", "-n", "timeout", "40", "sh", "-c", f"while :; do head -n 4 '{STATUS}'; sleep 0.045; done"],
                          stdout=subprocess.PIPE, text=True)


def follow():
    for line in reader.stdout:
        m = re.match(r"last_vote: (\S+) reason_bits (\S+)", line)
        if m:
            seen.append((where["now"], int(m[1], 16), int(m[2], 16)))


threading.Thread(target=follow, daemon=True).start()
xs = list(pictures.everything().values())
made = {"rest": arms.Rest(), "engine": arms.Engine(), "cpu": arms.Ncnn(False)}
out = {}
for name, rate in (("rest", 30), ("engine", 5), ("engine", 30), ("cpu", 30), ("rest", 30)):
    begin, n = time.perf_counter(), 0
    where["now"] = None
    while (now := time.perf_counter() - begin) < 6:
        if now > 1:
            where["now"] = f"{name} {rate}/s"
        made[name].run(xs[n % 24])
        n += 1
        time.sleep(max(0, begin + n / rate - time.perf_counter()))
    where["now"] = None
    if name == "engine":
        made[name].check()
made["engine"].m.close()
reader.kill()
for key in dict.fromkeys(k for k, *_ in seen if k):
    mine = [(v, r) for k, v, r in seen if k == key]
    out[key] = {"samples": len(mine), "memory state": collections.Counter(v >> 0 & 0xF for v, _ in mine),
                "low byte / all": collections.Counter(hex(v) for v, _ in mine).most_common(4),
                "engine named as reason": round(sum(bool(r & 32) for _, r in mine) / len(mine), 2),
                "held after work": round(sum(bool(r & 16) for _, r in mine) / len(mine), 2)}
    print(key, out[key])
json.dump(out, open(sys.argv[1], "w"), indent=1)
