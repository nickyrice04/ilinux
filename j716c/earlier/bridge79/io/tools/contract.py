#!/usr/bin/python3
"""Print the io probe's output contract, derived from probe.py constants (read-only, no system access).

    python3 -IB summit/bridge79/io/tools/contract.py > summit/bridge79/io/evidence/contract.json

tests/test_probe.py fails if evidence/contract.json and probe.py drift apart.
"""
import importlib.util
import json
import os
import sys

sys.dont_write_bytecode = True
IO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_probe():
    spec = importlib.util.spec_from_file_location("io_probe_contract", os.path.join(IO, "probe.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build(probe=None):
    probe = probe or load_probe()
    builds = sorted(set(probe.RELEASES.values()))
    return {
        "schema": probe.SCHEMA,
        "exit": {"0": "pass", "1": "regression", "2": "unavailable"},
        "check_ids": list(probe.CHECK_IDS),
        "check_count": len(probe.CHECK_IDS),
        "optional_checks": probe.OPTIONAL_CHECKS,
        "statuses": {"pass": "evaluated and clean", "warn": "evaluated; context, not a regression",
                     "fail": "evaluated; regression (exit 1)",
                     "skip": "not evaluated (a dependency is absent or the journal was not read); never clean"},
        "rule": "unless verdict is unavailable, checks[] holds exactly check_ids in order, plus optional checks "
                "where stated; a clean system has every check pass and counts.skip == 0",
        "clean": {b: {"verdict": "pass", "exit": 0, "checks": {i: "pass" for i in probe.CHECK_IDS},
                      "journal.state": "clean"} for b in builds},
        "build_specific_expect": {b: {"kernel.identity": probe.KERNEL_IDS[b], "usb.xhci": probe.XHCI_EXPECT[b]}
                                  for b in builds},
        "pinned_modules": {b: sorted(probe.MODULE_IDS[b]) for b in builds},
        "required_modules": list(probe.REQUIRED_MODULES),
        "journal_states": {"clean": "read; no rule matched", "findings": "read; rules matched (warn or fail)",
                           "no_access": "journalctl ran but no kernel line of this boot was visible",
                           "failed": "journalctl did not run, exited non-zero or printed no JSON",
                           "timeout": f"journalctl exceeded {probe.JOURNAL_TIMEOUT_S} s"},
        "journal_states_read": ["clean", "findings"],
        "kernel_fields": ["release", "build", "board_j716c", "uptime_s", "io_modules_loaded"],
        "releases": probe.RELEASES,
    }


if __name__ == "__main__":
    json.dump(build(), sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
