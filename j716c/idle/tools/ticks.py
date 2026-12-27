#!/usr/bin/env python3
"""Read-only: how often idle entry keeps the 1000 Hz tick (menu governor), per CPU.
cpuidle 'usage' counts every idle entry. timer_list 'idle_calls' counts only entries
where the tick was asked to stop. The difference kept the tick. Needs sudo to read timer_list."""
import glob, re, subprocess, sys, time
S = int(sys.argv[1]) if len(sys.argv) > 1 else 60
def snap():
    t = subprocess.run(["sudo", "-n", "cat", "/proc/timer_list"], capture_output=True, text=True).stdout
    calls = {int(c): int(n) for c, n in re.findall(r"^cpu: (\d+)\n.*?\.idle_calls\s+: (\d+)", t, re.M | re.S)}
    use = {c: sum(int(open(f).read()) for f in glob.glob(f"/sys/devices/system/cpu/cpu{c}/cpuidle/state*/usage")) for c in calls}
    tm = [int(x) for x in next(l for l in open("/proc/interrupts") if "arch_timer" in l).split()[1:19]]
    return calls, use, tm
a = snap(); t = time.monotonic(); time.sleep(S); b = snap(); d = time.monotonic() - t
tot = [0, 0, 0]
for c in sorted(a[0]):
    u, k, i = b[1][c] - a[1][c], b[0][c] - a[0][c], b[2][c] - a[2][c]
    tot = [tot[0] + u, tot[1] + k, tot[2] + i]
    print(f"cpu{c:<2} idle entries/s {u/d:7.1f}  tick stopped {k/d:7.1f}  kept {100*(1-k/max(u,1)):5.1f}%  timer irq/s {i/d:7.1f}")
print(f"all   idle entries/s {tot[0]/d:7.1f}  tick stopped {tot[1]/d:7.1f}  kept {100*(1-tot[1]/tot[0]):5.1f}% = {(tot[0]-tot[1])/d:.0f}/s  timer irq/s {tot[2]/d:.1f}")
