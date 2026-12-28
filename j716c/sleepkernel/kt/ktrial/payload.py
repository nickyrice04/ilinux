"""Build a trial bundle's payload (Image.gz, the j716s board tree, initramfs.cpio.gz) offline and unprivileged,
for a signed linux-aurora package or a local build. Generalizes kernel/prepare.py (build 71, 2026-12-17) and
uses the same pinned ilinux tools as the v10 updater (apply-v10 TOOLS: make_tree.py, fdt_read.py,
ilinux-ssd-install), loaded from ~/ilinux only when their sha256 matches the pin.

Never executes anything from a package; reads the running system only (build 58's module tree and board,
/etc/ilinux/update-v10.json, host programs for the initramfs). Writes only under the destination given.
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
import types
from pathlib import Path

from . import bootchain as bc
from . import bundle as B
from . import candidate as C
from . import services
from .common import Refused, need, project_root, sha256, sha256_file

PROJECT = project_root()
HOME = Path(__file__).resolve().parents[1]
KT = Path.home() / "ilinux"
UPDATER = Path("/usr/local/lib/ilinux/apply-v10")
UPDATER_SHA256 = "94776c94e6fedf53b226ad6d4c92aab0c7a170e4ef2a5f80cfa2e2161b857616"
RECORD = Path("/etc/ilinux/update-v10.json")
RECORD_SHA256 = "6aaeb500b6b214c86dfce4b83f3970d2c445976bff5bf4654e3348202b977347"
KEY = PROJECT / "parity/dist/aurora/aurora.key"
KEY_SHA256 = "61958de67d68a099bb73075da94b244223d811a80e65edd512403a147734236d"
BASE = Path("/usr/lib/modules") / services.BASE_RELEASE
BOARD = "dtbs/t6050-j716c.dtb"
DEFAULT_STAGE2 = PROJECT / "kernel/loaders-58-71/aurora/stage2.bin"   # owner's EFI readback, measured
MODULES = Path("usr/lib/modules")
MEMBER_MAX, TOTAL_MAX = 96 << 20, 800 << 20


def run(*args, **kw) -> str:
    return sp.check_output([str(a) for a in args], env={"PATH": "/usr/bin", "LC_ALL": "C"}, timeout=120,
                           **kw).decode()


def read_pinned(path: Path, pin: str) -> bytes:
    need(path.is_file() and not path.is_symlink(), f"expected a regular file: {path}")
    data = path.read_bytes()
    need(sha256(data) == pin, f"{path} is not the pinned file")
    return data


def load_tool(path: Path, pin: str) -> types.ModuleType:
    name = "ktrial_tool_" + path.stem.replace("-", "_").replace(".", "_")
    mod = types.ModuleType(name)
    mod.__file__ = str(path)
    sys.modules[name] = mod          # dataclasses resolve their module through sys.modules
    exec(compile(read_pinned(path, pin), str(path), "exec"), mod.__dict__)
    return mod


def tools() -> tuple[types.ModuleType, types.ModuleType, types.ModuleType]:
    updater = load_tool(UPDATER, UPDATER_SHA256)
    picked = []
    for name in ("make_tree.py", "fdt_read.py", "ilinux-ssd-install"):
        rel, pin = updater.TOOLS[name]
        picked.append(load_tool(KT / rel, pin))
    return picked[0], picked[1], picked[2]


def record() -> dict:
    return json.loads(read_pinned(RECORD, RECORD_SHA256))


# ------------------------------------------------------------------------------------------ packages
def verify_signature(pkg: Path, sig: Path) -> str:
    """gpgv against the pinned Aurora key; returns the VALIDSIG fingerprint (must be the publisher)."""
    read_pinned(KEY, KEY_SHA256)
    with tempfile.TemporaryDirectory(dir=HOME / "rehearsal/tmp") as td:
        os.chmod(td, 0o700)
        ring = Path(td) / "public.gpg"
        run("/usr/bin/gpg", "--batch", "--no-options", "--no-autostart", "--homedir", td, "--dearmor",
            "--output", ring, KEY)
        out = run("/usr/bin/gpgv", "--homedir", td, "--keyring", ring, "--status-fd", "1", sig, pkg, stderr=sp.PIPE)
    valid = [line.split() for line in out.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    need(len(valid) == 1 and B.PUBLISHER in (valid[0][2], valid[0][-1]), "package signature is not the publisher's")
    return B.PUBLISHER


def unpack(pkg: Path, root: Path, release: str) -> Path:
    """Stream the package's module tree (and .PKGINFO) into root; refuses links, devices, odd paths, sizes."""
    dest = root / MODULES / release
    prefix = f"{MODULES}/{release}/"
    total = 0
    with tarfile.open(pkg, "r|xz") as archive:
        for m in archive:
            if m.name == ".PKGINFO":
                need(m.isfile() and m.size < 1 << 20, ".PKGINFO")
                (root / ".PKGINFO").write_bytes(archive.extractfile(m).read())
                continue
            if not m.name.startswith(prefix):
                continue
            p = root / m.name
            total += m.size
            need(".." not in Path(m.name).parts and p.is_relative_to(dest) and total < TOTAL_MAX,
                 f"unexpected package path or size: {m.name}")
            if m.isdir():
                p.mkdir(parents=True, exist_ok=True)
                continue
            need(m.isfile() and m.size < MEMBER_MAX, f"unexpected member type or size: {m.name}")
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("xb") as f:
                shutil.copyfileobj(archive.extractfile(m), f)
    need((dest / BOARD).is_file() and (dest / "vmlinuz").is_file(), "package lacks the kernel or the board tree")
    return dest


# ---------------------------------------------------------------------------------------- board tree
def _handles(tree) -> dict:
    return {int.from_bytes(n.props["phandle"], "big"): k for k, n in tree.nodes.items() if "phandle" in n.props}


# Build 84's J716c tree wires CLKREQ# for both PCIe ports (aurora-silicon/linux #6512): the PCIe controller
# muxes pins 76/77 (no longer reserved) and both ports say supports-clkreq, which turns on ASPM L1/L1.x,
# Clock PM and REFCLK gating there (#6510, #6511). Accepted for exactly these packages and exactly this delta;
# everything else must still equal build 58's reviewed wiring (research/kernel-84-legacy.md section 4).
CLKREQ_PACKAGES = {"7.3.0-1-84-ARCH": "2285c4bd7eb19206a3eb2016bf52b745f15a194bc4bbb3b9c83cef2d8759773b",
                   "7.3.0-1-100-ARCH": "024a35aff0d13b1d52197acd82d6658579c84955886e3f409d5b82a032481751"}
# One local build may carry the same delta: summit/clk79, pinned by every input, so nothing else can use this path.
LOCAL_CLKREQ = {"7.3.0-1-79-clk1-ARCH": {
    "dtb": "5bcfc3c98ddeb637abfcd0bc14fcc4599182b58ca66c68198f99395126e62bc3",
    "vmlinuz": "35475b7f039842a88eef4ba78c545aad1638a903261657ba9470f050dd53bf4d",
    "config": "b82c459a070db3f73f80099db0015fe43f57888b204c1b91e9304b277d41f6fb",
    "patch": "7f5ad430294917b70cfced47734b7a276074c845f348ce9281d857631a801761",
    "base_package": "5e0762f460a45239fa3bf199d69f263c43e3ccee9b3008c40176af9f10b9d3a6"},
    "7.3.0-1-100-eye1-ARCH": {   # sleepkernel/: Aurora release/7.3.0-neo plus patches/eye1-on-neo.patch, built here 2026-12-27
    "dtb": "d6875abc53d5706c48f023b5effdb0c802e28cd010c02a17618d7130fc27c490",
    "vmlinuz": "750b7e17bf36234a71bc49654f267805fdf642f9a0433451c6ca28097ef64109",
    "config": "0119b4dacb16f7feaa9a43d7ec7f6d1c086e71ceea29a2e89d0fc12b7f4d540f",
    "patch": "ec32d5a3d1d6fe74f7e718d21c94ee47c23e8349eaee2adab298aa5f5dbbec4d",
    "base_package": "024a35aff0d13b1d52197acd82d6658579c84955886e3f409d5b82a032481751"}}
CLKREQ_PINS = {"wifi-clkreq-pins": 0x1004C, "sd-clkreq-pins": 0x1004D}
CLKREQ_RESERVED = [0, 76, 78, 2, 82, 24, 108, 26, 135, 1, 140, 81]


def clkreq_delta(m, tree) -> None:
    """The exact CLKREQ# wiring of CLKREQ_PACKAGES, and nothing more."""
    by_id = _handles(tree)
    pcie = tree.nodes[m.PCIE0]
    need(pcie.props.get("pinctrl-names") == b"default\0", "CLKREQ: pinctrl-names")
    groups = [by_id.get(ph) for ph in m.cells(pcie.props.get("pinctrl-0", b""))]
    need(len(groups) == 2 and all(groups), "CLKREQ: pinctrl-0")
    found = {g.rsplit("/", 1)[1]: tree.nodes[g].props for g in groups}
    need(set(found) == set(CLKREQ_PINS) and
         all(m.cells(found[n].get("pinmux", b"")) == [v] and set(found[n]) == {"pinmux", "phandle"}
             for n, v in CLKREQ_PINS.items()), "CLKREQ: pin groups")
    need(all(g.startswith(m.PINCTRL_AP + "/") for g in groups), "CLKREQ: pins on another controller")
    for port in ("pci@0,0", "pci@1,0"):
        need(tree.nodes[m.PCIE0 + "/" + port].props.get("supports-clkreq") == b"", f"CLKREQ: {port}")
    need(m.cells(tree.nodes[m.PINCTRL_AP].props["gpio-reserved-ranges"]) == CLKREQ_RESERVED,
         "CLKREQ: reserved pins differ beyond 76/77")


def sd_equivalent(m, reference, tree, clkreq: bool = False) -> None:
    """kernel/prepare.py: the SD port's wiring equals build 58's tree after resolving references. With
    clkreq, build 84's CLKREQ# delta (clkreq_delta) is checked on its own and set aside."""
    port = m.PCIE0 + "/pci@1,0"
    nodes = [m.PCIE0, port, port + "/mmc@0,0", m.DART_APCIE1, m.SMC_PCIO, *m.POWER_STATES.values()]
    aside = {(m.PCIE0, "pinctrl-0"), (m.PCIE0, "pinctrl-names"), (port, "supports-clkreq")} if clkreq else set()

    def normalized(t):
        by_id = _handles(t)
        props = {}
        for path in nodes:
            need(path in t.nodes, "missing SD component " + path)
            need(t.enabled(path), "disabled SD component " + path)
            for key, data in t.nodes[path].props.items():
                if (path, key) in aside:
                    continue
                refs = {"phandle": [0], "msi-parent": [0], "iommu-map": [1, 5], "post-init-providers": [0],
                        "pwren-gpios": [0], "reset-gpios": [0], "interrupt-map": [4, 13, 22, 31]}
                if key == "power-domains" and path != m.PCIE0:
                    refs[key] = range(len(data) // 4)
                if key in refs:
                    data = m.cells(data)
                    for i in refs[key]:
                        need(i < len(data) and data[i] in by_id, "invalid SD reference " + path + "/" + key)
                        data[i] = by_id[data[i]]
                props[path, key] = data
        return props
    need(normalized(tree) == normalized(reference), "SD controller, power, reset or interrupt wiring changed")
    if clkreq:
        clkreq_delta(m, tree)
    else:
        need(m.cells(tree.nodes[m.PINCTRL_AP].props["gpio-reserved-ranges"]) == m.AP_RESERVED[1],
             "SD reset pin reserved")
    need([v.name for v in tree.nodes[m.PCIE0].children] == ["pci@0,0", "pci@1,0"], "unexpected port count")


def gpu_shape(m, tree) -> None:
    by_id = _handles(tree)
    gpu, = [k for k in m.LOADER_ENABLED if "/gpu@" in k]
    paths = [by_id[int.from_bytes(tree.nodes[gpu].props[p], "big")]
             for p in ("operating-points-v2", "apple,afr-opp", "apple,cs-opp")]
    need(len(set(paths)) == 3, "overlapping GPU tables")
    for j, path in enumerate(paths):
        table = tree.nodes[path]
        need(len(table.children) == 14, "GPU operating point count")
        for opp in table.children:
            need(len(opp.props["opp-hz"]) == 8 and len(opp.props["opp-microvolt"]) == (4 if j else 16)
                 and (j or len(opp.props["opp-microvolt-sram"]) == 16), "GPU handoff voltage shape")


def cpu_shape(t) -> dict:
    groups = {}
    for name in ("mcluster", "pcluster"):
        table = t.nodes["/opp-table-" + name]
        cpus = sum(1 for k, v in t.nodes.items() if k.startswith("/cpus/cpu@") and
                   v.props.get("operating-points-v2") == table.props["phandle"])
        points = sorted((int.from_bytes(ch.props["opp-hz"], "big"), int.from_bytes(ch.props["opp-level"], "big"))
                        for ch in table.children)
        estimates = sum(int.from_bytes(ch.props.get("opp-microwatt", b""), "big") > 0 for ch in table.children)
        groups[name] = (cpus, points, estimates)
    return groups


def board_tree(m, f, source: bytes, reference: bytes, clkreq: bool = False) -> tuple[bytes, dict]:
    """The j716s tree v10's loader needs, from a candidate's upstream board, with the checks of
    kernel/prepare.py generalized: the CPU energy model may be present (71/73) or absent (58, 76+)."""
    ref = m.Tree(f, reference)
    t = m.Tree(f, source)
    need(t.compatible("/")[:2] == ["apple,j716c", "apple,t6050"], "wrong board")
    if sha256(source) == m.SOURCE_SHA256:
        # Build 58 has no SD port in the raw upstream tree. Only this exact
        # input can go through v10's pinned SD addition. Reproduce the whole
        # handoff byte for byte, then apply the same checks as for newer DTs.
        need(not clkreq, "CLKREQ# wiring is only accepted for the pinned packages")
        out, info = m.made(f, source, "j716s")
        need(out == reference, "build 58 SD handoff differs from v10")
        t = m.Tree(f, out)
        out = t.encode()
        need(out == reference, "build 58 DT round trip differs from v10")
    else:
        sd_equivalent(m, ref, t, clkreq)
        info = m.v8_and_power(t)
        engine, state = m.VARIANTS["j716s"]
        m.hdmi(t, engine, state)
        m.usb_c(t, engine)
        m.engines_for_aura(t)
        out = t.encode()
    again = m.Tree(f, out)
    need({k: n.props for k, n in again.nodes.items()} == {k: n.props for k, n in t.nodes.items()}, "DT round trip")
    sd_equivalent(m, ref, again, clkreq)
    gpu_shape(m, again)
    gpu_shape(m, ref)
    for path in [*m.LOADER_ENABLED, *m.ENGINES.values(), m.ATC3_PHY, m.ATC3_XBAR]:
        need(again.nodes[path].props.get("status") == m.DISABLED, "unexpected handoff " + path)
    need(again.enabled(m.SSD) and not any("apple,thunderbolt-drom" in n.props for n in again.nodes.values()),
         "SSD or DROM check failed")
    old, new = cpu_shape(ref), cpu_shape(again)
    summary = {}
    for group, (cpus, points, count) in new.items():
        need((cpus, points) == old[group][:2] and count in (0, len(points)), "CPU operating points changed")
        summary[group] = {"cpus": cpus, "states": len(points), "power_estimates": count}
    need(sum(g["cpus"] for g in summary.values()) == 18, "CPU count")
    info.update(source_sha256=sha256(source), output_sha256=sha256(out), cpu=summary,
                energy_model=all(g["power_estimates"] for g in summary.values()),
                clkreq="CLKREQ# on the Wi-Fi and SD ports (ASPM L1.x), as upstream wires it" if clkreq
                else "build 58's PCIe wiring (no CLKREQ#)")
    return out, info


# ------------------------------------------------------------------------------------------- ramdisk
def ramdisk(builder, root: Path, release: str, rec: dict) -> bytes:
    """kernel/prepare.py build_ramdisk: host binaries and libraries, the candidate's five root modules."""
    with tempfile.TemporaryDirectory(dir=HOME / "rehearsal/tmp") as td:
        work = Path(td)
        for link, target in builder.TOP_LINKS:
            (work / link).symlink_to(target)
        cache = {}
        for prog in builder.INITRAMFS_PROGRAMS:
            ldd = run("/usr/bin/ldd", prog)
            cache[str(work / prog[1:])] = ldd
            for path in [prog, *builder.libraries(prog, lambda _: ldd)]:
                real = builder.real_path("/", path)
                need(real.startswith(("usr/bin/", "usr/lib/")), "unexpected boot program")
                target = work / real
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    shutil.copyfile("/" + real, target)
                    shutil.copymode("/" + real, target)
                name = work / builder.normal(path)
                if name != target and not name.is_symlink():
                    name.symlink_to(os.path.relpath(target, name.parent))

        def show(name):
            return run("/usr/bin/modprobe", "-C", "/dev/null", "-d", root, "-S", release, "--show-depends", name)
        order = builder.module_order(root, release, show)
        need([Path(p).name for p, _ in order] == rec["initramfs_modules"], "root module dependencies changed")
        for path, opts in order:
            need(not opts and ".." not in Path(path).parts and path.startswith(f"/lib/modules/{release}/"),
                 "unexpected initramfs module")
            source = root / path.lstrip("/")
            need(source.resolve().is_relative_to((root / MODULES / release).resolve()), "module path escaped")
            target = work / path.lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)

        def resolve(name):
            return show(name).replace(str(root) + "/", str(work) + "/")
        data, mods = builder.build_initramfs(work, release, ldd=cache.__getitem__, show=resolve)
        need([Path(p).name for p in mods] == rec["initramfs_modules"], "wrong ramdisk modules")
        contents = run("/usr/bin/bsdtar", "-tf", "-", input=data).splitlines()
        init = run("/usr/bin/bsdtar", "-xOf", "-", "init", input=data)
        need(all(p.lstrip("/") in contents and "insmod " + p in init for p in mods) and "root=PARTUUID=" in init
             and "switch_root" in init and "dev/console" in contents, "incomplete ramdisk")
        return data


def image_gz(tree: Path) -> bytes:
    v = (tree / "vmlinuz").read_bytes()
    need(v[56:60] == b"ARMd" and b"Linux version " + tree.name.encode() + b" " in v, "unexpected arm64 image")
    return gzip.compress(v, compresslevel=9, mtime=0)


# ------------------------------------------------------------------------------------------- bundles
def build(dest: Path, *, slot: str, release: str, provenance: dict, root_from, clkreq: bool = False,
          policies: tuple[str, ...] = ("plain", "guarded")) -> B.Bundle:
    """Common path: root_from(work_root) fills work_root/usr/lib/modules/<release>; then payload, checks, bundle."""
    need(not os.path.lexists(dest), f"{dest} exists; bundles are immutable")
    B.check_identity(slot, release, provenance)
    rec = record()
    m, f, builder = tools()
    default = read_pinned(DEFAULT_STAGE2, rec["stage2_files"][rec["committed"]])
    (HOME / "rehearsal/tmp").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME / "rehearsal/tmp") as td:
        work = Path(td)
        root = work / "root"
        root.mkdir()
        tree = root_from(root)
        need(tree == root / MODULES / release and (tree / "modules.dep").is_file(), "module tree incomplete")
        (root / "lib").symlink_to("usr/lib")      # merged-usr view for modprobe -d, removed below
        reference = m.made(f, (BASE / BOARD).read_bytes(), "j716s")[0]
        need(sha256(reference) == rec["files"][bc.TREE], "build 58's tree no longer reproduces v10's")
        tree_bytes, board_info = board_tree(m, f, (tree / BOARD).read_bytes(), reference, clkreq)
        payload = work / "payload"
        payload.mkdir()
        (payload / "Image.gz").write_bytes(image_gz(tree))
        (payload / bc.TREE).write_bytes(tree_bytes)
        (payload / "initramfs.cpio.gz").write_bytes(ramdisk(builder, root, release, rec))
        (root / "lib").unlink()
        loaded = (HOME / "research/loaded-modules-58.txt").read_text().split()
        report = C.check_tree(root, payload=payload, loaded=loaded, base_tree=BASE)
        need(report["verdict"] != "FAIL", "candidate checks failed:\n" + "\n".join(
            f"  {r[0]}: {r[3]}" for r in report["rows"] if not r[1] and r[2]))
        unsigned = set(report["facts"]["modules"]["unsigned"])
        if provenance["kind"] == "upstream-signed":
            need(not unsigned, f"a signed package with unsigned modules: {sorted(unsigned)[:5]}")
        elif provenance.get("variant") == "module-overlay":
            replaced = {m["path"] for m in provenance["replaced_modules"]}
            need(unsigned <= replaced, f"unsigned modules outside the overlay: {sorted(unsigned - replaced)[:5]}")
        prov = dict(provenance, board=board_info, candidate_verdict=report["verdict"],
                    candidate_warnings=[f"{r[0]}: {r[3]}" for r in report["rows"] if not r[1]],
                    pkginfo=report["facts"].get("pkginfo", []))
        return B.assemble(dest, slot=slot, release=release, payload_dir=payload, modules_dir=tree,
                          default_stage2=default, provenance=prov, policies=policies)


def from_package(dest: Path, pkg: Path, sig: Path, *, package_sha256: str, release_tag: str, kernel_commit: str,
                 build_number: int) -> B.Bundle:
    """A signed linux-aurora package -> bundles/eye<build> (upstream-signed)."""
    got, _ = sha256_file(pkg)
    need(got == package_sha256, "package is not the pinned release asset")
    signer = verify_signature(pkg, sig)
    release = f"7.3.0-1-{build_number}-ARCH"
    provenance = {"kind": "upstream-signed", "package": pkg.name, "package_sha256": got,
                  "signature_sha256": sha256_file(sig)[0], "signer": signer, "release_tag": release_tag,
                  "kernel_commit": kernel_commit, "signature_checked_by": "ktrial.payload.verify_signature (gpgv)"}
    clkreq, policies = package_options(release, got)
    return build(dest, slot=f"aurora/eye{build_number}", release=release, provenance=provenance,
                 root_from=lambda root: unpack(pkg, root, release), clkreq=clkreq, policies=policies)


def package_options(release: str, package_sha256: str) -> tuple[bool, tuple[str, ...]]:
    """(accept upstream's CLKREQ# wiring, loaders) for a signature-verified package. Build 84's pinned package:
    CLKREQ# as upstream wires it, and only the guarded-legacy loader, which keeps drm/asahi and so today's
    Mesa (its drm/aurora needs Mesa 27). Every other package: build 58's wiring, plain and guarded."""
    if CLKREQ_PACKAGES.get(release) == package_sha256 == bc.LEGACY_GPU_RELEASES.get(release):
        return True, ("guarded-legacy",)
    if release in bc.NEW_GPU_RELEASES:
        need(CLKREQ_PACKAGES.get(release) == package_sha256, f"{release}: not the reviewed package")
        return True, ("guarded", "guarded-sep")
    return False, ("plain", "guarded", "guarded-sep") if release == "7.3.0-1-79-ARCH" else ("plain", "guarded")


def from_overlay(dest: Path, build_number: int, overlay: Path, *, slot: str, provenance: dict) -> B.Bundle:
    """The signed package for build_number with locally built modules laid over it (same release and vermagic).
    overlay mirrors the module tree (e.g. kernel/drivers/media/platform/apple/avd/apple-avd.ko); each file must
    replace a packaged module or go under updates/. The kernel image and every other packaged file stay the
    signed bytes; depmod (host /usr/bin/depmod, private root only) refreshes the module index."""
    c = CANDIDATES[build_number]
    name = f"linux-aurora-7.3.0.aurora1-{build_number}-aarch64.pkg.tar.xz"
    folder = c.get("folder", HOME / f"upstream/pkg-{build_number}")
    pkg, sig = folder / name, folder / (name + ".sig")
    need(sha256_file(pkg)[0] == c["package_sha256"], "package is not the pinned release asset")
    verify_signature(pkg, sig)
    release = f"7.3.0-1-{build_number}-ARCH"
    files = sorted(q for q in overlay.rglob("*") if not q.is_dir())
    need(files and all(q.is_file() and not q.is_symlink() and q.name.endswith(".ko") for q in files),
         "the overlay holds only regular .ko files")
    replaced = [{"path": str(q.relative_to(overlay)), "sha256": sha256_file(q)[0]} for q in files]
    prov = dict(provenance, kind="local-build", variant="module-overlay", base_release=release,
                base_package_sha256=c["package_sha256"], signed_by_upstream=False, replaced_modules=replaced,
                kernel_image_sha256="(set after unpacking)")

    def root_from(root: Path) -> Path:
        tree = unpack(pkg, root, release)
        prov["kernel_image_sha256"] = sha256_file(tree / "vmlinuz")[0]
        for item in replaced:
            rel = Path(item["path"])
            need(".." not in rel.parts and not rel.is_absolute(), f"overlay path {rel}")
            target = tree / rel
            need(target.is_file() or rel.parts[0] == "updates", f"{rel} replaces no packaged module")
            item["upstream_sha256"] = sha256_file(target)[0] if target.is_file() else None
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(overlay / rel, target)
        run("/usr/bin/depmod", "-b", root, release)
        need((tree / "modules.dep").is_file(), "depmod produced no index")
        return tree
    bundle = build(dest, slot=slot, release=release, provenance=prov, root_from=root_from)
    return bundle


def from_local(dest: Path, tree: Path, *, slot: str, provenance: dict) -> B.Bundle:
    """A locally built kernel + module tree (tree = <its root>/usr/lib/modules/<release>, with vmlinuz, config,
    dtb-abi, dtbs/, modules.* from depmod) -> a local-build bundle. The provenance file must name the base
    package, source commit, patches, config and builder; see README 'Local builds'."""
    release = tree.name
    need(provenance.get("kind") == "local-build" and provenance.get("variant") == "full",
         "a locally compiled kernel needs provenance kind local-build, variant full")

    def copy(root: Path) -> Path:
        target = root / MODULES / release
        shutil.copytree(tree, target, symlinks=True)
        for p in target.rglob("*"):
            need(not p.is_symlink(), f"link in the local module tree: {p}")
        return target
    clkreq, policies = local_options(tree, provenance)
    return build(dest, slot=slot, release=release, provenance=provenance, root_from=copy, clkreq=clkreq, policies=policies)


def local_options(tree: Path, provenance: dict) -> tuple[bool, tuple[str, ...]]:
    """(accept the CLKREQ# wiring, loaders) for a local build: only the pinned one, and never a plain loader for it."""
    pin = LOCAL_CLKREQ.get(tree.name)
    if pin is None:
        return False, ("plain", "guarded")
    got = {"dtb": sha256_file(tree / BOARD)[0], "vmlinuz": sha256_file(tree / "vmlinuz")[0], "config": sha256_file(tree / "config")[0],
           "patch": provenance["patches"][0]["sha256"] if len(provenance.get("patches", [])) == 1 else None,
           "base_package": provenance.get("base_package_sha256")}
    need(got == pin, f"{tree.name} is not the reviewed build: " + ", ".join(k for k in pin if got[k] != pin[k]))
    return True, ("guarded", "guarded-sep")


# Release assets checked 2026-12-21 (upstream/2026-12-21-releases; same digest on every tag that carried them).
CANDIDATES = {
    71: {"tag": "testing-20261216.9", "kernel_commit": "e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0",
         "package_sha256": "ce23e7f2acf22330a03954ee65a595a7e5cf1fa4800fead7d2303ae496db5d40",
         "folder": PROJECT / "kernel/downloads"},
    79: {"tag": "testing-20261220.2", "kernel_commit": "eaa4888ea110be7d054c0d8c04de44b90971fc0d",
         "package_sha256": "5e0762f460a45239fa3bf199d69f263c43e3ccee9b3008c40176af9f10b9d3a6"},
    84: {"tag": "testing-20261221.5", "kernel_commit": "5d87fa79150ac61d161df0f5e2408d04d9a296c8",
         "package_sha256": "2285c4bd7eb19206a3eb2016bf52b745f15a194bc4bbb3b9c83cef2d8759773b"},
    # Release list of 2026-12-26 (next100/dl/github): same digest on all 15 tags since 20261224.9; pacman's signed database agrees.
    100: {"tag": "testing-20261225.10", "kernel_commit": "1ce5def3908e21552866975449f133e45f7e7183",
          "package_sha256": "024a35aff0d13b1d52197acd82d6658579c84955886e3f409d5b82a032481751",
          "folder": HOME.parent / "dl/pkg"},
}


def from_candidate(build_number: int, dest: Path | None = None) -> B.Bundle:
    c = CANDIDATES[build_number]
    name = f"linux-aurora-7.3.0.aurora1-{build_number}-aarch64.pkg.tar.xz"
    folder = c.get("folder", HOME / f"upstream/pkg-{build_number}")
    return from_package(dest or HOME / f"bundles/eye{build_number}", folder / name, folder / (name + ".sig"),
                        package_sha256=c["package_sha256"], release_tag=c["tag"], kernel_commit=c["kernel_commit"],
                        build_number=build_number)
