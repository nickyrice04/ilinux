"""Safety gates for services and packages around a variant kernel.

Facts behind the table (read 2026-12-21 on build 58, files pinned by sha256 so a later edit makes the
prediction stale instead of silently wrong):
- eyelinux-cpu.service runs /usr/local/lib/eyelinux-cpu-cadence.py (drop-in 90). platform() refuses any
  release but 7.3.0-1-58-ARCH, so on another kernel it exits, restarts every 4 s and stops after the
  start limit (4 in 120 s). Its --restore writes the stock request, which is harmless.
- ilinux-thermald.service runs /usr/local/lib/eyelinux-thermal-light.py (drop-in 80), which exec()s the
  vendor /usr/local/lib/ilinux/thermald on any other kernel. Expected: active.
- linux-modules-cleanup.service is masked (/dev/null). Unmasked, any start moves every module folder that
  pacman does not own and is not the running kernel's into .old, and the next start deletes it: this is
  how kit v9 lost its modules on 2026-12-11. A trial of a second kernel must never run with it unmasked.
- Touch ID: /etc/modprobe.d has no blacklist while Touch ID is on, so udev loads apple_sep from the
  modalias whether or not ilinux-touchid-load runs. Only module_blacklist= on the command line keeps an
  unqualified SEP driver away from the SEP host state and keybag in /var/lib.
- speakerguardd-v2 binds its qualification to board, kernel release and parameter blob. On a new kernel
  its gate keeps the supervisor off (the kernel's own speaker floor holds) until the silent self-check
  passes for that kernel; the self-check writes new records under /var/lib/speakerguardd for that release.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field

from .common import sha256
from .system import CLEANUP_UNIT, CLEANUP_WANTS, MODULES, System

BASE_RELEASE = "7.3.0-1-58-ARCH"
V9_RELEASE = "7.3.0-1-51-ARCH"

# Scripts whose behaviour the predictions below were read from.
ANALYZED = {
    "usr/local/lib/eyelinux-cpu-cadence.py": "d55eb09cd1b627722d47ac4661cdbdd9ec0808d06fe723424066dc094ff0b2f3",
    "usr/local/lib/eyelinux-thermal-light.py": "4d125f5dad58f0854607dac3d1f59acdfcdeafa468b01efc0625041530fbecae",
    "etc/systemd/system/eyelinux-cpu.service": "7eab44ecdb814476c0a211a37f10f9790d76ba8df1fff7da57621f62f82c56ff",
    "etc/systemd/system/eyelinux-cpu.service.d/90-eyelinux-cadence.conf":
        "e6541880eb60545245180b5eaad4b214cb31e610cdf7825089ea7ceaf9b262bc",
    "etc/systemd/system/ilinux-thermald.service": "6c0df3f7aa8a6be16b89a4d37e09c10136dcde368e67d5a80ed27b4c566c9741",
    "etc/systemd/system/ilinux-thermald.service.d/80-eyelinux-thermal.conf":
        "a302eeb9a96f1b876f9a830d877531800b2b0269d4b610a4c236a142e95e8cba",
    "etc/systemd/system/ilinux-thermald.service.d/90-clockd.conf":
        "1bd0f815d6bb10a5d186d285b8cb4744e8dff9c77ec75a781645cd6a91d08346",
    "usr/local/lib/eyelinux-clockd":
        "e06e6698313a21d9c6e0fc915bffd4d4cd5af526c9a21660703d1be13f2c316f",
    "usr/lib/systemd/system/greetd.service":
        "de9f5b3054043a6b9e47af0dd3f08a01aaf6e74e79760d5b49ff17545fcf2ed7",
    "etc/systemd/system/ilinux-touchid-load.service":
        "42e473f0a46793249fd058ac570833936aa50541999827854583267c671ca4a6",
    "etc/modprobe.d/ilinux-touchid.conf":
        "82e5c2ef8a7c0398ebfc877fb8ce364d79da5ef6cc27cfca567945ab978d2d52",
    "etc/modprobe.d/eyelinux-palm.conf":
        "7a941bb4e14159f4208c4122b0bd632f96966631aaf3c49bb52e73477550051a",
    "usr/local/lib/eyelinux-time":
        "86db89954e9d388a765cace2fabfeaf0577bc9dffb30e2949a781964107ab1fc",
    "usr/local/lib/ilinux/apply-v10": "94776c94e6fedf53b226ad6d4c92aab0c7a170e4ef2a5f80cfa2e2161b857616",
}


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    block: bool = True

    def row(self) -> str:
        mark = "OK" if self.ok else ("BLOCK" if self.block else "WARN")
        return f"  {mark:<5} {self.name:<34} {self.detail}"


@dataclass
class Expect:
    unit: str
    states: tuple[str, ...]     # acceptable "LoadState/ActiveState" pairs, "*" matches anything
    why: str
    persistent_writer: bool = False


@dataclass
class Prediction:
    policy: str
    release: str
    expectations: list[Expect] = field(default_factory=list)
    absent_modules: tuple[str, ...] = ()
    cmdline_words: tuple[str, ...] = ()
    notes: list[str] = field(default_factory=list)


def predict(policy: str, release: str, words: tuple[str, ...]) -> Prediction:
    """Expected unit states on the first start of `release` with the trial command line `words`."""
    p = Prediction(policy, release, cmdline_words=words)
    masked = {w.split("=", 1)[1] for w in words if w.startswith("systemd.mask=")}
    blacklisted = {m for w in words if w.startswith("module_blacklist=") for m in w.split("=", 1)[1].split(",")}
    p.absent_modules = tuple(sorted(blacklisted))
    pinned = release != BASE_RELEASE

    def unit(name: str, default: tuple[str, ...], why: str, writer: bool = False) -> None:
        if name in masked:
            p.expectations.append(Expect(name, ("masked/inactive",), "masked for this start: " + why, writer))
        else:
            p.expectations.append(Expect(name, default, why, writer))

    unit("linux-modules-cleanup.service", ("masked/inactive",),
         "must stay masked: unmasked it would move and later delete build 58's modules")
    unit("eyelinux-cpu.service", ("loaded/inactive",), "replaced by eyelinux-clockd, switched off on every kernel")
    unit("ilinux-cpu-ceiling.service", ("loaded/active",), "stock 2 GHz ceiling, kernel independent")
    unit("ilinux-thermald.service", ("loaded/active",),
         "eyelinux-clockd (drop-in 90) steers clocks and fans on every kernel")
    unit("ilinux-touchid-load.service", ("loaded/active", "loaded/failed"),
         "loads apple_sep (fails when the module is withheld)", writer=True)
    unit("aurora-sep-host-state-repair.service", ("loaded/active", "loaded/inactive"),
         "repairs a short SEP host-state store", writer=True)
    unit("aurora-touchid-boot.service", ("loaded/active", "loaded/inactive", "loaded/failed"),
         "waits for the Touch ID driver", writer=True)
    unit("speakerguardd-v2.service", ("loaded/active", "loaded/inactive"),
         "supervisor runs only with a passing self-check for this kernel; otherwise the kernel floor holds")
    unit("speakerguardd-v2-selfcheck.service", ("loaded/active", "loaded/inactive", "loaded/failed"),
         "silent wiring self-check; records results for this kernel under /var/lib/speakerguardd", writer=True)
    unit("ilinux-battery.service", ("loaded/active", "loaded/activating", "loaded/inactive"),
         "loads macsmc_power after the desktop")
    unit("greetd.service", ("loaded/active",), "sign-in, after omarchy-system-wait-drm; the desktop begins locked (startlock)")
    if "apple_sep" in blacklisted:
        p.notes.append("Touch ID is unavailable on this start (apple_sep withheld).")
    if pinned:
        p.notes.append("User tools pinned to build 58 (eyelinux-status --verify, eyelinux-vulkan, DSH, "
                       "ilinux-touchid, eyelinux-boost/auto) refuse or fall back; expected on a trial.")
        p.notes.append("speakerguardd-v2 may run its silent self-check for the new release and write records "
                       "for it; build 58's records are separate.")
    return p


def check_units(prediction: Prediction, units: dict[str, dict[str, str]]) -> list[Check]:
    out = []
    for e in prediction.expectations:
        u = units.get(e.unit, {})
        load, active = u.get("LoadState", "?"), u.get("ActiveState", "?")
        pair = f"{load}/{active}"
        ok = any(s == pair or s == f"{load}/*" or s == "*" for s in e.states)
        out.append(Check(f"unit {e.unit}", ok, f"{pair} (expected {' or '.join(e.states)})",
                         block=e.unit == "linux-modules-cleanup.service"))
    return out


def static_gates(system: System, release: str) -> list[Check]:
    """Root-filesystem service facts that must hold before staging and before arming."""
    checks = []
    link = system.readlink(CLEANUP_UNIT)
    wants = system.readlink(CLEANUP_WANTS)
    checks.append(Check("module cleanup masked", link == "/dev/null" and wants is None,
                        f"unit -> {link!r}, basic.target.wants link {'present' if wants is not None else 'absent'}"))
    old = system.root.listdir(MODULES + "/.old")
    checks.append(Check("modules/.old holds nothing", not old, ", ".join(old) or "empty"))
    for rel_release in (BASE_RELEASE, V9_RELEASE):
        ok = system.root.kind(f"{MODULES}/{rel_release}/modules.dep") == "file"
        checks.append(Check(f"modules of {rel_release} present", ok, "modules.dep found" if ok else "MISSING"))
    stale = []
    for rel, pin in ANALYZED.items():
        data = system.root.read(rel, limit=1 << 22)
        if data is None:
            stale.append(rel + " missing")
        elif pin is not None and sha256(data) != pin:
            stale.append(rel + " changed")
    checks.append(Check("service predictions current", not stale,
                        "; ".join(stale) or "analyzed scripts unchanged", block=False))
    return checks


# ------------------------------------------------------------------------- package constraints
_CONSTRAINT = re.compile(r"([A-Za-z0-9@._+-]+?)(?:(>=|<=|=|<|>)(.+))?")


def vercmp(a: str, b: str) -> int:
    done = subprocess.run(["/usr/bin/vercmp", a, b], capture_output=True, text=True, timeout=10, check=True,
                          env={"PATH": "/usr/bin", "LC_ALL": "C"})
    return int(done.stdout.strip())


def satisfies(installed: str, op: str | None, want: str | None) -> bool:
    if op is None:
        return True
    c = vercmp(installed, want)
    return {">=": c >= 0, "<=": c <= 0, "=": c == 0, "<": c < 0, ">": c > 0}[op]


# How this machine provides what Aurora's package manager would otherwise enforce.
NOT_APPLICABLE = {
    "aurora-stage2-trial": "this machine trials through Aura b19's aura-try with ktrial, not update-m1n1",
    "aurora-userpages": "launcher for 4 KiB user pages; not needed to start or qualify the kernel",
    "initramfs": "the initramfs is built by ilinux-ssd-install's builder, not mkinitcpio/booster",
    "coreutils": None, "kmod": None,
}


def package_gates(pkginfo: str, installed: dict[str, str], aura_versions: dict[str, str]) -> list[Check]:
    """Evaluate the candidate package's depend/conflict lines against this machine.
    `installed` maps package name -> version (pacman -Q). Aura is not a package here: the running
    Stage 1/Stage 2 versions from the device tree stand in for it."""
    checks = []
    for line in pkginfo.splitlines():
        key, _, value = line.partition(" = ")
        if key not in ("depend", "conflict"):
            continue
        name, op, want = _CONSTRAINT.fullmatch(value).groups()
        if key == "conflict":
            have = installed.get(name)
            hit = have is not None and satisfies(have, op, want)
            checks.append(Check(f"conflict {value}", not hit,
                                f"installed {have}" if have else "not installed"))
            continue
        if name == "aura":
            vals = [v for v in aura_versions.values() if v]
            ok = bool(vals) and all(satisfies(v, op, want) for v in vals)
            checks.append(Check(f"depend {value}", ok, "running Aura " + ", ".join(
                f"{k} {v}" for k, v in aura_versions.items())))
        elif name in NOT_APPLICABLE and NOT_APPLICABLE[name]:
            checks.append(Check(f"depend {value}", True, "not applicable: " + NOT_APPLICABLE[name], block=False))
        else:
            have = installed.get(name)
            ok = have is not None and satisfies(have, op, want)
            # Missing firmware/userspace parts degrade a feature; they do not endanger the start.
            checks.append(Check(f"depend {value}", ok, f"installed {have}" if have else "not installed",
                                block=False))
    return checks


def installed_packages(names: list[str]) -> dict[str, str]:
    out = {}
    for name in names:
        done = subprocess.run(["/usr/bin/pacman", "-Q", name], capture_output=True, text=True, timeout=20,
                              check=False, env={"PATH": "/usr/bin", "LC_ALL": "C"})
        if done.returncode == 0:
            out[name] = done.stdout.split()[1]
    return out


def pkginfo_names(pkginfo: str) -> list[str]:
    names = []
    for line in pkginfo.splitlines():
        key, _, value = line.partition(" = ")
        if key in ("depend", "conflict"):
            names.append(_CONSTRAINT.fullmatch(value).group(1))
    return names
