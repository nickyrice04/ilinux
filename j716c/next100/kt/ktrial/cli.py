"""Command line for ktrial. Sandbox by default; the live machine only with --live and every live gate.

  python3 -I -B ktrial.py bundle-71                       build bundles/eye71 from kernel/trial-71 (pinned)
  python3 -I -B ktrial.py bundle-package 79|84                signed package in upstream/pkg-<n> -> bundles/eye<n>
  python3 -I -B ktrial.py bundle-local TREE --slot aurora/eye79d --provenance local.json
                                                          locally compiled kernel (unsigned) -> bundles/eye79d
  python3 -I -B ktrial.py bundle-overlay 79 OVERLAY --slot aurora/eye79d --provenance local.json
                                                          signed 79 kernel + locally built modules
  python3 -I -B ktrial.py verify-bundle BUNDLE
  python3 -I -B ktrial.py plan BUNDLE --policy guarded    write plans/<tag>-<policy>.json (no privileges)
  python3 -I -B ktrial.py show PLAN
  python3 -I -B ktrial.py dry-run PLAN [--world real|synthetic] [--keep DIR]
                                                          full rehearsal in a fresh sandbox, evidence report
  python3 -I -B ktrial.py status|install|arm|disarm|rollback PLAN --sandbox DIR
  sudo ... raw-esp PLAN --live --confirm ID12             read the ESP partition as Aura does (read-only)
  python3 -I -B ktrial.py check-candidate ROOT [--payload DIR] [--base-tree DIR] [--out FILE]
                                                          offline candidate checks (package or bundle root)
  python3 -I -B ktrial.py verify-boot PLAN [--save]        read-only, inside the trial start (no sudo)
  sudo python3 -I -B /run/ktrial/ktrial.py ACTION PLAN --live --confirm ID12
                                                          live; see README "Supervised use"
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

from . import VERSION
from . import bootchain as bc
from . import bundle as B
from . import engine as E
from . import fixture as F
from . import services
from . import system as S
from . import volume as V
from .common import Refused, need, now_utc, pretty, project_root, sha256

PACKAGE = Path(__file__).resolve().parent
HOME = PACKAGE.parent           # summit/kernel (or the root-owned copy's folder)
PROJECT = project_root()


def tool_digest(package: Path = PACKAGE) -> str:
    """sha256 over the package's sources (name and content), identical for a byte-identical copy."""
    rows = []
    for f in sorted(package.glob("*.py")):
        rows.append(f"{f.name} {hashlib.sha256(f.read_bytes()).hexdigest()}")
    return sha256(("\n".join(rows) + "\n").encode())


def live_code_ok() -> list[str]:
    """Live runs must execute a root-owned copy nobody else can modify (not the user's project)."""
    problems = []
    paths = sorted(PACKAGE.glob("*.py")) + [PACKAGE.parent / "ktrial.py"]
    for p in paths:
        st = os.lstat(p)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
            problems.append(f"{p} must be a root-owned file without group/other write")
    d = PACKAGE
    while True:
        st = os.lstat(d)
        if st.st_uid != 0 or (st.st_mode & 0o022 and not st.st_mode & stat.S_ISVTX):
            problems.append(f"{d} must be root-owned and not group/other writable")
        if d == d.parent:
            break
        d = d.parent
    return problems


@contextlib.contextmanager
def locked(system: S.System):
    rel = "run/ktrial.lock"
    path = system.root.path(rel)
    if not system.live:
        path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("another ktrial run holds the lock")
        yield
    finally:
        os.close(fd)


def load_plan(path: str) -> tuple[dict, B.Bundle | None]:
    try:
        raw = json.loads(Path(path).read_text())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise Refused(f"cannot read the plan {path}: {e}") from None
    plan = E.check_plan(raw)
    base = Path(plan["bundle"]["dir"])
    bundle = None
    if (base / "bundle.json").exists():
        bundle = B.load(base, plan["bundle"]["bundle_json_sha256"])
    return plan, bundle


def print_checks(checks) -> None:
    for c in checks:
        print(c.row())


def cmd_bundle71(args) -> int:
    dest = HOME / "bundles/eye71"
    if dest.exists():
        b = B.load(dest)
        print(f"{dest} exists; verified {b.verify()} files")
        return 0
    b = B.from_trial71(PROJECT, dest)
    print(f"bundle {dest}: {b.slot} {b.release}, {len(b.meta['files'])} files, "
          f"bundle.json sha256 {sha256((dest / 'bundle.json').read_bytes())}")
    return 0


def cmd_bundle_package(args) -> int:
    from . import payload as P
    need(os.geteuid() != 0, "bundles are built as the normal user")
    b = P.from_candidate(args.build)
    print(B.describe(b.meta))
    print(f"bundle {b.base}: {b.slot} {b.release}, {len(b.meta['files'])} files, bundle.json sha256 "
          f"{sha256((b.base / 'bundle.json').read_bytes())}")
    for w in b.meta["provenance"].get("candidate_warnings", []):
        print(f"  WARN {w}")
    return 0


def cmd_bundle_local(args) -> int:
    from . import payload as P
    need(os.geteuid() != 0, "bundles are built as the normal user")
    prov = json.loads(Path(args.provenance).read_text())
    dest = HOME / "bundles" / args.slot.split("/", 1)[1]
    b = P.from_local(dest, Path(args.tree), slot=args.slot, provenance=prov)
    print(B.describe(b.meta))
    print(f"bundle {b.base}: {len(b.meta['files'])} files, bundle.json sha256 "
          f"{sha256((b.base / 'bundle.json').read_bytes())}")
    return 0


def cmd_bundle_overlay(args) -> int:
    from . import payload as P
    need(os.geteuid() != 0, "bundles are built as the normal user")
    prov = json.loads(Path(args.provenance).read_text())
    dest = HOME / "bundles" / args.slot.split("/", 1)[1]
    b = P.from_overlay(dest, args.build, Path(args.overlay), slot=args.slot, provenance=prov)
    print(B.describe(b.meta))
    print(f"bundle {b.base}: {len(b.meta['files'])} files, bundle.json sha256 "
          f"{sha256((b.base / 'bundle.json').read_bytes())}")
    return 0


def cmd_verify_bundle(args) -> int:
    b = B.load(Path(args.bundle))
    print(B.describe(b.meta))
    print(f"{b.slot} {b.release}: {b.verify()} files match; loaders "
          + ", ".join(f"{p} {sha256(b.loader(p))[:16]}" for p in b.meta["policies"]))
    return 0


def cmd_plan(args) -> int:
    b = B.load(Path(args.bundle).resolve())
    b.verify()
    record = json.loads(Path(args.record).read_text())
    plan = E.make_plan(b, args.policy, record, tool_digest(), allow_local=args.allow_local,
                       experimental=args.experimental)
    out = Path(args.out) if args.out else HOME / "plans" / f"{plan['tag']}-{args.policy}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(pretty(plan))
    print(f"plan {out}\n  id {plan['id']}\n  confirm with --confirm {plan['id'][:12]}")
    return 0


def cmd_show(args) -> int:
    plan, bundle = load_plan(args.plan)
    stage = bc.parse_stage2(bundle.loader(plan["policy"])) if bundle else None
    print(f"plan {plan['id']}\n  trial {plan['release']} in {plan['slot']} via {plan['efi']['stage2']['path']}"
          f" ({plan['policy']})\n  bundle {plan['bundle']['dir']} files {plan['bundle']['files_sha256'][:16]}")
    print(f"  kernel: {plan['bundle'].get('describe', '?')}")
    if plan.get("experimental"):
        print(f"  EXPERIMENTAL: {plan['policy']} is never a normal trial; live install and arm need --experimental")
    print(f"  base {plan['base']['release']}, default Stage 2 {plan['base']['default_stage2_sha256'][:16]}")
    print(f"  root: {plan['root']['files']} files into {plan['root']['modules']} ({plan['root']['bytes'] >> 20} MiB)")
    for p, (h, n) in plan["efi"]["payload"].items():
        print(f"  efi: {p} {n} bytes {h[:16]}")
    print(f"  efi: {plan['efi']['stage2']['path']} {plan['efi']['stage2']['size']} bytes "
          f"{plan['efi']['stage2']['sha256'][:16]}")
    print(f"  marker when armed: {plan['marker']['armed']!r}")
    if stage:
        base = bc.parse_stage2(bc.undo(bundle.loader(plan["policy"]), plan["policy"]))
        added = [w for w in stage.bootargs if w not in base.bootargs]
        print("  command line changes: " + (" ".join(added) or "none (paths only)"))
        for edit in bc.POLICIES[plan["policy"]]:
            print(f"    {edit.new}: {edit.why}")
    print("  expected units on the trial start:")
    for unit, states in plan["expect"]["units"]:
        print(f"    {unit}: {' or '.join(states)}")
    gpu = plan["expect"].get("gpu")
    if gpu:
        print(f"  GPU: module {gpu['module']} must bind {gpu['device']}"
              + (f" with {gpu['module']}.{gpu['param']}={gpu['value']}" if gpu.get("param") else "")
              + (f"; {gpu['withheld']} must stay unloaded" if gpu.get("withheld") else ""))
    for note in plan["expect"]["notes"]:
        print(f"  note: {note}")
    return 0


def sandbox_engine(args, faults=None) -> tuple[E.Engine, S.System]:
    plan, bundle = load_plan(args.plan)
    system = S.sandbox(Path(args.sandbox), faults)
    return E.Engine(system, plan, bundle), system


def live_engine(args) -> tuple[E.Engine, S.System]:
    need(os.geteuid() == 0, "--live needs root (sudo)")
    need(sys.flags.isolated, "run with python3 -I -B")
    problems = live_code_ok()
    need(not problems, "unsafe tool copy:\n" + "\n".join(problems))
    plan, bundle = load_plan(args.plan)
    need(plan["tool_sha256"] == tool_digest(), "this tool is not the one the plan was made with")
    need(args.confirm == plan["id"][:12], f"confirm with --confirm {plan['id'][:12]} after reviewing the plan")
    need(not plan.get("experimental") or getattr(args, "action", None) not in ("install", "arm") or
         getattr(args, "experimental", False),
         f"this plan uses the experimental policy {plan['policy']} (on HOLD): add --experimental to install or arm")
    need(S.efi_mount_ok(), "the ESP is not the internal vfat mounted at /boot/efi")
    os.umask(0o022)
    system = S.live()
    eng = E.Engine(system, plan, bundle)
    eng.raw_esp = S.open_esp
    return eng, system


def cmd_action(args) -> int:
    need(args.action != "raw-esp" or args.live, "raw-esp reads the partition: --live")
    if args.live:
        eng, system = live_engine(args)
    else:
        need(os.geteuid() != 0, "sandbox runs refuse root; use --live for the machine")
        need(args.sandbox, "give --sandbox DIR (or --live)")
        eng, system = sandbox_engine(args)
    with locked(system):
        if args.action == "status":
            for line in eng.assess().lines():
                print(line)
            if args.gates:
                print_checks(eng.gates(args.gates))
            return 0
        if args.action == "gates":
            print_checks(eng.gates(args.phase))
            return 0
        if args.action == "raw-esp":
            S.flush_esp()
            fat, start = S.open_esp()
            state = eng.assess().state
            expect = ("armed" if state == "armed" else
                      "staged" if state in ("staged", "consumed", "trial-running") else "clean")
            rows = eng.verify_on_disk(fat, expect=expect, partition_start=start)
            print(f"FAT{fat.kind}, {fat.cluster_bytes}-byte clusters, partition at byte {start}; state {state}")
            print_checks(rows)
            return 0 if all(c.ok for c in rows) else 1
        result = {"install": eng.install, "arm": eng.arm, "disarm": eng.disarm,
                  "rollback": lambda: eng.rollback(force_modules=args.force_modules)}[args.action]()
        print(f"{args.action}: {result}")
        nxt = __import__("ktrial.aura", fromlist=["resolve"]).resolve(system.efi)
        print(f"next start: {nxt.summary()}")
    return 0


def cmd_check_candidate(args) -> int:
    from . import candidate as C
    loaded = (HOME / "research/loaded-modules-58.txt").read_text().split()
    base = Path(args.base_tree) if args.base_tree else None
    report = C.check_tree(Path(args.root), payload=Path(args.payload) if args.payload else None,
                          loaded=loaded, base_tree=base)
    for name, ok, block, detail in report["rows"]:
        print(f"{'OK  ' if ok else ('FAIL' if block else 'WARN')}  {name}: {detail}")
    m = report["facts"]["modules"]
    if "added_modules" in m:
        print(f"modules added vs base: {len(m['added_modules'])}, removed: {len(m['removed_modules'])}")
    print(f"{report['release']}: {report['verdict']}")
    if args.out:
        Path(args.out).write_text(pretty(dict(report, checked=now_utc(), root=str(Path(args.root).resolve()),
                                              payload=args.payload, base_tree=args.base_tree)))
        print(f"saved {args.out}")
    return 0 if report["verdict"] != "FAIL" else 1


def cmd_verify_boot(args) -> int:
    plan, bundle = load_plan(args.plan)
    system = S.live() if not args.sandbox else S.sandbox(Path(args.sandbox))
    eng = E.Engine(system, plan, bundle)
    rows, verdict = eng.verify_boot()
    print_checks(rows)
    print(verdict)
    if args.save:
        out = HOME / "evidence" / f"verify-boot-{plan['tag']}-{now_utc().replace(':', '')}.json"
        out.write_text(pretty({"plan": plan["id"], "verdict": verdict,
                               "rows": [[c.name, c.ok, c.block, c.detail] for c in rows]}))
        print(f"saved {out}")
    return 0 if verdict.startswith(("PLANNED", "CHECK")) else 1


def cmd_keep(args) -> int:
    """Inside a good guarded trial: hand the watchdog to systemd so the 15-minute auto-return stops."""
    eng, system = live_engine(args)
    need(eng.running() == "trial", "keep only applies inside the planned trial start")
    import subprocess
    subprocess.run(["/usr/bin/busctl", "set-property", "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
                    "org.freedesktop.systemd1.Manager", "RuntimeWatchdogUSec", "t", str(bc.KEEP_WATCHDOG_USEC)],
                   check=True, timeout=30, env={"PATH": "/usr/bin"})
    print("systemd now feeds the watchdog (60 s) for the rest of this start; the next restart is the default.")
    return 0


def dry_run(plan: dict, bundle: B.Bundle, world: str, keep: Path | None) -> dict:
    """The whole supervised sequence against a fresh sandbox; returns an evidence report."""
    tmp_root = HOME / "rehearsal/tmp"
    tmp_root.mkdir(parents=True, exist_ok=True)
    report = {"plan": plan["id"], "policy": plan["policy"], "world": world, "started": now_utc(), "steps": []}
    with tempfile.TemporaryDirectory(dir=tmp_root) as td:
        sb = Path(td) / "sandbox"
        facts = F.make_world(sb, world)
        need(sha256(facts["default"]) == plan["base"]["default_stage2_sha256"],
             "the sandbox default Stage 2 is not the plan's (use --world real for the eye71 plan)")
        system = S.sandbox(sb)
        eng = E.Engine(system, plan, bundle)
        known = F.known_kernels(facts["record"], bundle)
        efi0, root0 = V.snapshot(sb / "efi"), V.snapshot(sb / "root")

        def step(name, fn):
            out = fn()
            a = eng.assess()
            report["steps"].append({"step": name, "result": str(out), "state": a.state,
                                    "next_start": __import__("ktrial.aura", fromlist=["x"]).resolve(system.efi).summary()})
            print(f"  {name:<28} {str(out):<40} state={a.state}")
            return out

        step("gates (install)", lambda: sum(1 for c in eng.require("install") if c.ok))
        step("install", eng.install)
        step("install again (idempotent)", eng.install)
        step("power on: default", lambda: F.power_on(system, known).summary())
        step("arm", eng.arm)
        step("power on: trial", lambda: F.power_on(system, known).summary())
        rows, verdict = eng.verify_boot()
        report["verify_boot"] = {"verdict": verdict, "rows": [[c.name, c.ok, c.detail] for c in rows]}
        print(f"  verify-boot: {verdict}")
        step("power on: back to default", lambda: F.power_on(system, known).summary())
        step("rollback", eng.rollback)
        efi1 = V.snapshot(sb / "efi")
        root1 = {k: v for k, v in V.snapshot(sb / "root").items() if not k.startswith("var/")}
        report["efi_restored_exactly"] = efi1 == efi0
        report["root_restored_exactly_except_journal"] = root1 == {k: v for k, v in root0.items()
                                                                   if not k.startswith("var/")}
        report["journal"] = [e["event"] for e in eng.journal.events()]
        if keep:
            V_copy = Path(keep)
            need(not V_copy.exists(), f"{keep} exists")
            os.rename(sb, V_copy)
    report["finished"] = now_utc()
    report["ok"] = (report["efi_restored_exactly"] and report["root_restored_exactly_except_journal"] and
                    report["verify_boot"]["verdict"].startswith("PLANNED"))
    return report


def cmd_dry_run(args) -> int:
    need(os.geteuid() != 0, "dry runs refuse root")
    plan, bundle = load_plan(args.plan)
    need(bundle is not None, "the plan's bundle is missing")
    print(f"bundle: {bundle.verify()} files verified")
    report = dry_run(plan, bundle, args.world, Path(args.keep) if args.keep else None)
    out = HOME / "evidence" / f"dry-run-{plan['tag']}-{plan['policy']}-{args.world}-{plan['id'][:12]}.json"  # never overwrites
    out.write_text(pretty(report))
    print(f"dry run {'PASSED' if report['ok'] else 'FAILED'}; evidence {out}")
    return 0 if report["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    os.umask(0o077)
    ap = argparse.ArgumentParser(prog="ktrial", description=f"ktrial {VERSION}: one-shot kernel trials")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("bundle-71")
    p = sub.add_parser("bundle-package", help="signed upstream candidate -> bundles/eye<build>")
    p.add_argument("build", type=int, choices=(79, 84, 100))
    p = sub.add_parser("bundle-overlay", help="signed package + locally built modules -> lettered bundle")
    p.add_argument("build", type=int, choices=(71, 79, 84)); p.add_argument("overlay")
    p.add_argument("--slot", required=True); p.add_argument("--provenance", required=True)
    p = sub.add_parser("bundle-local", help="locally built kernel tree -> lettered local-build bundle")
    p.add_argument("tree"); p.add_argument("--slot", required=True); p.add_argument("--provenance", required=True)
    p = sub.add_parser("verify-bundle"); p.add_argument("bundle")
    p = sub.add_parser("plan"); p.add_argument("bundle"); p.add_argument("--policy", default="guarded",
                                                                          choices=sorted(bc.POLICIES))
    p.add_argument("--record", default="/etc/ilinux/update-v10.json"); p.add_argument("--out")
    p.add_argument("--allow-local", action="store_true", help="plan a local build (not signed by upstream)")
    p.add_argument("--experimental", action="store_true",
                   help="allow an experimental policy (guarded-legacy for build 84, on HOLD)")
    p = sub.add_parser("show"); p.add_argument("plan")
    p = sub.add_parser("dry-run"); p.add_argument("plan"); p.add_argument("--world", default="real",
                                                                           choices=("real", "synthetic"))
    p.add_argument("--keep")
    for action in ("status", "gates", "raw-esp", "install", "arm", "disarm", "rollback"):
        p = sub.add_parser(action); p.add_argument("plan")
        p.add_argument("--sandbox"); p.add_argument("--live", action="store_true"); p.add_argument("--confirm")
        p.add_argument("--experimental", action="store_true",
                       help="live install or arm of an experimental plan (undoing it never needs this)")
        p.set_defaults(action=action, force_modules=False, gates=None, phase="install")
        if action == "rollback":
            p.add_argument("--force-modules", action="store_true")
        if action == "status":
            p.add_argument("--gates", choices=("install", "arm", "disarm", "rollback"))
        if action == "gates":
            p.add_argument("--phase", default="install", choices=("install", "arm", "disarm", "rollback"))
    p = sub.add_parser("check-candidate"); p.add_argument("root"); p.add_argument("--payload")
    p.add_argument("--base-tree"); p.add_argument("--out")
    p = sub.add_parser("verify-boot"); p.add_argument("plan"); p.add_argument("--save", action="store_true")
    p.add_argument("--sandbox")
    p = sub.add_parser("keep"); p.add_argument("plan"); p.add_argument("--live", action="store_true")
    p.add_argument("--confirm")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "bundle-71":
            return cmd_bundle71(args)
        if args.cmd == "verify-bundle":
            return cmd_verify_bundle(args)
        if args.cmd == "bundle-package":
            return cmd_bundle_package(args)
        if args.cmd == "bundle-local":
            return cmd_bundle_local(args)
        if args.cmd == "bundle-overlay":
            return cmd_bundle_overlay(args)
        if args.cmd == "plan":
            return cmd_plan(args)
        if args.cmd == "show":
            return cmd_show(args)
        if args.cmd == "dry-run":
            return cmd_dry_run(args)
        if args.cmd == "verify-boot":
            return cmd_verify_boot(args)
        if args.cmd == "check-candidate":
            return cmd_check_candidate(args)
        if args.cmd == "keep":
            need(args.live, "keep is a live action: --live --confirm ID12")
            return cmd_keep(args)
        return cmd_action(args)
    except Refused as e:
        print(f"ktrial: {e}", file=sys.stderr)
        return 2
