#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Job 114, in the guest, as root: ilinux-speakers on the kit root's own unit files.

The real `systemctl --root=/` (offline: no systemd runs in the chroot) on the kit's real masks and
speakerguardd's real units:
1. Before: every speaker unit is masked, as the kit installed it.
2. `enable` (with a stand-in staged log showing the full ladder, and provisioning's two files): no
   unit masked; the five boot units enabled (`systemctl is-enabled` counts only /etc's links, not
   the vendor's in /usr/lib, which stay untouched).
3. `disable`: every unit masked again.
"""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

W = Path("/tmp/sd")
OUT = W / "out"
results = {"checks": []}


def check(name, ok, detail):
    results["checks"].append({"name": name, "result": "pass" if ok else "FAIL", "detail": detail})
    print(("pass  " if ok else "FAIL  ") + name + ": " + detail, flush=True)
    return ok


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def is_enabled(unit, scope):
    args = ["systemctl", "--root=/"] + (["--global"] if scope == "user" else []) + ["is-enabled", unit]
    return subprocess.run(args, capture_output=True, text=True).stdout.strip()


def states(tool):
    return {u: is_enabled(u, "system") for u in tool.SYSTEM_UNITS} | {u: is_enabled(u, "user") for u in tool.USER_UNITS}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tool = load(W / "ilinux-speakers", "ilinux_speakers")

    class OfflineSystem(tool.System):
        def __init__(self):
            super().__init__("/")
            self.live = False   # `systemctl --root=/`, no reloads: nothing runs in the chroot

        def account(self):
            import pwd
            entry = pwd.getpwnam("omarchy")
            return "omarchy", entry.pw_uid, Path(entry.pw_dir)

    system = OfflineSystem()
    try:
        before = states(tool)
        check("the kit masks every speaker unit", all(v == "masked" for v in before.values()),
              ", ".join(f"{u}={v}" for u, v in before.items()))
        wants = sorted(str(p) for p in Path("/usr/lib/systemd").rglob("*.wants/speakerguardd-v2*"))
        check("speakerguardd ships its boot links", len(wants) >= 3, "; ".join(wants))
        home = Path(system.account()[2])
        log = home / "ilinux-speaker-20261212/log.txt"
        log.parent.mkdir(parents=True, exist_ok=True)
        code = tool.main(["enable"], system)
        check("enable refuses without the full ladder", code == 1 and all(v == "masked" for v in states(tool).values()),
              f"exit {code}")
        log.write_text("19:30 [ladder] ladder passed at full volume\n")
        Path("/etc/speakerguardd").mkdir(parents=True, exist_ok=True)
        provision = Path("/etc/speakerguardd/provision.conf")
        had_provision = provision.exists()
        if not had_provision:
            provision.write_text("SGV2_BUNDLE=/var/lib/aurora-speaker-upgrade/bundle\nSGV2_SEAT_USER=omarchy\n")
        Path("/var/lib/aurora-speaker-upgrade/bundle").mkdir(parents=True, exist_ok=True)
        code = tool.main(["enable"], system)
        after = states(tool)
        check("enable unmasks every unit", code == 0 and not any(v == "masked" for v in after.values()),
              ", ".join(f"{u}={v}" for u, v in after.items()))
        boot = tool.BOOT_SYSTEM + tool.BOOT_USER
        check("the five boot units are enabled", all(after[u] == "enabled" for u in boot),
              ", ".join(f"{u}={after[u]}" for u in boot))
        resolver = Path(tool.RESOLVER)
        check("the volume-key resolver is in /usr/local/bin", resolver.exists() and tool.RESOLVER_MARK in resolver.read_text()
              and os.access(resolver, os.X_OK), str(resolver))
        check("the boot links are untouched",
              sorted(str(p) for p in Path("/usr/lib/systemd").rglob("*.wants/speakerguardd-v2*")) == wants, "same set")
        record = json.loads(Path("/etc/ilinux/speakers.json").read_text())
        check("a record", record.get("speakers") == "enabled", json.dumps(record)[:200])
        status = subprocess.run(["/usr/bin/python3", "-I", "-B", str(W / "ilinux-speakers"), "status"],
                                capture_output=True, text=True)
        check("status runs", status.returncode == 0, status.stdout.strip().replace("\n", "; ")[:200])
        code = tool.main(["disable"], system)
        again = states(tool)
        check("disable removes the resolver", not Path(tool.RESOLVER).exists(), tool.RESOLVER)
        check("disable masks every unit again", code == 0 and all(v == "masked" for v in again.values()),
              ", ".join(f"{u}={v}" for u, v in again.items()))
    except Exception as error:  # noqa: BLE001 - every failure must land in the report
        check("the check ran to the end", False, f"{type(error).__name__}: {error}")
    (OUT / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    failed = [c for c in results["checks"] if c["result"] != "pass"]
    print(f"{len(results['checks']) - len(failed)} of {len(results['checks'])} checks passed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
