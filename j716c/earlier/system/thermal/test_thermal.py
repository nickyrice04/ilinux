"""Replay the installed manager's code and each candidate on the same synthetic Mac.

A candidate passes only if every cycle has the same file opens in the same order, the same status
file bytes, limits, fan targets, log lines and wait, and the same ending. Listing a hwmon folder is
the only thing allowed to differ.
"""
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import world
from world import World

SOURCES = build.variants()
CANDIDATES = ("listing", "cache", "listing+raw", "cache+raw")
HOT = 99999999
F = "sys/devices/system/cpu/cpufreq/policy{}/scaling_{}_freq"


def replay(source, plan, cycles=30, **options):
    argv = options.pop("argv", ())
    w = World(source, others=4, **options)
    lowest = os.dup(0)
    os.close(lowest)
    try:
        w.request(2100000)
        plan(w)
        w.run(cycles, argv)
        cycles, final = w.result()
        return cycles, final, w.lists
    finally:
        w.close()
        after = os.dup(0)
        os.close(after)
        if after != lowest:
            raise AssertionError("a descriptor leaked")


def first_difference(a, b):
    for i, (x, y) in enumerate(zip(a[0], b[0])):
        if x != y:
            return i, {k: (x[k], y[k]) for k in x if x[k] != y[k]}
    if len(a[0]) != len(b[0]) or a[1] != b[1]:
        return "ending", a[1], b[1]
    return None


def at(w, seconds, action):
    w.events.append((1000.0 + seconds, action))
    w.events.sort(key=lambda e: e[0])


def die(value):
    return lambda w: w.die(value)


def smc(name, value):
    return lambda w: w.put(f"{w.smc}/{name}", value)


def mode(name, bits, on_smc=True):
    return lambda w: os.chmod(w.path(f"{w.smc}/{name}" if on_smc else name), bits)


def settings(**changes):
    return lambda w: w.put("etc/ilinux/thermal.json", json.dumps({**world.SETTINGS, **changes}))


# Plans. Times are seconds after the start.

def idle(w):
    pass


def modules_arrive(w):
    at(w, 7.5, World.add_cpufreq)
    at(w, 13.2, World.add_all_hwmon)


def heat(w):
    w.request(HOT)
    for i in range(60):
        at(w, 2 + i, die(min(111.5, 60 + 2.1 * i) if i < 32 else max(44, 111.5 - 6 * (i - 32))))


def sensor_faults(w):
    w.request(HOT)
    for start, bad in ((4, ""), (8, "nan\n"), (12, "-3000\n"), (15, "70000 \n")):
        at(w, start, die(bad))
        at(w, start + 1.5, die(50))
    at(w, 20, mode("temp7_input", 0))
    at(w, 33, mode("temp7_input", 0o600))


def fan_faults(w):
    for i, (name, bad) in enumerate((("fan1_input", ""), ("fan2_input", "x\n"), ("fan1_input", "-12\n"),
                                     ("fan2_input", "1408\n"), ("fan1_min", "0\n"), ("fan2_max", "junk\n"),
                                     ("fan1_max", "100\n"))):
        good = "1350\n" if "min" in name else "5777\n" if "max" in name else "0\n"
        at(w, 2 + 3 * i, smc(name, bad))
        at(w, 3.5 + 3 * i, smc(name, good))
    at(w, 24, mode("fan1_input", 0))
    at(w, 27, mode("fan1_input", 0o600))


def refused_fans(w):
    at(w, 3, die(95))
    at(w, 6, mode("fan2_target", 0o400))
    at(w, 8, die(104))
    at(w, 20, die(50))


def fan_releases(w):
    """The assist takes over three times and lets go for a cool die, a lost sensor and a bad range."""
    settings(fan_release_s=3, fan_fall_rpm_s=3000.0)(w)
    at(w, 2, die(96))
    at(w, 6, die(60))
    at(w, 16, die(101))
    at(w, 20, mode("temp7_input", 0))
    at(w, 26, mode("temp7_input", 0o600))
    at(w, 38, smc("fan2_max", "0\n"))
    at(w, 41, smc("fan2_max", "5777\n"))
    at(w, 44, die(50))


def reregister(w):
    """The same hwmon number comes back as a new device with different fans."""
    for start, fans in ((3, 0), (7, 3), (11, 1), (15, 2)):
        at(w, start, lambda w: w.drop_hwmon(10))
        at(w, start + (0.0 if fans == 3 else 1.5), lambda w, n=fans: w.add_smc(10, fans=n))
    at(w, 20, lambda w: w.drop_hwmon(10))
    at(w, 23, lambda w: w.add_smc(19))


def second_fan_device(w):
    extra = {"fan1_input": "900\n", "fan2_input": "910\n", "fan10_input": "920\n", "fan_input": "930\n"}
    at(w, 3, lambda w: w.add_hwmon(7, "other", extra))
    at(w, 6, lambda w: w.add_hwmon(21, "other", {"fan3_input": "940\n"}))
    at(w, 9, lambda w: w.drop_hwmon(7))
    at(w, 12, lambda w: w.drop_hwmon(1))


def slow_registration(w):
    """The class link appears cycles before the fan files, and power/ arrives last."""
    w.drop_hwmon(10)

    def begin(w):
        real = w.add_smc(10)
        w.held = {p.name: p.read_text() for p in real.glob("fan*")}
        for name in w.held:
            (real / name).unlink()
        (real / "power").rmdir()
        w.real = real

    def some(count):
        def action(w):
            for name in sorted(w.held)[:count]:
                (w.real / name).write_text(w.held[name])
        return action
    at(w, 4, begin)
    at(w, 9, some(3))
    at(w, 14, some(99))
    at(w, 18, lambda w: (w.real / "power").mkdir())


def odd_names(w):
    real = w.path(w.smc)
    for i, name in enumerate(("fan1_input~", "FAN3_input", "xfan1_input", ".fan1_input", "fan1_inputs", "fan_input",
                              "fan3_inputfan_input", "fan\n9_input")):
        (real / name).write_text(f"{100 + i}\n")
    os.symlink("nowhere", w.path("sys/class/hwmon/hwmon77"))
    w.put("sys/class/hwmon/hwmon78", "a file\n")
    w.path("sys/class/hwmon/hwmon").mkdir()
    w.put("sys/class/hwmon/hwmon/fan1_input", "77\n")
    w.path("sys/class/hwmon/other").mkdir()
    w.put("sys/class/hwmon/other/fan1_input", "78\n")


def closed_folder(w):
    at(w, 4, mode("sys/class/hwmon", 0, on_smc=False))
    at(w, 9, mode("sys/class/hwmon", 0o700, on_smc=False))


def settings_changes(w):
    w.request(HOT)
    path = "etc/ilinux/thermal.json"
    at(w, 3, settings(die_low_c=40.0, die_high_c=41.0))
    at(w, 7, lambda w: w.put(path, "{broken"))
    at(w, 9, lambda w: w.put(path, "[1, 2]"))
    at(w, 11, lambda w: w.path(path).write_bytes(b'{"safe_mhz": 1500, "fan_assist": 1, "odd": 2}\r\n'))
    at(w, 13, settings(fan_engage_c=30.0, fan_setpoint_c=35.0))
    at(w, 17, settings(fan_assist=False))
    at(w, 20, lambda w: w.path(path).unlink())
    at(w, 23, settings(raise_after_s=1))


def requests(w):
    at(w, 2.4, lambda w: w.request(2964000, owner="from"))
    at(w, 5.3, lambda w: w.request(2100000))
    at(w, 7.1, lambda w: w.request(3696000, owner="pending", light=0.2))
    for i in range(12):
        at(w, 7.2 + i * 0.1, lambda w: w.request(3696000, owner="pending", light=0.3))
    at(w, 9.5, lambda w: w.request(2100000))
    at(w, 11, lambda w: w.put("run/ilinux-cpu/request", "junk\n"))
    at(w, 13, lambda w: w.path("run/ilinux-cpu/request").write_bytes(b"\xff\xfe"))
    at(w, 15, lambda w: w.path("run/ilinux-cpu/request").unlink())
    at(w, 18, lambda w: w.request(HOT))
    at(w, 21, lambda w: w.put("var/lib/eyelinux-response/active", "0"))
    at(w, 23.5, lambda w: w.request(2652000, owner="from"))


def outside_limits(w):
    """Something else raises the limits. The next cycle must put them back."""
    for i, policy in enumerate((0, 6, 12, 0)):
        at(w, 2.5 + 3 * i, lambda w, p=policy: w.put(F.format(p, "max"), "4380000\n"))
    at(w, 16, lambda w: w.put(F.format(12, "max"), ""))
    at(w, 18, mode(F.format(6, "max"), 0o400, on_smc=False))
    at(w, 20, lambda w: w.request(HOT))
    at(w, 24, mode(F.format(6, "max"), 0o600, on_smc=False))


def bad_sensor_bytes(w):
    at(w, 5, lambda w: w.path(w.smc + "/temp7_input").write_bytes(b"\xff\xfe\n"))


def status_blocked(w):
    at(w, 5, die(97))
    at(w, 8, mode("run/ilinux-cpu", 0o500, on_smc=False))
    at(w, 8, lambda w: w.path("run/ilinux-cpu/thermal.tmp").unlink(missing_ok=True))


def clock_steps_back(w):
    at(w, 4, lambda w: setattr(w.clock, "offset", w.clock.offset - 7200))


PLANS = {f.__name__: (f, n) for f, n in (
    (idle, 12), (heat, 110), (sensor_faults, 45), (fan_faults, 32), (refused_fans, 26), (fan_releases, 60), (reregister, 32),
    (second_fan_device, 16), (slow_registration, 26), (odd_names, 8), (closed_folder, 14),
    (settings_changes, 28), (requests, 60), (outside_limits, 28), (bad_sensor_bytes, 10),
    (status_blocked, 14), (clock_steps_back, 10))}


def compare(name, plan, cycles, **options):
    """None when the candidate matches the original on this plan."""
    a = replay(SOURCES["base"], plan, cycles, **options)
    b = replay(SOURCES.get(name, name), plan, cycles, **options)
    return first_difference(a, b), a, b


def fuzz(seed):
    """A random plan. Device changes land between cycles, everything else anywhere."""
    def plan(w):
        r = random.Random(seed)
        temperature = [r.uniform(40, 100)]
        w.request(r.choice((2100000, HOT)))

        def existing(name, values):  # sysfs never adds a file to a registered device
            return lambda w: w.path(f"{w.smc}/{name}").exists() and smc(name, r.choice(values))(w)

        def step(w):
            temperature[0] = min(113, max(35, temperature[0] + r.gauss(0, 9)))
            w.die(temperature[0])
        menu = [step, step, step, step, die(""), die("junk"), mode("temp7_input", 0), mode("temp7_input", 0o600),
                lambda w: existing(f"fan{r.randint(1, 2)}_input", ("0\n", "1500\n", "", "x\n"))(w),
                lambda w: existing(f"fan{r.randint(1, 2)}_{r.choice(('min', 'max'))}", ("1350\n", "5777\n", ""))(w),
                mode("fan1_target", 0o400), mode("fan1_target", 0o600), mode("fan2_input", 0), mode("fan2_input", 0o600),
                settings(), settings(die_low_c=60.0, die_high_c=70.0), settings(fan_assist=False),
                lambda w: w.request(r.choice((2100000, 2304000, 2964000, HOT)), owner=r.choice(("from", None))),
                lambda w: w.request(3696000, owner="pending", light=r.uniform(0, 3)),
                lambda w: w.put(F.format(r.choice((0, 6, 12)), "max"), "4044000\n")]

        def safely(action):
            def call(w):
                try:
                    action(w)
                except OSError:
                    pass  # the device is gone or the file is closed at this moment
            return call
        for _ in range(26):
            at(w, r.uniform(0, 24), safely(r.choice(menu)))
        for _ in range(12):
            w.hits.append([r.randint(20, 500), safely(r.choice(menu))])
        for _ in range(r.randint(0, 3)):
            t = r.uniform(3, 20)
            at(w, t, lambda w: w.drop_hwmon(10))
            at(w, t + r.choice((0, 1.3, 6)), safely(lambda w, n=r.randint(0, 3): w.path(w.smc).is_symlink() or w.add_smc(10, n)))
    return plan


class Equivalence(unittest.TestCase):
    def test_plans(self):
        for name in CANDIDATES:
            for title, (plan, cycles) in PLANS.items():
                options = {"cpufreq": False, "hwmon": False} if plan is modules_arrive else {}
                with self.subTest(candidate=name, plan=title):
                    difference, a, _ = compare(name, plan, cycles, work=0.008, **options)
                    self.assertIsNone(difference)
        for name in CANDIDATES:
            self.assertIsNone(compare(name, modules_arrive, 26, cpufreq=False, hwmon=False)[0])

    def test_plans_reach_the_protections(self):
        """The plans really exercise throttling, fan control, sensor loss and early wakes."""
        seen, ends, waits = set(), set(), set()
        for title, (plan, cycles) in PLANS.items():
            a = replay(SOURCES["base"], plan, cycles, work=0.008)
            for cycle in a[0]:
                if isinstance(cycle["state"], bytes):
                    seen |= set(json.loads(cycle["state"])["events"])
                waits |= set(cycle["waits"])
            ends.add(a[1]["end"][0])
        self.assertLessEqual({"up", "down", "hard", "sensor-lost", "fan-engage", "fan-release", "fan-release-sensor",
                              "fan-release-config", "fan-unavailable", "fan-release-range"}, seen)
        self.assertLessEqual({"stopped", "UnicodeDecodeError", "PermissionError"}, ends)
        self.assertTrue(any(0.05 < x < 0.11 for x in waits), "no early wake")

    def test_random_plans(self):
        for seed in range(100):
            plan = fuzz(seed)
            a = replay(SOURCES["base"], plan, 28, work=0.008)
            for name in ("listing", "cache", "cache+raw"):
                with self.subTest(candidate=name, seed=seed):
                    self.assertIsNone(first_difference(a, replay(SOURCES[name], plan, 28, work=0.008)))

    def test_stop_anywhere(self):
        """A stop signal at any file open leaves the same limits, fans and log."""
        def stop(_):
            raise SystemExit(0)

        def plan(n):
            def run(w):
                w.request(HOT)
                w.die(97)
                w.hits.append([n, stop])
            return run
        opens = sum(len(c["opens"]) for c in replay(SOURCES["base"], lambda w: (w.request(HOT), w.die(97)), 3)[0])
        self.assertGreater(opens, 80)
        for n in range(1, opens + 1, 2):
            for name in ("cache", "cache+raw"):
                with self.subTest(candidate=name, open=n):
                    difference, a, _ = compare(name, plan(n), 3)
                    self.assertIsNone(difference)
                    self.assertEqual(a[1]["end"][0], "SystemExit")

    def test_restore_command(self):
        for name in CANDIDATES:
            difference, a, _ = compare(name, lambda w: w.put(w.smc + "/fan1_target", "3000\n"), 1, argv=("--restore-safe",))
            self.assertIsNone(difference)
            self.assertEqual(a[1]["end"], ("returned", 0))

    def test_device_change_inside_a_cycle(self):
        """Adding or removing a device mid-cycle may shift only that cycle's fan report."""
        shifted = late = 0
        def replace(w):
            w.drop_hwmon(11)
            w.add_hwmon(11, "other", {"fan1_input": "801\n", "fan2_input": "802\n"})
        actions = (lambda w: w.drop_hwmon(10), replace,
                   lambda w: w.add_hwmon(9, "other", {"fan1_input": "900\n"}))
        for action in actions:
            for n in range(1, 110):
                def plan(w):
                    w.add_hwmon(11, "other", {"fan1_input": "800\n"})
                    w.hits.append([n, action])
                _, a, b = compare("cache", plan, 5, temps=8)
                late += len(a[0][0]["opens"]) < n
                for i, (x, y) in enumerate(zip(a[0], b[0])):
                    if x == y:
                        continue
                    shifted += 1
                    old, new = json.loads(x["state"]), json.loads(y["state"])
                    old.pop("fans_rpm"), new.pop("fans_rpm")
                    self.assertEqual(old, new)
                    self.assertEqual((x["hardware"], x["log"], x["waits"]), (y["hardware"], y["log"], y["waits"]))
                    self.assertEqual(a[0][i + 1:], b[0][i + 1:])
        self.assertGreater(late, 100)  # most changes land after the first cycle, once paths are kept
        self.assertGreater(shifted, 0)
        print(f"\ncycles whose fan report shifted: {shifted} of {len(actions) * 109} mid-cycle changes")


class Work(unittest.TestCase):
    def test_every_read_is_kept(self):
        """An idle cycle reads the same 22 files. Only folder listings go away."""
        a = replay(SOURCES["base"], idle, 12)
        for name, expected in (("listing", 6), ("cache", 1), ("cache+raw", 1)):
            b = replay(SOURCES[name], idle, 12)
            self.assertEqual([c["opens"] for c in a[0]], [c["opens"] for c in b[0]])
            tail = len(b[2])
            longer = replay(SOURCES[name], idle, 22)
            self.assertEqual(len(longer[2]) - tail, 10 * expected)
        reads = [p for p, kind in a[0][-1]["opens"] if kind == "read"]
        self.assertEqual(len(reads), 22)
        self.assertEqual(sum("fan" in p for p in reads), 8)


def mutant(*swaps, start="cache"):
    text = SOURCES[start]
    for old, new in swaps:
        text = build.swap(text, old, new)
    return text


MUTANTS = {
    "keeps fan paths for ever": mutant(("if not key or key != self.key:", "if not self.paths:")),
    "trusts a half-registered device": mutant(("self.key = key if whole else None", "self.key = key")),
    "ignores a device's identity": mutant(("(e.name, e.inode())", "(e.name, 0)")),
    "reports the assist's fan readings": mutant(
        ("        actual = [number(", "        actual = self.actual = [number("),
        ('"fans_rpm": fans()', '"fans_rpm": getattr(assist, "actual", [])')),
    "skips the limit check when idle": mutant(
        ("        if paths:\n            apply(paths, cap)", "        if paths and event:\n            apply(paths, cap)")),
    "publishes only changes": mutant(
        ('        tmp = STATE.with_suffix(".tmp")\n        tmp.write_text(json.dumps(state) + "\\n")\n        tmp.replace(STATE)\n',
         '        if t != globals().get("ey_last"):\n            tmp = STATE.with_suffix(".tmp")\n'
         '            tmp.write_text(json.dumps(state) + "\\n")\n            tmp.replace(STATE)\n        globals()["ey_last"] = t\n')),
    "reads settings once": mutant(("        cfg = config()\n        safe_khz", "        safe_khz")),
    "short read": mutant(("while part := os.read(fd, 65536):\n                data += part", "data = os.read(fd, 4)"), start="cache+raw"),
    "keeps the sensor open": mutant(
        ("            raw = read(sensor)", "            ey_fd = globals().setdefault('ey_fd', None) or os.open(sensor, 0)\n"
         "            globals()['ey_fd'] = ey_fd\n            raw = os.pread(ey_fd, 99, 0).decode().strip()")),
    "numeric device order": mutant(('return sorted(n for n in os.listdir', 'return sorted((n for n in os.listdir'),
                                   ('n.endswith(end))\n', 'n.endswith(end)), key=lambda n: (len(n), n))\n'), start="listing"),
    "matches other fan files": mutant(('"fan", "_input"):', '"fan"):'), start="listing"),
}


class Sensitivity(unittest.TestCase):
    def test_wrong_versions_fail(self):
        for title, source in MUTANTS.items():
            with self.subTest(mutant=title):
                caught = []
                for name, (plan, cycles) in PLANS.items():
                    try:
                        if compare(source, plan, min(cycles, 45), work=0.008)[0] is not None:
                            caught.append(name)
                    except AssertionError as error:
                        caught.append(f"{name} ({error})")
                    if caught:
                        break
                self.assertTrue(caught, "not detected")


class Patches(unittest.TestCase):
    def test_patches_apply(self):
        for name, path in build.FILES.items():
            with tempfile.TemporaryDirectory(prefix="scratch-", dir=world.HERE) as folder:
                copy = Path(folder) / "manager.py"
                copy.write_text(SOURCES["base"])
                subprocess.run(["patch", "--quiet", "--fuzz=0", str(copy), str(path)], check=True)
                self.assertEqual(copy.read_text(), SOURCES[name])


if __name__ == "__main__":
    if "Patches" in sys.argv[1:]:
        unittest.main(argv=[sys.argv[0], "Patches"])  # starts patch(1), so it runs without the guard
    del Patches
    world.guard()
    unittest.main(verbosity=2)
