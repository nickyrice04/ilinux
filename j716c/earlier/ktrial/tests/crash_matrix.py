"""Exhaustive power-cut matrix for install, arm, disarm and rollback in sandbox worlds.

For every fault point an operation passes (counted by a recording run) and every action that applies
there (crash; torn data; rename not durable; both names present), the operation is cut at that point in a
fresh copy of the sandbox. Then the invariants are checked:
  I1  the next power-on starts the exact default build, or (only once our marker is armed) the exact
      planned trial; never a failed start, never anything else
  I2  after a trial start the following start is the exact default
  I3  the default Stage 2, the v10 payload and the other boot files are byte-identical throughout
  I4  re-running the interrupted operation (or rollback) finishes; rollback restores the EFI tree
      byte-for-byte and the root tree except for ktrial's journal
Usage: python3 -I -B tests/crash_matrix.py [--world synthetic|real] [--out evidence/...json]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

from ktrial import aura, fixture as F, engine as E, system as S, volume as V, bootchain as bc  # noqa: E402
from ktrial.common import PowerCut, Refused  # noqa: E402

ACTIONS = {"data": ["crash", "torn"], "renamed": ["crash", "crash-unrenamed", "crash-both"]}
PROTECTED = None  # filled per world: EFI paths that must never change


def clone(src: Path, dst: Path) -> None:
    subprocess.run(["/usr/bin/cp", "-a", "--reflink=auto", str(src), str(dst)], check=True)


def efi_protected(snap: dict) -> dict:
    keep = {}
    for k, v in snap.items():
        if k.startswith(("aurora/eye", "aurora/stage2-eye")) or k.startswith(bc.MARKER):
            continue
        keep[k] = v
    return keep


def root_view(snap: dict) -> dict:
    return {k: v for k, v in snap.items() if not k.startswith("var/")}


class World:
    def __init__(self, base: Path, kind: str, policy: str, bundle: Path | None = None):
        self.base = base
        self.template = base / "template"
        facts = F.make_world(self.template, kind)
        self.record, self.default = facts["record"], facts["default"]
        if kind == "real":
            from ktrial import bundle as B
            self.bundle = B.load(bundle or HERE / "bundles/eye71")
            self.bundle.verify()
        else:
            self.bundle = F.synthetic_bundle(base / "bundle", self.default)
        self.plan = E.make_plan(self.bundle, policy, self.record, "crash-matrix",
                                experimental=policy in bc.RESTRICTED_POLICIES)
        self.known = F.known_kernels(self.record, self.bundle)
        self.efi0 = V.snapshot(self.template / "efi")
        self.root0 = root_view(V.snapshot(self.template / "root"))
        self.counter = 0

    def fresh(self, setup: list[str]) -> Path:
        self.counter += 1
        dst = self.base / f"case{self.counter}"
        clone(self.template, dst)
        sysm = S.sandbox(dst)
        eng = E.Engine(sysm, self.plan, self.bundle)
        for step in setup:
            if step == "boot":
                F.power_on(sysm, self.known)
            else:
                getattr(eng, step)()
        return dst

    def engine(self, path: Path, faults: V.Faults | None = None) -> E.Engine:
        return E.Engine(S.sandbox(path, faults), self.plan, self.bundle)


def expect_start(world: World, start: aura.Start, allow_trial: bool) -> str | None:
    base = world.plan["base"]["measurements"]
    if start.kind == "default" and start.measurements == base and start.stage2 == bc.DEFAULT_STAGE2:
        return None
    if allow_trial and start.kind == "trial" and start.measurements == world.plan["expect"]["measurements"]:
        return None
    return f"unexpected next start: {start.summary()} {start.measurements}"


def run_case(world: World, setup: list[str], op: str, point: int, action: str) -> dict:
    path = world.fresh(setup)
    faults = V.Faults({point: action})
    eng = world.engine(path, faults)
    outcome = "completed"
    try:
        getattr(eng, op)()
    except PowerCut:
        outcome = "cut"
    except Refused as e:
        outcome = f"refused: {str(e).splitlines()[0]}"
    except OSError as e:
        outcome = f"oserror: {e}"
    problems = []
    sysm = S.sandbox(path)
    probe = E.Engine(sysm, world.plan, world.bundle)
    a = probe.assess()
    armed_ok = op in ("arm", "disarm", "rollback") and (setup and setup[-1] == "arm" or op == "arm")
    # I3: protected EFI content.
    if efi_protected(V.snapshot(path / "efi")) != efi_protected(world.efi0):
        problems.append("protected EFI files changed")
    if a.state == "foreign":
        problems.append(f"assessed foreign: {a.problems}")
    # I1/I2: simulate the next two starts on a copy, so the recovery below sees the cut state.
    sim = world.base / f"sim{world.counter}"
    clone(path, sim)
    simsys = S.sandbox(sim)
    first = F.power_on(simsys, world.known)
    err = expect_start(world, first, allow_trial=bool(armed_ok))
    if err:
        problems.append("I1 " + err)
    if first.kind == "trial":
        second = F.power_on(simsys, world.known)
        err = expect_start(world, second, allow_trial=False)
        if err:
            problems.append("I2 " + err)
    shutil.rmtree(sim)
    # I4: recovery. Re-run the operation, then roll back; both must finish and rollback must be exact.
    recover = world.engine(path)
    try:
        if op in ("install", "arm", "disarm"):
            getattr(recover, op)()
        recover.rollback()
        if V.snapshot(path / "efi") != world.efi0:
            problems.append("I4 rollback did not restore the EFI tree")
        if root_view(V.snapshot(path / "root")) != world.root0:
            problems.append("I4 rollback did not restore the root tree")
    except (Refused, OSError) as e:
        problems.append(f"I4 recovery failed: {str(e).splitlines()[0]}")
    shutil.rmtree(path)
    return {"op": op, "setup": setup, "point": point, "action": action, "outcome": outcome,
            "state_after_cut": a.state, "next_start": first.kind, "problems": problems}


def points(world: World, setup: list[str], op: str) -> list[tuple[int, str, str]]:
    path = world.fresh(setup)
    faults = V.Faults()
    getattr(world.engine(path, faults), op)()
    shutil.rmtree(path)
    return faults.log


class Deadline(Exception):
    pass


STAGED_TREE = re.compile(r"usr/lib/modules/\.ktrial-[0-9a-f]+-(partial|removing)/")


def stratify(log: list[tuple[int, str, str]]) -> list[tuple[int, str, str]]:
    """Every point outside the staged module tree (EFI files, marker, journal, the tree's own folder and its
    renames). Inside the tree, every point kind at its first, middle and last path: the thousands of module
    files go through identical code, so this keeps each kind of cut at three positions instead of all."""
    def inner(where: str) -> bool:
        return STAGED_TREE.match(where.split(" -> ")[0]) is not None
    paths: dict[str, list[str]] = {}
    for _, name, where in log:
        if inner(where):
            seen = paths.setdefault(name, [])
            if where not in seen:
                seen.append(where)
    keep = {(name, ps[i]) for name, ps in paths.items() for i in {0, len(ps) // 2, len(ps) - 1}}
    return [x for x in log if not inner(x[2]) or (x[1], x[2]) in keep]


def write_bytes() -> int:
    for line in Path("/proc/self/io").read_text().splitlines():
        if line.startswith("write_bytes:"):
            return int(line.split()[1])
    return -1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--world", default="synthetic", choices=("synthetic", "real"))
    ap.add_argument("--policy", default="guarded")
    ap.add_argument("--out", default=None)
    ap.add_argument("--limit", type=int, default=0, help="sample every Nth point (real world)")
    ap.add_argument("--strata", action="store_true",
                    help="every point outside the staged module tree; inside it each point kind at 3 positions")
    ap.add_argument("--tmp", default=os.environ.get("KTRIAL_TEST_TMP") or str(HERE / "rehearsal/tmp"),
                    help="scratch parent, e.g. /dev/shm (tmpfs: no storage writes)")
    ap.add_argument("--deadline", default=None, help="HH:MM local: start no case after it (evidence marked partial)")
    ap.add_argument("--bundle", default=None,
                    help="real world: the bundle to plan (default bundles/eye71), e.g. bundles/eye84 with "
                         "--policy guarded-legacy")
    args = ap.parse_args()
    if args.bundle and args.world != "real":
        ap.error("--bundle needs --world real")
    os.umask(0o077)
    tmp_root = Path(args.tmp)
    tmp_root.mkdir(parents=True, exist_ok=True)
    deadline = None
    if args.deadline:
        hh, mm = (int(x) for x in args.deadline.split(":"))
        lt = time.localtime()
        deadline = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mm, 0, 0, 0, -1))
    started, wb0 = time.time(), write_bytes()
    results: list[dict] = []

    def pick(log):
        if args.strata:
            return stratify(log)
        return [x for x in log if not args.limit or x[0] % args.limit == 0 or x[1] == "renamed"]

    def case(world, setup, op, n, action):
        if deadline is not None and time.time() >= deadline:
            raise Deadline
        results.append(run_case(world, setup, op, n, action))

    complete = True
    with tempfile.TemporaryDirectory(dir=tmp_root, prefix="ktrial-matrix-") as td:
        world = World(Path(td), args.world, args.policy, Path(args.bundle).resolve() if args.bundle else None)
        scenarios = [([], "install"), (["install"], "arm"), (["install", "arm"], "disarm"),
                     (["install", "arm"], "rollback"), (["install", "arm", "boot", "boot"], "rollback"),
                     (["install"], "rollback")]
        try:
            for setup, op in scenarios:
                log = points(world, setup, op)
                chosen = pick(log)
                for n, name, where in chosen:
                    for action in ACTIONS.get(name, ["crash"]):
                        case(world, setup, op, n, action)
                print(f"{'+'.join(setup) or 'fresh'} -> {op}: {len(log)} points, {len(chosen)} cut", flush=True)
            # Injected I/O errors at every point of install: must stop cleanly and leave a resumable state.
            log = points(world, [], "install")
            for n, name, where in [x for x in pick(log) if not args.limit or x[0] % args.limit == 0]:
                case(world, [], "install", n, "enospc")
            # Readback corruption: a flipped byte at each verification read must stop install before arming.
            for n, name, where in (stratify(log) if args.strata else log):
                if name == "dirsynced":
                    case(world, [], "install", n, "flip")
        except Deadline:
            complete = False
            print(f"deadline {args.deadline} reached; stopped after {len(results)} cases", flush=True)
    bad = [r for r in results if r["problems"]]
    from ktrial.cli import tool_digest
    summary = {"world": args.world, "policy": args.policy,
               "bundle": f"{getattr(world.bundle, 'slot', '?')} {getattr(world.bundle, 'release', '?')}",
               "cases": len(results), "failures": len(bad),
               "complete": complete, "sampling": "strata" if args.strata else (f"every {args.limit}th point"
                                                                                if args.limit else "all"),
               "scratch": subprocess.run(["/usr/bin/findmnt", "-no", "FSTYPE", "-T", str(tmp_root)],
                                         capture_output=True, text=True).stdout.strip() + f" {tmp_root}",
               "storage_write_bytes": write_bytes() - wb0,
               "seconds": round(time.time() - started, 1), "tool_sha256": tool_digest(),
               "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "by_scenario": {}, "outcomes": {}, "next_start": {}}
    for r in results:
        key = f"{'+'.join(r['setup']) or 'fresh'} -> {r['op']}"
        summary["by_scenario"][key] = summary["by_scenario"].get(key, 0) + 1
        summary["outcomes"][r["outcome"].split(":")[0]] = summary["outcomes"].get(r["outcome"].split(":")[0], 0) + 1
        summary["next_start"][r["next_start"]] = summary["next_start"].get(r["next_start"], 0) + 1
    print(json.dumps(summary, indent=1))
    for r in bad[:20]:
        print("FAIL", json.dumps(r))
    if args.out:
        Path(args.out).write_text(json.dumps({"summary": summary, "failures": bad, "cases": results}, indent=1) + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
