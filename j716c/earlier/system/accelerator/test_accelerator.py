#!/usr/bin/env python3
"""Offline checks for anelimits.py and reuse_model.py. No device, no network.

Run under the wrapper in README.md:  python3 -I -B test_accelerator.py
"""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import anelimits as al  # noqa: E402
import reuse_model as rm  # noqa: E402

GCC_ABI = HERE.parents[1] / "ane" / "evidence" / "abi"  # measured earlier with gcc, not by this tool
FIXTURE_C = r"""
struct desc { unsigned int cmd, flags; int (*func)(void); const char *name; };
struct driver { int (*ops[17])(void); int major, minor, patch; const char *name, *text;
	unsigned int features; const struct desc *ioctls; int count; const void *fops; };
static int stub(void) { return 0; }
static const struct desc ane_h16_ioctls[] __attribute__((used)) = {
	{ 0xc0206440u, 32, stub, "ANE_GET_CAPS" }, { 0 }, { LOAD, 32, stub, "ANE_H16_LOAD" } };
static const struct driver ane_h16_drm_driver __attribute__((used)) = {
	.ops = { stub }, .major = 3, .minor = MINOR, .name = "ane", .text = "test", .features = FEATURES,
	.ioctls = ane_h16_ioctls, .count = COUNT };
static unsigned int execute_depth __attribute__((used)) = 2;
"""


class Edited(al.Source):
    """A saved source with one replacement, so each rule is seen to react to its own code."""

    def __init__(self, label, name, old, new, count=1):
        super().__init__(al.BUILDS / label)
        text = self.text(name)
        if old not in text:
            raise AssertionError(f"{old!r} is not in {name}")
        self.cache[name] = text.replace(old, new, count)


def saved(label):
    return al.Source(al.BUILDS / label)


class Rules(unittest.TestCase):
    def test_every_rule_resolves_on_every_saved_build(self):
        for entry in json.loads((al.BUILDS / "manifest.json").read_text()):
            label = entry["build"]
            unknown = [k for k, (v, _) in al.rules(saved(label)).items() if v is None]
            self.assertEqual(unknown, [], label)
            verdicts = [k for k, v in al.comments(saved(label)).items() if v[0] == "unknown"]
            self.assertEqual(verdicts, [], label)

    def test_anchor_points_at_the_matching_line(self):
        value, where = al.rules(saved("58"))["records"]
        line = (al.BUILDS / "58" / al.PROGH).read_text().splitlines()[int(where.split(":")[1]) - 1]
        self.assertEqual((value, line), (160, "#define ANE_H16_RECORDS 160"))

    def test_a_changed_constant_changes_the_answer(self):
        src = Edited("58", al.PROGH, "ANE_H16_RECORDS 160", "ANE_H16_RECORDS 8")
        self.assertEqual(al.rules(src)["records"][0], 8)

    def test_missing_code_is_unknown_not_a_pass(self):
        for name, old, key in ((al.PROG, "static bool h16_take_spare(", "reuses_changed_code"),
                               (al.ACCEL, "static int ane_h16_mmap_entered(", "mmap_when_parked"),
                               (al.COLD, "#define ANE_FW_WINDOW", "window_bytes")):
            self.assertIsNone(al.rules(Edited("58", name, old, "removed_"))[key][0], key)

    def test_a_comment_cannot_satisfy_a_code_rule(self):
        src = Edited("84", al.ACCEL, "	DRM_IOCTL_DEF_DRV(ANE_H16_SURFACE_CREATE",
                     "	/* DRM_IOCTL_DEF_DRV(ANE_H16_SURFACE_CREATE */ X(")
        self.assertFalse(al.rules(src)["surface_create"][0])

    def test_dropping_the_foreign_buffer_check_is_noticed(self):
        src = Edited("84", al.ACCEL, "dmabuf->ops != &ane_h16_dmabuf_rw_ops", "0")
        self.assertIsNone(al.rules(src)["foreign_dmabuf"][0])

    def test_only_the_open_fix_matches_contents_before_reuse(self):
        got = {b: al.rules(saved(b))["reuses_changed_code"][0] for b in ("58", "79", "84", "main", "pr7437")}
        self.assertEqual(got, {"58": True, "79": True, "84": True, "main": True, "pr7437": False})


class Comments(unittest.TestCase):
    KEY = "node appears only after the staged opt-in"

    def test_comment_and_code_are_both_needed(self):
        self.assertEqual(al.comments(saved("58"))[self.KEY][0], "stale")
        no_code = Edited("58", al.COLD, "accel node ready; firmware starts on the first request", "x")
        self.assertEqual(al.comments(no_code)[self.KEY][0], "unknown")
        no_text = Edited("58", al.UAPI, "after the staged opt-in", "after probe")
        self.assertEqual(al.comments(no_text)[self.KEY][0], "absent")

    def test_an_added_fill_withdraws_the_poison_verdict(self):
        key = "copying EXEC poisons outputs first (implied)"
        src = Edited("58", al.ACCEL, "static int ane_h16_mmap_entered(",
                     "static void f(void *p) { memset(p, 0xa5, 4); }\nstatic int ane_h16_mmap_entered(")
        self.assertEqual(al.comments(saved("58"))[key][0], "misleading")
        self.assertEqual(al.comments(src)[key][0], "unknown")


class Numbers(unittest.TestCase):
    def test_ioctl_numbers_equal_the_earlier_gcc_measurement(self):
        for label, name in (("58", "uapi-58.json"), ("main", "uapi-main.json")):
            path = GCC_ABI / name
            if not path.is_file():
                self.skipTest("no saved gcc measurement")
            want = {k.removeprefix("DRM_IOCTL_"): v for k, v in json.loads(path.read_text())["ioctls"].items()}
            self.assertEqual(al.uapi_ioctls(saved(label)), want)

    def test_only_plain_constants_are_evaluated(self):
        self.assertEqual(al.number("(SZ_256M + SZ_1M)"), 257 << 20)
        self.assertEqual(al.number("(3ULL * NSEC_PER_SEC)"), 3 * 10 ** 9)
        with self.assertRaises(ValueError):
            al.number("__import__('os')")


@unittest.skipUnless(shutil.which("gcc"), "gcc builds the ELF fixture")
class Modules(unittest.TestCase):
    def build(self, load="0xc0586447u", minor=2, features=128, count=3, tail=b""):
        tmp = tempfile.TemporaryDirectory(dir=HERE)
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        (d / "f.c").write_text(FIXTURE_C)
        subprocess.run(["gcc", "-c", "-O0", "-fno-pic", f"-DLOAD={load}", f"-DMINOR={minor}",
                        f"-DFEATURES={features}", f"-DCOUNT={count}", "-o", d / "ane_t6021.ko", d / "f.c"],
                       check=True, timeout=30, env={"PATH": "/usr/bin", "TMPDIR": str(d)})
        blob = (d / "ane_t6021.ko").read_bytes() + tail
        for name in ("ane_t6021.ko", "ane_h16_program.ko"):
            (d / name).write_bytes(blob)
        return d

    def test_reads_a_known_module(self):
        tail = b"s" * 9 + bytes(8) + (9).to_bytes(4, "big") + al.SIG_MAGIC
        f = al.module_facts(self.build(tail=tail))
        self.assertEqual((f["major"], f["minor"], f["execute_depth"], f["syncobj"]), (3, 2, 2, False))
        self.assertEqual(f["ioctls"], {"ANE_GET_CAPS": 0xc0206440, "ANE_H16_LOAD": 0xc0586447})
        self.assertEqual(f["signature_bytes"], [9, 9])

    def test_a_different_module_is_reported(self):
        result = al.analyse(al.BUILDS, ["58"])["58"]
        self.assertEqual(al.compare_module(al.module_facts(self.build()), result), [])
        odd = al.module_facts(self.build(load="0xc0e86447u", minor=4, features=0xe0))
        self.assertEqual(al.compare_module(odd, result), ["version", "syncobj", "ioctl ANE_H16_LOAD"])
        self.assertEqual(odd["signature_bytes"], [0, 0])

    def test_an_unexpected_layout_is_refused(self):
        with self.assertRaises(ValueError):
            al.module_facts(self.build(count=4))


class Safety(unittest.TestCase):
    def test_pseudo_files_and_links_to_them_are_refused(self):
        with tempfile.TemporaryDirectory(dir=HERE) as d:
            link = Path(d) / "link"
            link.symlink_to("/dev/null")
            fifo = Path(d) / "fifo"
            os.mkfifo(fifo)
            for path in ("/dev/null", "/proc/self/status", link, fifo, d):
                with self.assertRaises(ValueError, msg=str(path)):
                    al.read_file(path)

    def test_the_tools_import_nothing_that_can_drive_a_device(self):
        allowed = {"hashlib", "json", "os", "re", "stat", "struct", "sys", "pathlib", "random", "anelimits"}
        for name in ("anelimits.py", "reuse_model.py"):
            tree = ast.parse((HERE / name).read_text())
            used = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | \
                   {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            self.assertLessEqual(used, allowed, name)
            opens = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and
                     isinstance(n.func, ast.Name) and n.func.id == "open"]
            self.assertEqual(len(opens), 1 if name == "anelimits.py" else 0)


class Model(unittest.TestCase):
    """The published J714c rows of linux PR 7437, as directions rather than counts."""

    def setUp(self):
        self.limits = al.rules(saved("58"))
        self.traces = rm.traces()

    def run_case(self, trace, policy="load per use", fixed=False, mapped=False, **change):
        limits = dict(self.limits, **{k: (v, None) for k, v in change.items()})
        return rm.run(limits, self.traces[trace], policy, fixed, mapped)

    def test_same_program_with_copied_buffers_is_never_exposed(self):
        for trace in ("one addition, 20 uses", "one addition, all regions 16 KiB, 20 uses"):
            r = self.run_case(trace)
            self.assertEqual((r["exposed"], r["over surface"], r["sections"]), (0, 0, 0))

    def test_mapped_buffers_reorder_the_spares_of_one_program(self):
        tiny = "one addition, all regions 16 KiB, 20 uses"
        self.assertGreater(self.run_case(tiny, mapped=True)["exposed"], 0)
        for policy in ("pause", "keep loaded"):
            r = self.run_case(tiny, policy, mapped=True)
            self.assertEqual((r["exposed"], r["over surface"], r["sections"]), (0, 0, 0))

    def test_different_programs_in_turn_are_exposed(self):
        for trace in ("4 programs in turn, 57 uses", "57 programs of mixed size, twice"):
            self.assertGreater(self.run_case(trace)["exposed"], 0)
            self.assertEqual(self.run_case(trace, "pause")["exposed"], 0)
            self.assertEqual(self.run_case(trace, "keep loaded")["exposed"], 0)
            self.assertEqual(self.run_case(trace, fixed=True)["exposed"], 0)

    def test_dropping_spares_alone_does_not_help(self):
        self.assertGreater(self.run_case("4 programs in turn, 57 uses", spares=[0, 0, 0])["exposed"], 0)

    def test_limits_are_enforced(self):
        with self.assertRaises(MemoryError):
            self.run_case("4 programs in turn, 57 uses", "keep loaded", records=2)
        with self.assertRaises(MemoryError):
            self.run_case("one addition, 20 uses", window_bytes=4 * rm.PAGE)

    def test_closing_a_held_program_before_a_new_one_exposes_it_again(self):
        e = rm.Engine(self.limits, False)
        a, first = e.load(rm.program("a", 8))
        e.close(a)
        b, second = e.load(rm.program("b", 8))
        self.assertEqual((first, second), (None, "exposed"))
        e.close(b)
        e.idle()
        self.assertIsNone(e.load(rm.program("c", 8))[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
