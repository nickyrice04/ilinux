"""The two changes to ktrial, tested in the sandbox: python3 -I -B test_change.py inside ktrial/sandbox.sh (from summit/kernel)."""
import json, sys, unittest
from pathlib import Path
K = Path("/home/omarchy/Projects/eyelinux/summit/kernel"); sys.path.insert(0, str(K))
from ktrial import bootchain as bc, payload as P
from ktrial.common import Refused
import shutil, tempfile
TREE = K.parent / "clk79/qualified/usr/lib/modules/7.3.0-1-79-clk1-ARCH"
PROV = json.loads((K.parent / "clk79/qualified/local.json").read_text())
SEP = {"module_blacklist=apple_sep", "systemd.mask=aurora-sep-host-state-repair.service", "systemd.mask=ilinux-touchid-load.service", "systemd.mask=aurora-touchid-boot.service"}


class Change(unittest.TestCase):
    def words(self, policy):
        default = P.read_pinned(P.DEFAULT_STAGE2, P.record()["stage2_files"][P.record()["committed"]])
        return bc.parse_stage2(bc.derive_trial(default, "aurora/eye79", policy)).bootargs, bc.parse_stage2(default).bootargs
    def test_policy_differs_from_guarded_only_by_touch_id(self):
        new, base = self.words("guarded-sep"); old, _ = self.words("guarded")
        self.assertEqual(set(old) - set(new), SEP); self.assertEqual(set(new) - set(old), set())
        self.assertIn("panic=10", new); self.assertIn("watchdog.open_timeout=900", new); self.assertNotIn("panic=0", new)
        self.assertEqual(set(new) - set(base), {"panic=10", "watchdog.open_timeout=900", "systemd.crash_action=reboot", "systemd.mask=eyelinux-cpu.service"})
    def test_clk1_is_accepted_and_never_plain(self): self.assertEqual(P.local_options(TREE, PROV), (True, ("guarded", "guarded-sep")))
    def test_other_patch_or_base_is_refused(self):
        for bad in (dict(PROV, patches=[dict(PROV["patches"][0], sha256="0" * 64)]), dict(PROV, patches=PROV["patches"] * 2), dict(PROV, patches=[]), dict(PROV, base_package_sha256="0" * 64)):
            with self.assertRaises(Refused): P.local_options(TREE, bad)
    def test_changed_board_or_config_is_refused(self):
        for name in ("dtbs/t6050-j716c.dtb", "config"):
            with tempfile.TemporaryDirectory(dir=K / "rehearsal/tmp") as td:
                t = Path(td) / TREE.name; (t / "dtbs").mkdir(parents=True)
                for f in ("dtbs/t6050-j716c.dtb", "config", "vmlinuz"): shutil.copyfile(TREE / f, t / f)
                self.assertTrue(P.local_options(t, PROV)[0])
                with open(t / name, "ab") as f: f.write(b"x")
                with self.assertRaises(Refused): P.local_options(t, PROV)
    def test_others_unchanged(self):
        with tempfile.TemporaryDirectory(dir=K / "rehearsal/tmp") as td:
            self.assertEqual(P.local_options(Path(td) / "7.3.0-1-79-dart1-ARCH", PROV), (False, ("plain", "guarded")))
        self.assertEqual(P.package_options("7.3.0-1-71-ARCH", "x"), (False, ("plain", "guarded")))
        self.assertEqual(P.package_options("7.3.0-1-84-ARCH", P.CLKREQ_PACKAGES["7.3.0-1-84-ARCH"]), (True, ("guarded-legacy",)))
        self.assertEqual(P.package_options("7.3.0-1-79-ARCH", "x"), (False, ("plain", "guarded", "guarded-sep")))


if __name__ == "__main__": unittest.main()
