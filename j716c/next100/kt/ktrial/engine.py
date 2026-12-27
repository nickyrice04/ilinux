"""Plan, assess, stage, arm, disarm, roll back and verify one kernel trial.

Ordering (each step ends with a durability barrier; see volume.py):
  1. root:  /usr/lib/modules/.ktrial-<tag>-partial  (new files, verified)  -> renamed to <release>
  2. EFI:   <slot>/{Image.gz, tree, initramfs}, then aurora/stage2-<slot>.bin  (temp name + rename each)
  3. arm:   aura-try "armed\\n<stage2>\\n"  (temp name + rename), only after a full readback and a simulated
            start from the bytes on the EFI partition
Nothing written before step 3 is referenced by any loader, so a power cut at any point leaves the default
start untouched. Rollback reverses the same steps from whatever state is found on disk.
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass, field

from . import aura
from . import bootchain as bc
from . import services
from .bundle import Bundle, check_identity, describe
from .common import Refused, canonical, need, now_utc, sha256
from .fat import free_hazards, hazards
from .services import Check
from .system import JOURNALS, MODULES, System

PLAN_SCHEMA = "ktrial-plan-1"
TMP = ".ktrial-tmp"
EFI_RESERVE = 64 << 20
ROOT_RESERVE = 1 << 30
BOOT_ID = "/proc/sys/kernel/random/boot_id"
# Aura re-arms a fresh 178 s trial watchdog just before it jumps to the kernel (b20 main.c); a trial start that
# is still up after this has had its watchdog adopted by Linux (or never had one armed).
AURA_TRIAL_WATCHDOG_S = 178
# Another tool that manages aura-try or replaces Stage 2 (alarm-aurora update-aura / aurora-stage2-trial, MIT)
# could commit or reboot our trial; v10's own updater keeps its state in the record checked below.
OTHER_TRIAL_MANAGERS = ("usr/bin/update-aura", "usr/bin/update-m1n1", "usr/libexec/aurora/aurora-stage2-commit",
                        "usr/lib/systemd/system/aurora-stage2-guard.timer",
                        "usr/lib/systemd/system/aurora-stage2-guard.service",
                        "usr/lib/systemd/system/aurora-stage2-commit.service",
                        "etc/systemd/system/aurora-stage2-guard.timer",
                        "etc/systemd/system/aurora-stage2-commit.service",
                        "usr/share/libalpm/hooks/95-update-aura-install.hook",
                        "usr/share/libalpm/hooks/95-m1n1-install.hook")
PACMAN_LOCK = "var/lib/pacman/db.lck"
AURA_PROXY = "aura-proxy"     # ESP root file: Stage 1 waits 15 s for a host and re-reads the trial image


# ----------------------------------------------------------------------------------------- plan
def legacy_gpu_expect(bundle: Bundle, policy: str) -> dict | None:
    """For a restricted policy: the signed package it is limited to, and both GPU modules in the bundle with
    the coexistence parameter. Returns what verify-boot must then find, or None for other policies."""
    allowed = bc.RESTRICTED_POLICIES.get(policy)
    if allowed is None:
        return new_gpu_expect(bundle)
    prov = bundle.meta.get("provenance", {})
    need(prov.get("kind") == "upstream-signed" and bundle.release in allowed and
         prov.get("package_sha256") == allowed[bundle.release],
         f"{policy} is only for the signature-verified package of {', '.join(sorted(allowed))}")
    from .candidate import modinfo
    for name, rel in bc.LEGACY_GPU_MODULES.items():
        key = f"root/usr/lib/modules/{bundle.release}/{rel}"
        need(key in bundle.meta["files"], f"the bundle lacks {rel}")
        try:
            info = modinfo(bundle.read(key))
        except ValueError as e:
            raise Refused(f"{rel} lacks a readable .modinfo: {e}") from None
        need(info.get("name") == [name], f"{rel} lacks the module name {name} (has {info.get('name')})")
        need(any(x.startswith(bc.LEGACY_GPU_PARAM + ":") for x in info.get("parm", [])),
             f"{rel} lacks {bc.LEGACY_GPU_PARAM}")
    return {"device": bc.GPU_DEVICE, "module": "aurora", "param": bc.LEGACY_GPU_PARAM, "value": "1",
            "withheld": "drm_aurora"}


def new_gpu_expect(bundle: Bundle) -> dict | None:
    """Builds whose own default gives this GPU to drm/aurora (for Mesa 27): the module must be in the bundle under
    its name, and verify-boot must find it bound. Its g15_plus_support is not readable in /sys (next100/tests/vm)."""
    if bundle.release not in bc.NEW_GPU_RELEASES:
        return None
    from .candidate import modinfo
    rel = bc.LEGACY_GPU_MODULES["drm_aurora"]
    key = f"root/usr/lib/modules/{bundle.release}/{rel}"
    need(key in bundle.meta["files"], f"the bundle lacks {rel}")
    try:
        info = modinfo(bundle.read(key))
    except ValueError as e:
        raise Refused(f"{rel} lacks a readable .modinfo: {e}") from None
    need(info.get("name") == ["drm_aurora"], f"{rel} lacks the module name drm_aurora (has {info.get('name')})")
    return {"device": bc.GPU_DEVICE, "module": "drm_aurora"}


def make_plan(bundle: Bundle, policy: str, record: dict, tool_sha256: str, *, allow_local: bool = False,
              experimental: bool = False) -> dict:
    """A static, reviewable description of one trial. Its id is the sha256 of everything else."""
    need(policy in bundle.meta["policies"], f"bundle has no {policy} loader")
    kind = check_identity(bundle.slot, bundle.release, bundle.meta.get("provenance", {}))
    need(kind == "upstream-signed" or allow_local,
         "this bundle is a local build, not signed by upstream: plan it only with --allow-local")
    gpu = legacy_gpu_expect(bundle, policy)
    need(policy not in bc.RESTRICTED_POLICIES or experimental,
         f"{policy} is an experimental policy on HOLD, never a normal trial (research/kernel-84-legacy.md): "
         "plan it only with --experimental")
    loader = bundle.loader(policy)
    stage = bc.parse_stage2(loader)
    need(stage.slot == bundle.slot, "loader slot")
    need(record.get("state") == "committed" and record.get("kernel") == services.BASE_RELEASE,
         "the v10 record is not committed build 58")
    default_sha = record["stage2_files"][record["committed"]]
    need(default_sha == bundle.meta["default_stage2_sha256"], "bundle was derived from another default Stage 2")
    tag = sha256(canonical([bundle.meta["files_sha256"], policy, bundle.slot]))[:12]
    payload = bundle.efi_files()
    expected = {"esp-kernel": payload[f"{bundle.slot}/Image.gz"][0],
                "esp-dtb": payload[f"{bundle.slot}/{bc.TREE}"][0],
                "esp-initramfs": payload[f"{bundle.slot}/initramfs.cpio.gz"][0],
                "next-stage": sha256(loader)}
    prediction = services.predict(policy, bundle.release, stage.bootargs)
    modules = bundle.module_files()
    plan = {
        "schema": PLAN_SCHEMA, "tag": tag, "slot": bundle.slot, "release": bundle.release, "policy": policy,
        "bundle": {"dir": str(bundle.base), "files_sha256": bundle.meta["files_sha256"],
                   "bundle_json_sha256": sha256((bundle.base / "bundle.json").read_bytes()),
                   "provenance": bundle.meta.get("provenance", {}), "kind": kind,
                   "describe": describe(bundle.meta)},
        "base": {"release": services.BASE_RELEASE, "default_stage2": bc.DEFAULT_STAGE2,
                 "default_stage2_sha256": default_sha,
                 "v10_files": {f"{bc.V10_SLOT}/{k}": v for k, v in record["files"].items()},
                 "measurements": {"esp-kernel": record["files"]["Image.gz"], "esp-dtb": record["files"][bc.TREE],
                                  "esp-initramfs": record["files"]["initramfs.cpio.gz"],
                                  "next-stage": default_sha}},
        "efi": {"slot_dir": bundle.slot, "payload": payload,
                "stage2": {"path": bundle.stage2_target, "sha256": sha256(loader), "size": len(loader)}},
        "root": {"modules": f"{MODULES}/{bundle.release}", "partial": f"{MODULES}/.ktrial-{tag}-partial",
                 "removing": f"{MODULES}/.ktrial-{tag}-removing", "files": len(modules),
                 "tree_sha256": bundle.meta["module_tree_sha256"],
                 "bytes": sum(v[1] for v in modules.values() if v[0] != "dir")},
        "marker": {"armed": bc.marker_bytes("armed", bundle.stage2_target).decode(),
                   "spent": bc.marker_bytes("spent", bundle.stage2_target).decode()},
        "expect": {"measurements": expected, "cmdline_words": list(stage.bootargs),
                   "absent_modules": list(prediction.absent_modules),
                   "units": [[e.unit, list(e.states)] for e in prediction.expectations],
                   "notes": prediction.notes + ([bc.POLICY_HOLDS[policy]] if policy in bc.POLICY_HOLDS else []),
                   **({"gpu": gpu} if gpu else {})},
        "journal": f"{JOURNALS}/{tag}",
        "tool_sha256": tool_sha256,
        **({"experimental": True} if policy in bc.RESTRICTED_POLICIES else {}),
    }
    plan["id"] = sha256(canonical(plan))
    return plan


def check_plan(plan: dict) -> dict:
    body = {k: v for k, v in plan.items() if k != "id"}
    need(plan.get("schema") == PLAN_SCHEMA and plan.get("id") == sha256(canonical(body)), "plan id mismatch")
    return plan


# -------------------------------------------------------------------------------------- journal
class Journal:
    """Append-only JSON lines on the root volume, synced per record. A torn last line is ignored."""

    def __init__(self, system: System, rel: str):
        self.system, self.rel = system, rel

    def append(self, event: str, **data) -> None:
        vol = self.system.root
        vol.faults.point("journal", event)
        parts = self.rel.split("/")
        for i in range(1, len(parts) + 1):
            sub = "/".join(parts[:i])
            if not vol.exists(sub):
                vol.mkdir(sub)
                os.chmod(vol.path(sub), 0o700)
        line = json.dumps({"t": now_utc(), "event": event, **data}, sort_keys=True) + "\n"
        fd = os.open(vol.path(self.rel + "/journal.jsonl"),
                     os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        try:
            os.write(fd, line.encode())
            os.fsync(fd)
        finally:
            os.close(fd)

    def events(self) -> list[dict]:
        data = self.system.root.read(self.rel + "/journal.jsonl", limit=16 << 20)
        out = []
        for line in (data or b"").decode("utf-8", "replace").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # torn by a power cut
        return out

    def marker_preimage(self) -> tuple[bool, bytes | None]:
        """(known, bytes or None for absent) from the first preimage record of this plan."""
        for e in self.events():
            if e["event"] == "marker-preimage":
                return True, None if e["absent"] else base64.b64decode(e["b64"])
        return False, None


# ----------------------------------------------------------------------------------- assessment
@dataclass
class Assessment:
    state: str
    running: str                       # "default" | "trial" | "other"
    marker: tuple[str, str | None]
    marker_ours: bool
    efi: dict[str, str] = field(default_factory=dict)       # path -> absent|expected|unexpected|tmp
    modules: str = "absent"            # absent|complete|changed|partial|removing
    default_ok: bool = True
    v10_ok: bool = True
    marker_tmp: bool = False
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        rows = [f"state: {self.state}", f"running: {self.running}",
                f"marker: {self.marker[0]} {self.marker[1] or ''}{' (this trial)' if self.marker_ours else ''}",
                f"modules: {self.modules}", f"default Stage 2 unchanged: {self.default_ok}",
                f"v10 payload unchanged: {self.v10_ok}", f"marker temp file: {self.marker_tmp}"]
        rows += [f"efi {k}: {v}" for k, v in sorted(self.efi.items())]
        rows += [f"problem: {p}" for p in self.problems]
        rows += [f"note: {n}" for n in self.notes]
        return rows


class Engine:
    raw_esp = None   # live only: callable -> (ktrial.fat.Fat of the ESP partition, its start in bytes)

    def __init__(self, system: System, plan: dict, bundle: Bundle | None):
        self.sys = system
        self.plan = check_plan(plan)
        self.bundle = bundle
        self.journal = Journal(system, plan["journal"])
        if bundle is not None:
            need(bundle.meta["files_sha256"] == plan["bundle"]["files_sha256"], "bundle is not the planned one")

    # ------------------------------------------------------------------------------- helpers
    def _targets(self) -> dict[str, tuple[str, int]]:
        out = {p: (v[0], v[1]) for p, v in self.plan["efi"]["payload"].items()}
        s = self.plan["efi"]["stage2"]
        out[s["path"]] = (s["sha256"], s["size"])
        return out

    def _efi_state(self, path: str, want: tuple[str, int]) -> str:
        kind = self.sys.efi.kind(path)
        if kind is None:
            return "absent"
        if kind != "file":
            return "unexpected"
        return "expected" if self.sys.efi.digest(path) == want else "unexpected"

    def _module_state(self) -> str:
        r = self.plan["root"]
        vol = self.sys.root
        final = vol.kind(r["modules"])
        if final is not None:
            if final != "dir":
                return "unexpected"
            return "complete" if self.module_tree_exact(r["modules"]) else "changed"
        if vol.exists(r["removing"]):
            return "removing"
        if vol.exists(r["partial"]):
            return "partial"
        return "absent"

    def module_tree_exact(self, rel: str, check_modes: bool = True) -> bool:
        want = self.bundle_modules()
        found = self.sys.root.tree(rel)
        files = {k: [v[0], v[1]] for k, v in found.items() if v[0] != "dir"}
        dirs = {k: v for k, v in found.items() if v[0] == "dir"}
        if files != {k: v for k, v in want.items() if not k.endswith("/")}:
            return False
        if check_modes and self.sys.root.file_mode is not None:
            if any(v[2] != self.sys.root.file_mode for v in found.values() if v[0] != "dir"):
                return False
            if any(v[2] != self.sys.root.dir_mode for v in dirs.values()):
                return False
        return True

    def bundle_modules(self) -> dict[str, list]:
        if self.bundle is not None:
            return self.bundle.module_files()
        raise Refused("this action needs the bundle")

    def running(self) -> str:
        p = self.sys.probe
        trial = self.sys.running_trial()
        if trial is None and p.uname() == self.plan["base"]["release"]:
            return "default"
        if trial == self.plan["efi"]["stage2"]["path"] and p.uname() == self.plan["release"]:
            return "trial"
        return "other"

    def assess(self) -> Assessment:
        efi = self.sys.efi
        marker = efi.read(bc.MARKER, limit=4096)
        mstate = bc.marker_state(marker)
        ours = mstate[1] == self.plan["efi"]["stage2"]["path"]
        a = Assessment("unknown", self.running(), mstate, ours)
        for path, want in self._targets().items():
            a.efi[path] = self._efi_state(path, want)
            if efi.exists(path + TMP):
                a.efi[path + TMP] = "tmp"
        slot = self.plan["efi"]["slot_dir"]
        extra = [n for n in efi.listdir(slot) if f"{slot}/{n}" not in a.efi]
        if extra:
            a.problems.append(f"unexpected entries in {slot}: {', '.join(extra)}")
        for path in [slot, self.plan["efi"]["stage2"]["path"], *self.plan["efi"]["payload"]]:
            if efi.collisions(path):
                a.problems.append(f"case-insensitive name collision at {path}: {efi.collisions(path)}")
        a.marker_tmp = efi.exists(bc.MARKER + TMP)
        a.modules = self._module_state()
        default = efi.digest(bc.DEFAULT_STAGE2)
        a.default_ok = default is not None and default[0] == self.plan["base"]["default_stage2_sha256"]
        a.v10_ok = all((efi.digest(p) or ("", 0))[0] == v for p, v in self.plan["base"]["v10_files"].items())
        promoted = default is not None and default[0] == self.plan["efi"]["stage2"]["sha256"]
        values = [v for k, v in a.efi.items() if not k.endswith(TMP)]
        tmps = any(v == "tmp" for v in a.efi.values())
        if "unexpected" in values or a.modules in ("unexpected", "changed") or a.problems:
            a.state = "foreign"
        elif mstate[0] == "unrecognized" or (mstate[0] == "armed" and not ours):
            a.state = "foreign"
            a.problems.append("the trial marker is not ours or not readable")
        elif promoted:
            a.state = "promoted"
        elif not a.default_ok or not a.v10_ok:
            a.state = "foreign"
            a.problems.append("the default Stage 2 or the v10 payload changed")
        elif all(v == "expected" for v in values) and a.modules == "complete" and not tmps:
            a.state = {"armed": "armed", "spent": "consumed" if ours else "staged"}.get(mstate[0], "staged")
        elif all(v == "absent" for v in values) and a.modules == "absent" and not tmps and not efi.exists(slot) \
                and not a.marker_tmp:
            a.state = "clean" if not (ours and mstate[0] == "armed") else "foreign"
            if ours and mstate[0] == "spent":
                a.state = "clean"  # trial consumed, files already removed; marker restore pending
        else:
            a.state = "partial"
            if ours and mstate[0] == "armed":
                a.state = "foreign"
                a.problems.append("armed for this trial while its files are incomplete")
        if a.running == "trial":
            a.state = "trial-running" if a.state in ("consumed", "staged", "armed") else a.state
        if a.state == "armed":
            armed = [e for e in self.journal.events() if e.get("event") == "armed"]
            boot = self.sys.probe.value(BOOT_ID)
            if armed and boot and armed[-1].get("boot_id") not in (None, boot):
                a.notes.append("still armed after a restart: Stage 1 did not take the marker (a macOS start, a "
                               "failed spend or a rejected file). The next Linux start tries again; disarm to "
                               "cancel and check the Aura log.")
        return a

    # --------------------------------------------------------------------------------- gates
    def gates(self, phase: str) -> list[Check]:
        s, p, plan = self.sys, self.sys.probe, self.plan
        checks: list[Check] = []
        running = self.running()
        if phase in ("install", "arm", "disarm", "rollback"):
            checks.append(Check("running the default build", running == "default",
                                f"{p.uname()}, trial={s.running_trial()}"))
            measured = p.measurements()
            checks.append(Check("boot measurements = default", measured == plan["base"]["measurements"],
                                "match" if measured == plan["base"]["measurements"] else f"{measured}"))
            rec = s.record() or {}
            checks.append(Check("v10 record committed", rec.get("state") == "committed" and
                                rec.get("stage2_files", {}).get(rec.get("committed")) ==
                                plan["base"]["default_stage2_sha256"], f"state {rec.get('state')}"))
            checks.append(Check("machine is the J716c", p.compatible().startswith(b"apple,j716c\0apple,t6050\0"),
                                p.compatible().split(b"\0")[0].decode()))
            versions = (p.chosen("asahi,m1n1-stage1-version"), p.chosen("asahi,m1n1-stage2-version"))
            checks.append(Check("Aura b19 Stage 1, b20 Stage 2", versions == (b"1.0.0b19", b"1.0.0b20"),
                                f"{versions}"))
            checks += services.static_gates(s, plan["release"])
            lock = s.root.exists(PACMAN_LOCK)
            checks.append(Check("no package transaction running", not lock,
                                f"/{PACMAN_LOCK} {'present' if lock else 'absent'}"))
        if phase in ("install", "arm"):
            local = plan["bundle"].get("kind") == "local-build"
            checks.append(Check("kernel provenance", not local, plan["bundle"].get("describe", "?"), block=False))
            hold = bc.POLICY_HOLDS.get(plan["policy"])
            checks.append(Check("no upstream hold on this policy", hold is None, hold or "none", block=False))
            checks.append(Check("normal (not experimental) policy", not plan.get("experimental"),
                                f"{plan['policy']} is experimental: opted in with --experimental when planned "
                                "and again on the live command" if plan.get("experimental") else plan["policy"],
                                block=False))
            others = [f"/{rel}" for rel in OTHER_TRIAL_MANAGERS if s.root.exists(rel)]
            checks.append(Check("no other Stage 2 trial manager", not others, ", ".join(others) or "none installed"))
            proxy = [n for n in s.efi.listdir("") if n.casefold() == AURA_PROXY]
            checks.append(Check("no aura-proxy request on the ESP", not proxy, ", ".join(proxy) or "absent",
                                block=phase == "arm"))
            spellings = [n for n in s.efi.listdir("") if n.casefold() == bc.MARKER]
            checks.append(Check("one marker spelling", spellings in ([], [bc.MARKER]) and
                                (not spellings or s.efi.kind(bc.MARKER) == "file"),
                                ", ".join(spellings) or "no marker"))
        if phase in ("install", "arm"):
            efi = s.efi
            default = efi.digest(bc.DEFAULT_STAGE2)
            checks.append(Check("default Stage 2 unchanged", default is not None and
                                default[0] == plan["base"]["default_stage2_sha256"], f"{default}"))
            bad = [k for k, v in plan["base"]["v10_files"].items() if (efi.digest(k) or ("",))[0] != v]
            checks.append(Check("v10 payload unchanged", not bad, ", ".join(bad) or "3 files match"))
            v9 = efi.read(bc.V9_STAGE2, limit=8 << 20)
            v9_ok = v9 is not None and sha256(v9[:bc.BODY_BYTES]) == bc.AURA_B19_V9_BODY
            checks.append(Check("macOS fallback stage2.bin.v9 kept", v9_ok,
                                "b19 v9 body" if v9_ok else ("missing" if v9 is None else "body differs"),
                                block=False))
            state, path = bc.marker_state(efi.read(bc.MARKER, limit=4096))
            checks.append(Check("no trial queued", state in ("absent", "spent"), f"{state} {path or ''}"))
            for target in [plan["efi"]["slot_dir"], plan["efi"]["stage2"]["path"]]:
                checks.append(Check(f"not a protected path: {target}", not bc.is_protected(target), target))
            free = efi.free_bytes()
            need_bytes = 2 * sum(v[1] for v in self._targets().values()) + EFI_RESERVE
            checks.append(Check("EFI free space", free >= need_bytes, f"{free >> 20} MiB free"))
            rfree = s.root.free_bytes()
            checks.append(Check("root free space", rfree >= 2 * plan["root"]["bytes"] + ROOT_RESERVE,
                                f"{rfree >> 30} GiB free"))
            existing = [d for d in s.module_dirs() if d == plan["release"]]
            a = self.assess()
            checks.append(Check("on-disk state allows " + phase,
                                (phase == "install" and a.state in ("clean", "partial", "staged")) or
                                (phase == "arm" and a.state == "staged"),
                                a.state + ("; " + "; ".join(a.problems) if a.problems else "")))
            if phase == "install" and a.state == "clean":
                checks.append(Check("module folder free", not existing, ", ".join(existing) or "absent"))
        if phase in ("disarm", "rollback"):
            a = self.assess()
            allowed = {"disarm": ("armed",), "rollback": ("clean", "partial", "staged", "armed", "consumed")}[phase]
            checks.append(Check("on-disk state allows " + phase, a.state in allowed,
                                a.state + ("; " + "; ".join(a.problems) if a.problems else "")))
        return checks

    def require(self, phase: str) -> list[Check]:
        checks = self.gates(phase)
        blocked = [c for c in checks if not c.ok and c.block]
        if blocked:
            raise Refused(f"{phase} refused:\n" + "\n".join(c.row() for c in blocked))
        return checks

    # ----------------------------------------------------------------------------- operations
    def install(self) -> str:
        self.require("install")
        need(self.bundle is not None, "install needs the bundle")
        before = self.assess()
        if before.state == "staged":
            return "already staged"
        self._preflight_esp("install")
        self.journal.append("install-begin", plan=self.plan["id"], state=before.state)
        self._install_modules()
        self._install_efi()
        after = self.assess()
        need(after.state == "staged", f"after install the state is {after.state}: {after.problems}")
        self.journal.append("staged")
        return "staged"

    def _install_modules(self) -> None:
        r, vol, b = self.plan["root"], self.sys.root, self.bundle
        state = self._module_state()
        if state == "complete":
            return
        need(state in ("absent", "partial", "removing"), f"module folder state {state}")
        for leftover in (r["removing"], r["partial"]):
            if vol.exists(leftover):
                self.journal.append("remove-leftover", path=leftover)
                vol.rmtree(leftover)
        self.journal.append("modules-begin", path=r["partial"])
        vol.mkdir(r["partial"])
        files = b.module_files()
        dirs: set[str] = set()
        for rel in files:
            chain = rel.rstrip("/").split("/")
            upto = len(chain) if rel.endswith("/") else len(chain) - 1
            dirs.update("/".join(chain[:i]) for i in range(1, upto + 1))
        for sub in sorted(dirs, key=lambda d: (d.count("/"), d)):
            vol.mkdir(f"{r['partial']}/{sub}", sync=False)
        for rel in sorted(k for k in files if not k.endswith("/")):
            vol.create_new(f"{r['partial']}/{rel}", source=b.path(f"root/usr/lib/modules/{b.release}/{rel}"),
                           expect=tuple(files[rel]))
        for sub in sorted(dirs, key=lambda d: (d.count("/"), d), reverse=True):
            vol.fsync_dir(f"{r['partial']}/{sub}")
        vol.fsync_dir(r["partial"])
        need(self.module_tree_exact(r["partial"]), "module tree did not read back as the bundle")
        vol.rename(r["partial"], r["modules"])
        self.journal.append("modules-done", path=r["modules"])

    def _install_efi(self) -> None:
        efi, plan, b = self.sys.efi, self.plan, self.bundle
        slot = plan["efi"]["slot_dir"]
        if not efi.exists(slot):
            efi.mkdir(slot)
        order = list(plan["efi"]["payload"].items()) + [
            (plan["efi"]["stage2"]["path"], [plan["efi"]["stage2"]["sha256"], plan["efi"]["stage2"]["size"]])]
        for path, (digest, size) in order:
            self._remove_tmp(path + TMP)
            state = self._efi_state(path, (digest, size))
            if state == "expected":
                continue
            need(state == "absent", f"{path} holds unexpected content")
            self.journal.append("efi-write", path=path, sha256=digest)
            if path == plan["efi"]["stage2"]["path"]:
                efi.write_atomic(path, b.loader(plan["policy"]), tmp_suffix=TMP)
            else:
                efi.write_atomic(path, source=b.path(f"efi/{path}"), expect=(digest, size), tmp_suffix=TMP)

    def simulate_armed(self) -> aura.Start:
        """The start Stage 1 would make from the bytes on the EFI volume if our marker were armed."""
        stage2 = self.plan["efi"]["stage2"]["path"]
        return aura._load(self.sys.efi, stage2, "trial")

    def arm(self) -> str:
        plan, efi = self.plan, self.sys.efi
        self._preflight_esp("arm")
        if self.assess().state == "armed":     # idempotent after an interrupted arm
            nxt = aura.resolve(efi)
            need(nxt.kind == "trial" and nxt.measurements == plan["expect"]["measurements"],
                 f"armed, but the next start would be {nxt.summary()}")
            self._remove_tmp(bc.MARKER + TMP)
            self.journal.append("armed", again=True, boot_id=self.sys.probe.value(BOOT_ID))
            return "armed"
        self.require("arm")
        sim = self.simulate_armed()
        need(sim.kind == "trial" and sim.measurements == plan["expect"]["measurements"],
             f"simulated trial start does not match the plan: {sim.summary()}")
        need(sim.cmdline.split()[: len(plan["expect"]["cmdline_words"])] == plan["expect"]["cmdline_words"],
             "simulated command line differs")
        pre = efi.read(bc.MARKER, limit=4096)
        known, _ = self.journal.marker_preimage()
        if not known:
            self.journal.append("marker-preimage", absent=pre is None,
                                b64=None if pre is None else base64.b64encode(pre).decode(),
                                sha256=None if pre is None else sha256(pre))
        armed = plan["marker"]["armed"].encode()
        self._remove_tmp(bc.MARKER + TMP)
        default_before = efi.digest(bc.DEFAULT_STAGE2)
        self.sys.root.sync_all()       # every staged byte and directory entry on disk before the marker
        self.flush()
        for path, want in self._targets().items():
            need(efi.digest_uncached(path) == want, f"{path} did not read back from the device")
        # Re-check right before the write (upstream update-aura does the same): nothing may have armed,
        # changed the default or touched the marker while we synced.
        need(default_before is not None and default_before[0] == plan["base"]["default_stage2_sha256"] and
             efi.read(bc.MARKER, limit=4096) == pre and efi.digest(bc.DEFAULT_STAGE2) == default_before,
             "the ESP changed while arming")
        self._guard_free(bc.MARKER)
        efi.write_atomic(bc.MARKER, armed, tmp_suffix=TMP)
        self.sys.root.sync_all()
        self.flush()
        need(efi.read(bc.MARKER) == armed and efi.digest_uncached(bc.MARKER)[0] == sha256(armed),
             "marker did not read back")
        nxt = aura.resolve(efi)
        need(nxt.kind == "trial" and nxt.stage2 == plan["efi"]["stage2"]["path"] and
             nxt.measurements == plan["expect"]["measurements"], f"next start would be {nxt.summary()}")
        if self.raw_esp is not None:     # live: what Stage 1 itself will read from the partition
            try:
                fat, start = self.raw_esp()
                bad = [c for c in self.verify_on_disk(fat, expect="armed", partition_start=start) if not c.ok]
            except (Refused, OSError, ValueError, KeyError, IndexError) as e:
                bad = [Check("raw ESP readable", False, f"{type(e).__name__}: {e}")]
            if bad:
                rows = "\n".join(c.row() for c in bad)
                try:
                    self._restore_marker()
                except Refused as e:
                    raise Refused("the raw ESP does not show what Aura needs, and the marker could not be "
                                  "restored safely, so it may still be armed and the next start may run the "
                                  f"trial:\n{rows}\n{e}") from e
                self.sys.root.sync_all()
                self.flush()
                raise Refused("the raw ESP does not show what Aura needs; the marker was restored:\n" + rows)
        self.journal.append("armed", boot_id=self.sys.probe.value(BOOT_ID))
        return "armed"

    def _esp_paths(self) -> list[str]:
        """Every ESP path this plan's operations may free or replace: the marker, the payload, the trial
        Stage 2, their temporaries and the slot folder."""
        files = [bc.MARKER] + list(self._targets())
        return [p.strip("/") for f in files for p in (f, f + TMP)] + [self.plan["efi"]["slot_dir"].strip("/")]

    def _raw_problems(self, paths: list[str], must_exist: bool) -> list[str]:
        fat = None
        try:
            self.flush()
            fat, _ = self.raw_esp()
            return hazards(fat, paths, must_exist=must_exist)
        except Exception as e:      # fail closed: any failure to read the raw ESP is a reason to stop
            return [f"the raw ESP cannot be read ({type(e).__name__}: {e})"]
        finally:
            if fat is not None:
                fat.close()

    @staticmethod
    def _esp_advice(problems: list[str]) -> str:
        return ("; ".join(problems) + ".\nUntil the ESP is repaired, treat aura-try as possibly armed: Aura's Stage 1 "
                "reads a marker's bytes even from a cluster the FAT marks free, so the next start may run the trial. "
                "Repair it before anything else writes to the ESP (kernel or Aura updates, other tools): a writer "
                "that reuses a cluster such an entry points at turns it into a cross-link, and freeing that entry "
                "afterwards silently damages the other file. Unmount /boot/efi, run fsck.fat on it (keep a copy "
                "of the partition first), mount it again, then run ktrial status and the raw check.")

    def _preflight_esp(self, op: str) -> None:
        """Live, before `op` changes anything: the raw ESP must be readable and consistent, and none of the
        paths this plan touches may be ambiguous, broken, truncated or share a cluster (fat.hazards). A power
        cut inside vfat's fsync, or between a renamed file's sync and its directory's, leaves such states
        (research/vfat-rehearsal.md); every next step that frees such a chain damages the ESP or makes it
        read-only, and the marker in it may still be armed."""
        if self.raw_esp is None:
            return
        problems = self._raw_problems(self._esp_paths(), must_exist=False)
        if problems:
            raise Refused(f"{op} refused before changing anything: " + self._esp_advice(problems))

    def _guard_free(self, rel: str) -> None:
        """Live, right before vfat frees `rel`'s clusters (removing a temporary or a payload file, replacing or
        removing the marker, removing the slot folder): refuse unless the raw ESP shows it is safe."""
        if self.raw_esp is None or not self.sys.efi.exists(rel):
            return
        problems = self._raw_problems([rel.strip("/")], must_exist=True)
        if problems:
            raise Refused(f"stopped before freeing {rel}; nothing was freed: " + self._esp_advice(problems))

    def _remove_tmp(self, rel: str) -> None:
        """Remove a temporary an interrupted write left behind, after the raw check."""
        if self.sys.efi.exists(rel):
            self._guard_free(rel)
            self.sys.efi.remove(rel)

    def flush(self) -> None:
        """Live only: write back and drop the ESP block device's buffers (upstream's flush_esp)."""
        if self.sys.live:
            from .system import flush_esp
            flush_esp()

    def _restore_marker(self) -> None:
        efi = self.sys.efi
        known, pre = self.journal.marker_preimage()
        self._remove_tmp(bc.MARKER + TMP)
        current = efi.read(bc.MARKER, limit=4096)
        if known and current == pre:
            return
        self._guard_free(bc.MARKER)
        if known and pre is not None:
            efi.write_atomic(bc.MARKER, pre, tmp_suffix=TMP)
        elif current is not None:
            efi.remove(bc.MARKER)
        self.journal.append("marker-restored", absent=not (known and pre is not None))

    def disarm(self) -> str:
        self._preflight_esp("disarm")
        a = self.assess()
        if a.state == "staged" and not a.marker_ours:   # idempotent after an interrupted disarm
            self._remove_tmp(bc.MARKER + TMP)
            self.journal.append("disarmed", again=True)
            return "staged"
        self.require("disarm")
        self._restore_marker()
        need(self.assess().state == "staged", "disarm did not return to staged")
        self.journal.append("disarmed")
        return "staged"

    def rollback(self, force_modules: bool = False) -> str:
        checks = self.gates("rollback")
        blocked = [c for c in checks if not c.ok and c.block]
        a = self.assess()
        if force_modules and a.state == "foreign" and a.modules == "changed" and not a.problems and \
                all(v != "unexpected" for v in a.efi.values()):
            blocked = [c for c in blocked if not c.name.startswith("on-disk state")]
        if blocked:
            raise Refused("rollback refused:\n" + "\n".join(c.row() for c in blocked))
        efi, vol, plan = self.sys.efi, self.sys.root, self.plan
        self._preflight_esp("rollback")
        self.journal.append("rollback-begin", state=a.state)
        if a.marker_ours:
            self._restore_marker()
        self._remove_tmp(bc.MARKER + TMP)
        for path, want in reversed(list(self._targets().items())):
            self._remove_tmp(path + TMP)
            state = self._efi_state(path, want)
            if state == "expected":
                self._guard_free(path)
                efi.remove(path)
            else:
                need(state == "absent", f"{path} holds unexpected content")
        slot = plan["efi"]["slot_dir"]
        if efi.exists(slot):
            need(not efi.listdir(slot), f"{slot} is not empty")
            self._guard_free(slot)
            efi.rmdir(slot)
        r = plan["root"]
        if vol.exists(r["modules"]):
            exact = self.module_tree_exact(r["modules"], check_modes=False)
            need(exact or force_modules, "the module folder changed since staging; use --force-modules after review")
            vol.rename(r["modules"], r["removing"])
        for leftover in (r["removing"], r["partial"]):
            if vol.exists(leftover):
                vol.rmtree(leftover)
        if self.assess().marker_ours:
            self._restore_marker()
        final = self.assess()
        need(final.state == "clean", f"rollback ended in {final.state}: {final.problems}")
        self.journal.append("rolled-back")
        return "clean"

    # ------------------------------------------------------------------------- raw ESP (Aura's view)
    def verify_on_disk(self, fat, *, expect: str, partition_start: int = 0) -> list[Check]:
        """Read the ESP like Aura does (ktrial.fat, raw partition): exactly one aura-try whose first cluster
        starts on a 4 KiB boundary of the disk, holding the expected bytes; the default Stage 2 and, unless
        expect == "clean", the trial Stage 2 and payload byte-identical to the plan."""
        plan, rows = self.plan, []
        problems = hazards(fat, self._esp_paths())
        rows.append(Check("raw ESP: this plan's paths are consistent (no broken, shared or ambiguous entry)",
                          not problems, "; ".join(problems[:4]) or "ok"))
        markers = [e for e in fat.entries(fat.root_cluster) if e.matches(bc.MARKER) and not e.is_dir]
        rows.append(Check("raw ESP: one aura-try", len(markers) <= 1,
                          ", ".join(e.long or e.short for e in markers) or "none"))
        if expect == "armed":
            need(markers, "raw ESP: no aura-try")
            m = markers[0]
            off = fat.cluster_offset(m.cluster) if m.size else -1
            aligned = off >= 0 and off % 4096 == 0 and (partition_start + off) % 4096 == 0
            rows.append(Check("raw ESP: marker data on a 4 KiB block", aligned,
                              f"cluster {m.cluster} at partition byte {off}, {fat.cluster_bytes}-byte clusters"))
            got = fat.read_file(m)
            rows.append(Check("raw ESP: marker armed for this trial", got == plan["marker"]["armed"].encode(),
                              repr(got[:60])))
        default = fat.read_file(fat.lookup(bc.DEFAULT_STAGE2.strip("/")))
        rows.append(Check("raw ESP: default Stage 2 unchanged", sha256(default) == plan["base"]["default_stage2_sha256"],
                          sha256(default)[:16]))
        if expect in ("staged", "armed"):
            for path, (digest, size) in self._targets().items():
                data = fat.read_file(fat.lookup(path.strip("/")))
                rows.append(Check(f"raw ESP: {path}", sha256(data) == digest and len(data) == size,
                                  f"{len(data)} bytes {sha256(data)[:16]}"))
        return rows

    # ---------------------------------------------------------------------------- verify-boot
    def verify_boot(self) -> tuple[list[Check], str]:
        """Read-only checks inside the trial start (no EFI access needed)."""
        s, p, plan = self.sys, self.sys.probe, self.plan
        rows: list[Check] = []
        rows.append(Check("kernel release", p.uname() == plan["release"], p.uname()))
        rows.append(Check("one-shot trial of our Stage 2", s.running_trial() == plan["efi"]["stage2"]["path"],
                          f"{s.running_trial()}"))
        measured = p.measurements()
        rows.append(Check("boot measurements", measured == plan["expect"]["measurements"],
                          "loader, kernel, tree and initramfs match" if measured == plan["expect"]["measurements"]
                          else f"{measured}"))
        words = p.cmdline().split()
        want = plan["expect"]["cmdline_words"]
        rows.append(Check("command line", words[: len(want)] == want,
                          "trial words present" if words[: len(want)] == want else " ".join(words)))
        if self.bundle is not None:
            rows.append(Check("module folder = bundle", self.module_tree_exact(plan["root"]["modules"]),
                              plan["root"]["modules"]))
        loaded = p.modules()
        for mod in plan["expect"]["absent_modules"]:
            rows.append(Check(f"module {mod} withheld", mod not in loaded, "not loaded" if mod not in loaded
                              else "LOADED"))
        prediction = services.Prediction(plan["policy"], plan["release"],
                                         [services.Expect(u, tuple(st), "") for u, st in plan["expect"]["units"]])
        rows += services.check_units(prediction, p.units([u for u, _ in plan["expect"]["units"]]))
        rows += [c for c in services.static_gates(s, plan["release"]) if c.name != "service predictions current"]
        if "panic=10" in want:
            rows.append(Check("panic reboots after 10 s", p.value("/proc/sys/kernel/panic") == "10",
                              f"{p.value('/proc/sys/kernel/panic')}", block=False))
        for w in want:
            if w.startswith("watchdog.open_timeout="):
                limit = w.split("=", 1)[1]
                v = p.value("/sys/module/watchdog/parameters/open_timeout")
                rows.append(Check("watchdog auto-return armed", v == limit,
                                  f"open_timeout={v} (planned {limit} s; do not open /dev/watchdog until 'keep')",
                                  block=False))
        gpu = plan["expect"].get("gpu")
        if gpu:
            bound = p.link(f"{gpu['device']}/driver/module")
            driver = "drm/asahi" if gpu["module"] == "aurora" else "drm/aurora"
            rows.append(Check(f"GPU bound by {driver}", bound == gpu["module"],
                              f"driver module {bound or 'none (GPU unbound)'}; planned {gpu['module']}"))
            render = p.link("/sys/class/drm/renderD128/device/driver/module")
            rows.append(Check(f"render node on {driver}", render == gpu["module"],
                              f"renderD128 -> {render}"))
            if gpu.get("param"):
                v = p.value(f"/sys/module/{gpu['module']}/parameters/{gpu['param']}")
                rows.append(Check(f"{gpu['module']}.{gpu['param']} in effect", v == gpu["value"],
                                  f"{v if v is not None else 'not exposed'} (planned {gpu['value']})", block=False))
            panel = next((x for x in (p.value(f"/sys/class/drm/card{i}-eDP-1/status") for i in range(4)) if x), None)
            rows.append(Check("internal panel connected", panel == "connected", f"eDP-1 {panel}", block=False))
        up = p.value("/proc/uptime")
        seconds = float(up.split()[0]) if up else 0.0
        rows.append(Check("up longer than Aura's trial watchdog", seconds > AURA_TRIAL_WATCHDOG_S + 20,
                          f"uptime {seconds:.0f} s" + ("" if seconds > AURA_TRIAL_WATCHDOG_S + 20 else
                                                       "; run verify-boot again after 3 minutes"), block=False))
        hard = [c for c in rows if not c.ok and c.block]
        soft = [c for c in rows if not c.ok and not c.block]
        if hard:
            verdict = ("BACK: the trial is not the planned start or a hard check failed. Restart: the next "
                       "start is the default build. Then run rollback or inspect.")
        elif soft:
            verdict = "CHECK: the planned start came up; review the WARN rows before qualification."
        else:
            verdict = "PLANNED: this is the planned trial start. Continue with the qualification checklist."
        return rows, verdict
