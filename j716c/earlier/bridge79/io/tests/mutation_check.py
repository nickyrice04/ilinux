#!/usr/bin/python3
"""Mutation check for the io tests: each mutant must make its fixture suite fail.

    nice -n 19 taskset -c 0 python3 -IB summit/bridge79/io/tests/mutation_check.py

Mutants are applied in memory to probe.py (checked by test_probe.py) and to tools/fua_source.py and
tools/xhci_packaging.py (checked by test_offline.py), then executed as module objects; no file is
written. Live and real-input tests are excluded. Exit 0 when every mutant is caught.
"""
import importlib.util
import io
import os
import sys
import types
import unittest

sys.dont_write_bytecode = True
TESTS = os.path.dirname(os.path.abspath(__file__))
IO = os.path.dirname(TESTS)
PROBE = os.path.join(IO, "probe.py")

PROBE_MUTANTS = {
    "missing or unreadable module notes skipped": ('problems[f"notes_{err}"].append(m)', "pass"),
    "truncated build-id accepted": ("if gid and len(gid) == 40", "if gid"),
    "built-in copy of a pinned module accepted": ('problems["not_modular"].append(m)', "pass"),
    "unreadable journal reads as clean": (
        'return "no_access", [], "no kernel message at notice or above visible for this boot" + hint',
        'return "read", [], None'),
    "journal timeout reads as clean": (
        'state, entries, detail = "timeout", [], f"journalctl took over {JOURNAL_TIMEOUT_S} s"',
        'state, entries, detail = "read", [], None'),
    "journal priority filter dropped": ("if prio is None or prio > WARNING:", "if False:"),
    "uptime optional": ('self.unavailable.append("/proc/uptime unreadable")', "pass"),
    "contract validation removed": ('self.unavailable.append("internal error: check contract")', "pass"),
    "early nvme path drops a check": (
        'self.check("storage.nvme_firmware", "skip", None, NVME_FIRMWARE, "no single NVMe controller")', "pass"),
    "FUA no longer required off": ('main["fua"] == 0 and ', ""),
    "79 xHCI core expected built in": ('"79": {"xhci_hcd": "module"', '"79": {"xhci_hcd": "builtin"'),
}


FUA_MUTANTS = {
    "conditional quirk accepted": ("if not plain_or(args[3]):", "if False:"),
    "#if 0 regions read as live": ('stack.append(kw == "if" and rest == "0")', "stack.append(False)"),
    "comments and strings not blanked": ('text = LITERALS.sub(lambda m: re.sub(r"[^\\n]", " ", m.group(0)), text)',
                                         "text = text"),
    "nested gate accepted": ("and depth == 1 and not pp_depth(t, off)", "and not pp_depth(t, off)"),
    "gate order ignored": ("after = [o for o, g in gates if g == target and o > last]",
                           "after = [o for o, g in gates if g == target]"),
    "~quirk ignored": ('if re.search(rf"\\b{QUIRK}\\b", operand):', "if False:"),
    "macro aliases ignored": ("        names |= more\n", "        return names\n"),
    "nvme_init_ctrl storage not required": (
        'if not re.search(r"\\bctrl->quirks\\s*=\\s*quirks\\s*;", body):', "if False:"),
    "apple FUA sets ignored": ('hits.append(f"{n}:{line_of(t, off + found[1])}")', "pass"),
    "shared quirk bit accepted": ("ok = len(mine) == 1 and not shared and mine[0] < 64", "ok = len(mine) == 1"),
}

XHCI_MUTANTS = {
    "softdep not required": ("if SOFTDEP[2] not in pre:", "if False:"),
    "modules.dep line not compared": ('if any(("xhci_hcd" in dep_got[m]) != v for m, v in dep_want.items()):',
                                      "if False:"),
    "build-ids not compared": ("elif tree.build_id(m) == self.pins[m]:", "elif True:"),
    "closure ignores softdeps": ('todo += self.deps_of(m) + sd.get("pre", []) + sd.get("post", [])',
                                 "todo += self.deps_of(m)"),
    "missing module files accepted": ("nofile = [m for m in closure if not tree.has_file(m)]", "nofile = []"),
    "image packaging unchecked": (
        'not (image and s == "absent" and (want[m] == "module" or not tree.builtin))', "not image"),
    "image without metadata accepted": ('problems["metadata"] = "no modules.dep in the image"', "pass"),
    "extra image release accepted": ("releases == {self.release}", "self.release in releases"),
    "79 xHCI core expected built in": ('"CONFIG_USB_XHCI_HCD": "m"', '"CONFIG_USB_XHCI_HCD": "y"'),
    "platform alias unchecked": ("if ALIAS[1] not in tree.aliases:", "if False:"),
    "image size cap removed": ("if self.n > MAX_IMAGE:", "if False:"),
}

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mutant(source, path, name):
    mod = types.ModuleType(name)
    mod.__file__ = path
    exec(compile(source, path, "exec"), mod.__dict__)
    return mod


def run(tests_mod, classes):
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for cls in classes:
        suite.addTests(loader.loadTestsFromTestCase(getattr(tests_mod, cls)))
    res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    return len(res.failures) + len(res.errors), res.testsRun


def check(label, tests_mod, attr, path, classes, mutants):
    """Mutate tests_mod.<attr> (the module under test, loaded from path); return the names missed."""
    with open(path) as f:
        source = f.read()
    original = getattr(tests_mod, attr)
    bad, runs = run(tests_mod, classes)
    print(f"{label} baseline: {bad} failing of {runs}")
    if bad:
        return [f"{label} baseline"]
    missed = []
    for name, (old, new) in mutants.items():
        if source.count(old) != 1:
            print(f"STALE  {label}: {name}: pattern found {source.count(old)} times")
            missed.append(name)
            continue
        setattr(tests_mod, attr, mutant(source.replace(old, new), path, f"io_{attr}_mutant"))
        try:
            failed, _ = run(tests_mod, classes)
        finally:
            setattr(tests_mod, attr, original)
        print(f"{'caught' if failed else 'MISSED'} {label}: {name}: {failed} failing")
        if not failed:
            missed.append(name)
    print(f"{label}: {len(mutants) - len(missed)}/{len(mutants)} caught")
    return missed


def main():
    probe_tests = load("io_tests_for_mutation", os.path.join(TESTS, "test_probe.py"))
    offline_tests = load("io_offline_tests_for_mutation", os.path.join(TESTS, "test_offline.py"))
    missed = check("probe", probe_tests, "probe", PROBE, ("ProbeTests", "ContractTests", "ModuleNoteTests",
                                                           "JournalStateTests", "BoundaryTests"), PROBE_MUTANTS)
    missed += check("fua", offline_tests, "fua", os.path.join(IO, "tools", "fua_source.py"), ("FuaTests",),
                    FUA_MUTANTS)
    missed += check("xhci", offline_tests, "xhci", os.path.join(IO, "tools", "xhci_packaging.py"), ("XhciTests",),
                    XHCI_MUTANTS)
    total = len(PROBE_MUTANTS) + len(FUA_MUTANTS) + len(XHCI_MUTANTS)
    print(f"total: {total - len(missed)}/{total} caught")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
