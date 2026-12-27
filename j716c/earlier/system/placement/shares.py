#!/usr/bin/python3 -IBS
# SPDX-License-Identifier: MIT
"""CPU share of foreground threads against a build, from this kernel's weight arithmetic.

Follows calc_concur_shares(), __calc_smp_shares() and __calc_prop_weight() in
kernel/sched/fair.c at 84734bd09c79 for threads that never sleep. It gives the
share of a CPU that two groups split while they are on it. It does not model
wakeups, migration, clocks, caches or energy, and it predicts no elapsed time.
"""
import json
import sys

NICE = [88761, 71755, 56483, 46273, 36291, 29154, 23254, 18705, 14949, 11916,
        9548, 7620, 6100, 4904, 3906, 3121, 2501, 1991, 1586, 1277,
        1024, 820, 655, 526, 423, 335, 272, 215, 172, 137,
        110, 87, 70, 56, 45, 36, 29, 23, 18, 15]
CPUS = 18
CAPACITY = [754] * 12 + [1024] * 6
MANAGER = "user.slice/user-1000.slice/user@1000.service"
# Live cpu.weight values read on 22 December. Only app.slice passes the CPU
# controller to its children, so other slices are one group each.
WEIGHT = {"background.slice": 30, "app.slice/helper.scope": 25}
# Busy CPUs per cluster in the 12-job builds free to use every CPU: 2.6, 2.6, 5.5.
SPREAD = [0, 1, 2, 6, 7, 8, 12, 13, 14, 15, 16, 17]
LOW = list(range(12))
FOREGROUND = {"browser": "app.slice/browser.scope", "compositor": "session.slice",
              "same terminal": "orca.slice"}
POLICY = {
    # name: (build group, nice, CPUs, weight overrides)
    "ordinary": ("orca.slice", 0, SPREAD, {}),
    "nice 10 only": ("orca.slice", 10, SPREAD, {}),
    "eyelinux-build now": ("orca.slice", 10, LOW, {}),
    "eyelinux-background now": ("app.slice/helper.scope", 10, SPREAD, {}),
    "candidate": ("background.slice", 10, LOW, {}),
    "candidate --all-cpus": ("background.slice", 10, SPREAD, {}),
    "candidate, slice weight 10": ("background.slice", 10, LOW, {"background.slice": 10}),
}


def hierarchy(group):
    parts = (MANAGER + "/" + group).split("/")
    return ["/".join(parts[:n]) for n in range(len(parts), 0, -1)]


def split(threads, mode="concur", weights=WEIGHT):
    """threads: (label, group, cpu, nice). Returns {label: [share of its CPU, ...]}."""
    chains = [hierarchy(group) for _, group, _, _ in threads]
    count, queue, entity = {}, {}, {}
    for chain in chains:
        for group in chain:
            count[group] = count.get(group, 0) + 1
    for (_, _, cpu, nice), chain in zip(threads, chains):
        queue[chain[0], cpu] = queue.get((chain[0], cpu), 0) + NICE[nice + 20]
    for group in sorted(count, key=lambda name: -name.count("/")):
        loads = {cpu: load for (name, cpu), load in queue.items() if name == group}
        weight = weights.get(group.removeprefix(MANAGER + "/"), 100)
        pool = round(weight * 1024 / 100) * (min(count[group], CPUS) if mode == "concur" else 1)
        parent = group.rpartition("/")[0]
        for cpu, load in loads.items():
            entity[group, cpu] = min(max(pool * load / sum(loads.values()), 2), pool)
            if parent:
                queue[parent, cpu] = queue.get((parent, cpu), 0) + entity[group, cpu]
    flat = []
    for (label, _, cpu, nice), chain in zip(threads, chains):
        value = NICE[nice + 20] / queue[chain[0], cpu]
        for group in chain:
            parent = group.rpartition("/")[0]
            value *= entity[group, cpu] / (queue[parent, cpu] if parent else 1024)
        flat.append((label, cpu, value))
    total = {}
    for _, cpu, value in flat:
        total[cpu] = total.get(cpu, 0) + value
    result = {}
    for label, cpu, value in flat:
        result.setdefault(label, []).append(value / total[cpu])
    return result


def compare(mode="concur"):
    table = {}
    for name, (group, nice, cpus, extra) in POLICY.items():
        row = {}
        for where, home in FOREGROUND.items():
            build = [("build", group, cpu, nice) for cpu in cpus]
            # One foreground thread that landed on a CPU the build is using.
            one = split(build + [("fg", home, cpus[0], 0)], mode, WEIGHT | extra)["fg"][0]
            # One foreground thread per CPU. No placement choice is left to guess.
            wide = split(build + [("fg", home, cpu, 0) for cpu in range(CPUS)], mode, WEIGHT | extra)["fg"]
            row[where] = dict(shared_cpu=round(100 * one, 1), all_cpus=round(
                100 * sum(s * c for s, c in zip(wide, CAPACITY)) / sum(CAPACITY), 1))
        table[name] = row
    return table


if __name__ == "__main__":
    json.dump({mode: compare(mode) for mode in ("concur", "smp")}, sys.stdout, indent=1)
    print()
