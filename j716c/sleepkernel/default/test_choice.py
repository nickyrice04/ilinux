#!/usr/bin/python3 -IB
"""Every way a start can go, on copies of the real boot files, with the loader's rules (ktrial.aura). Writes only below work/."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE)); import choice as C
from ktrial import bundle as B, fixture as F, engine as E, system as S, bootchain as bc
PLAN = json.loads((HERE.parent / "kt/plans/4f5632d51068-guarded-sep.json").read_text()); W = HERE / "work"; NEW, OLD = PLAN["release"], PLAN["base"]["release"]


class Pretend(C.World):
    def __init__(self, desktop=8, login=None, stop=None, end=3000): self.t, self.at, self.login, self.halt, self.end, self.kept, self.told = 3.0, desktop, login, stop, end, None, []
    @property
    def stop(self): return self.halt is not None and self.t >= self.halt or self.t >= self.end
    def uptime(self): return self.t
    def sleep(self, s): self.t += s
    def desktop(self): return self.at is not None and self.t >= self.at
    def someone(self): return self.desktop() or self.login is not None and self.t >= self.login
    def keep(self): self.kept = self.t
    def tell(self, a, b): self.told.append(a)


class Starts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        W.mkdir(exist_ok=True); cls.base = Path(tempfile.mkdtemp(dir=W)); b = B.load(HERE.parent / "kt/bundles/eye100e", PLAN["bundle"]["bundle_json_sha256"]); facts = F.make_world(cls.base / "a", "real")
        E.Engine(S.sandbox(cls.base / "a"), PLAN, b).install(); s = S.sandbox(cls.base / "a"); (cls.base / "a/efi" / bc.MARKER).write_bytes(PLAN["marker"]["spent"].encode()); cls.known = F.known_kernels(facts["record"], b)
    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.base)
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(dir=self.base)) / "s"; subprocess.run(["cp", "-a", "--reflink=auto", self.base / "a", self.d], check=True); self.sys = S.sandbox(self.d); self.efi = self.d / "efi"
        self.c = C.Choice(self.sys, PLAN, self.d / "state"); C.say = lambda t: self.said.append(t); self.said = []
    def tearDown(self): shutil.rmtree(self.d.parent)
    def power(self): F.power_on(self.sys, self.known); return self.sys.probe.uname()
    def service(self, **k): w = Pretend(**k); self.code = C.start(self.c, w); return w
    def new(self): self.c.arm(); self.c.put("fails", "0"); self.c.put("want", "new")
    def running_new(self): self.new(); self.assertEqual(self.power(), NEW)

    def test_stays_new_over_many_starts(self):
        self.running_new()
        for _ in range(4): self.assertEqual(self.c.next(), "old"); w = self.service(); self.assertGreaterEqual(w.kept, 200); self.assertEqual(self.c.next(), "new"); self.assertEqual(self.power(), NEW)
    def test_nothing_before_the_start_has_lasted(self):
        self.running_new(); w = self.service(stop=20); self.assertIsNone(w.kept); self.assertEqual(self.c.next(), "old")
    def test_one_bad_start_then_good(self):
        self.running_new(); self.assertEqual(self.power(), OLD); w = self.service(); self.assertEqual(w.told, ["The old kernel is running this time"]); self.assertEqual(self.c.fails(), 1); self.service(); self.assertEqual(self.c.fails(), 1)
        self.assertEqual(self.power(), NEW); self.service(); self.assertEqual(self.c.fails(), 0); self.assertEqual(self.power(), NEW)
    def test_two_bad_starts_stay_old(self):
        self.running_new(); self.assertEqual(self.power(), OLD); self.service(); self.assertEqual(self.power(), NEW); self.assertEqual(self.power(), OLD); w = self.service()
        self.assertEqual(w.told, ["The old kernel stays for now"]); self.assertEqual(self.c.get("want"), "old")
        for _ in range(3): self.assertEqual(self.power(), OLD); self.assertEqual(self.service().told, [])
        self.new(); self.assertEqual(self.c.fails(), 0); self.assertEqual(self.power(), NEW)
    def test_quick_restart(self):
        self.running_new(); w = self.service(stop=60); self.assertIsNone(w.kept); self.assertEqual(self.c.next(), "new"); self.assertEqual(self.power(), NEW)
    def test_dark_start_is_left_to_the_watchdog(self):
        self.running_new(); w = self.service(desktop=None, end=1200); self.assertIsNone(w.kept); self.assertEqual(self.c.next(), "old"); self.assertEqual(self.power(), OLD)
    def test_login_without_desktop_is_not_thrown_out(self):
        self.running_new(); w = self.service(desktop=None, login=300, end=1500); self.assertGreaterEqual(w.kept, 300); self.assertEqual(self.c.next(), "old")
    def test_late_desktop(self):
        self.running_new(); w = self.service(desktop=400); self.assertGreaterEqual(w.kept, 400); self.assertEqual(self.c.next(), "new")
    def test_choose_old(self):
        self.running_new(); self.service(); C.choose(self.c, "old"); self.assertEqual(self.c.next(), "old"); self.service(); self.assertEqual(self.c.next(), "old")
        for _ in range(2): self.assertEqual(self.power(), OLD); self.assertEqual(self.service().told, []); self.assertEqual(self.c.next(), "old")
        C.choose(self.c, "new"); self.assertEqual(self.power(), NEW)
    def test_damaged_new_kernel(self):
        for path in PLAN["efi"]["payload"]:
            self.tearDown(); self.setUp(); self.running_new(); f = self.efi / path; f.write_bytes(f.read_bytes()[:-1]); w = self.service(); self.assertEqual(self.code, 1); self.assertEqual(w.told, ["The next start uses the old kernel"]); self.assertEqual(self.c.next(), "old")
    def test_new_drivers_gone(self):
        self.running_new(); (self.d / "root/usr/lib/modules" / NEW / "modules.dep").unlink(); self.service(); self.assertEqual(self.c.next(), "old"); self.assertIn("drivers", self.said[-1])
    def test_damaged_old_kernel_still_starts_the_new_one(self):
        self.running_new(); (self.efi / "aurora/v10/Image.gz").write_bytes(b"x"); w = self.service(); self.assertEqual(w.told, ["The old kernel is damaged"]); self.assertEqual(self.c.next(), "new"); self.assertEqual(C.status(self.c), 1)
    def test_foreign_marker_is_never_written(self):
        for data in (b"spent\naurora/other.bin\n", b"armed\naurora/other.bin\n", b"", None):
            m = self.efi / bc.MARKER; m.unlink(missing_ok=True); data is None or m.write_bytes(data)
            with self.assertRaises(C.Refused): self.new()
            with self.assertRaises(C.Refused): self.c.flip("armed")
            self.assertEqual(m.read_bytes() if m.exists() else None, data)
    def test_taken_back_when_the_partition_reads_wrong(self):
        self.running_new(); real = self.c.look
        def wrong(state): raise C.Refused("raw partition: x")
        self.c.look = wrong; self.service(); self.assertEqual(self.code, 1); self.c.look = real; self.assertEqual(self.c.next(), "old")
    def test_file_keeps_its_place_and_size(self):
        m = self.efi / bc.MARKER; a = m.stat(); self.new(); b = m.stat(); self.assertEqual((a.st_ino, a.st_size), (b.st_ino, b.st_size)); self.assertEqual(sorted(p.name for p in self.efi.iterdir()), sorted(p.name for p in (self.base / "a/efi").iterdir()))
    def test_not_the_planned_start(self):
        self.running_new(); s = self.sys.probe.state(); s["measurements"]["esp-kernel"] = "0" * 64; self.sys.probe.save(s); self.service(); self.assertEqual(self.c.next(), "old")
    def test_ktrial_still_understands_it(self):
        self.new(); b = B.load(HERE.parent / "kt/bundles/eye100e"); self.assertEqual(E.Engine(self.sys, PLAN, b).assess().state, "armed"); self.c.disarm(); self.assertIn(E.Engine(self.sys, PLAN, b).assess().state, ("staged", "consumed"))


if __name__ == "__main__": unittest.main(verbosity=1)
