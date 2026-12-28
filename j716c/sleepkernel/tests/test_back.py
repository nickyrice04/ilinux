"""back.py on the tool's own words, taken from a pretend boot partition in every stage of a trial."""
import contextlib, io, sys, unittest
from pathlib import Path
N = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(N), str(N / "kt"), str(N / "kt/tests")]
import back, test_ktrial as T
from ktrial import cli


class Back(unittest.TestCase):
    def setUp(self):
        self.w = T.World(self, policy="guarded-sep", **T.BUILD100); self.base = self.w.plan["base"]["measurements"]
    def words(self):
        a = self.w.eng.assess(); good = ["raw ESP: this plan's paths are consistent", "raw ESP: one aura-try", "raw ESP: default Stage 2 unchanged", "raw ESP: aurora/stage2-eye100.bin"]
        with contextlib.redirect_stdout(io.StringIO()) as o: cli.print_checks([T.E.Check(n, True, "") for n in good])
        return "\n".join(a.lines()), f"FAT32, 4096-byte clusters, partition at byte 1; state {a.state}\n" + o.getvalue()
    def ask(self, words=None, release="7.3.0-1-58-ARCH", measured="same", boot="bbbbbbbb-1", visits=("aaaaaaaa-100.txt",)):
        s, r = words or self.words(); return back.judge(self.w.plan, s, r, release, self.base if measured == "same" else measured, boot, list(visits))
    def used(self): self.w.eng.install(); self.w.eng.arm(); self.w.boot(); self.w.boot()
    def test_real_return(self): self.used(); self.assertEqual(self.ask(), ([], []))
    def test_every_other_stage_is_refused(self):
        self.assertTrue(self.ask()[0]); self.w.eng.install(); self.assertTrue(self.ask()[0]); self.w.eng.arm(); wrong = self.ask()[0]; self.assertIn("status: state is armed, expected consumed", wrong)
        self.w.boot(); self.assertTrue(self.ask()[0])
    def test_other_facts(self):
        self.used(); self.assertTrue(self.ask(release="7.3.0-1-100-ARCH")[0]); self.assertTrue(self.ask(measured=dict(self.base, **{"esp-kernel": "0" * 64}))[0]); self.assertTrue(self.ask(boot="aaaaaaaa-1")[0])
        self.assertEqual(len(self.ask(measured={})[1]), 1); self.assertEqual(len(self.ask(visits=())[1]), 1); self.assertTrue(self.ask(words=("", ""))[1])
        s, r = self.words(); self.assertTrue(self.ask(words=(s, r.replace("OK", "BLOCK", 1)))[0]); self.assertTrue(self.ask(words=(s, r.replace("OK", "WARN", 1)))[0]); self.assertTrue(self.ask(words=(s + "\nproblem: x", r))[0])


if __name__ == "__main__": unittest.main()
