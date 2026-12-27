"""Candidate bundles: an immutable, hash-manifested copy of everything one trial would write.

Layout of bundles/<name>/:
  bundle.json                      manifest (schema ktrial-bundle-1), provenance and every file's sha256/size
  efi/<slot>/{Image.gz, t6050-j716c-j716s.dtb, initramfs.cpio.gz}
  loaders/<policy>.bin             trial Stage 2 per command-line policy (target: aurora/stage2-<slot>.bin)
  root/usr/lib/modules/<release>/  the module tree for /usr/lib/modules/<release>

Bundles are created with reflink copies on btrfs where possible, so later edits to the source folders
cannot reach them; every consumer re-hashes what it reads anyway.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from . import bootchain as bc
from .common import Refused, canonical, need, now_utc, sha256, sha256_file

SCHEMA = "ktrial-bundle-1"
PUBLISHER = "A33623FB30665BEFAA0FFB6DE35EC749219B20F7"   # Aurora Silicon ALARM packages (parity/dist/aurora)
# Every bundle says where its kernel came from; tools print it and the plan carries it.
#   upstream-signed: a linux-aurora package whose detached signature verified against the pinned publisher key.
#   local-build:     built on this machine (patched source); never signed by upstream. Its release must carry a
#                    local tag and its slot a letter suffix (aurora/eye79d), so it cannot be confused with, or
#                    overwrite, signed upstream files; plans for it need an explicit --allow-local.
PROVENANCE_REQUIRED = {
    "upstream-signed": ("package", "package_sha256", "signature_sha256", "signer", "release_tag", "kernel_commit"),
    "local-build": ("variant", "base_release", "base_package_sha256", "source", "source_commit", "patches",
                    "builder", "signed_by_upstream"),
}
# local-build variants:
#   full            a locally compiled kernel and module tree; release tagged (7.3.0-1-79-dart1-ARCH); needs
#                   config_sha256.
#   module-overlay  the signed upstream kernel image and module tree with named modules replaced by local builds
#                   (same release, same vermagic). The bundle builder checks that the kernel image and every other
#                   module file are byte-identical to the signed package and lists each replaced file.
LOCAL_VARIANTS = ("full", "module-overlay")


def _copy_file(src: Path, dst: Path) -> None:
    """Reflink when the filesystem can (btrfs), else a plain copy. Never follows links."""
    need(stat.S_ISREG(os.lstat(src).st_mode), f"not a regular file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, "rb") as a, open(dst, "xb") as b:
        try:
            import fcntl
            FICLONE = 0x40049409
            fcntl.ioctl(b.fileno(), FICLONE, a.fileno())
        except OSError:
            shutil.copyfileobj(a, b, 1 << 20)
    os.chmod(dst, 0o600)


def inventory(base: Path) -> dict[str, list]:
    """{relative path: [sha256, size]} for every regular file; refuses links and special files.
    Directories are implied by file paths; empty directories are recorded as {path/: ['dir', 0]}."""
    out: dict[str, list] = {}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames.sort()
        for name in dirnames:
            full = Path(dirpath) / name
            need(stat.S_ISDIR(os.lstat(full).st_mode), f"link or special entry {full}")
            if not os.listdir(full):
                out[str(full.relative_to(base)) + "/"] = ["dir", 0]
        for name in sorted(filenames):
            full = Path(dirpath) / name
            need(stat.S_ISREG(os.lstat(full).st_mode), f"link or special entry {full}")
            digest, size = sha256_file(full)
            out[str(full.relative_to(base))] = [digest, size]
    return out


def tree_digest(files: dict[str, list]) -> str:
    return sha256(canonical(files))


@dataclass
class Bundle:
    base: Path
    meta: dict

    @property
    def slot(self) -> str:
        return self.meta["slot"]

    @property
    def release(self) -> str:
        return self.meta["release"]

    @property
    def stage2_target(self) -> str:
        return bc.stage2_name(self.slot)

    def efi_files(self) -> dict[str, list]:
        """EFI path -> [sha256, size] for the three payload files (loader excluded)."""
        return {f"{self.slot}/{name}": self.meta["files"][f"efi/{self.slot}/{name}"] for name in bc.PAYLOAD}

    def payload(self) -> dict[str, bytes]:
        return {name: self.read(f"efi/{self.slot}/{name}") for name in bc.PAYLOAD}

    def loader(self, policy: str) -> bytes:
        return self.read(f"loaders/{policy}.bin")

    def module_files(self) -> dict[str, list]:
        prefix = f"root/usr/lib/modules/{self.release}/"
        return {k[len(prefix):]: v for k, v in self.meta["files"].items() if k.startswith(prefix)}

    def path(self, rel: str) -> Path:
        need(rel in self.meta["files"], f"{rel} is not in the bundle")
        return self.base / rel

    def read(self, rel: str) -> bytes:
        data = self.path(rel).read_bytes()
        need([sha256(data), len(data)] == self.meta["files"][rel], f"bundle file {rel} changed")
        return data

    def verify(self) -> int:
        """Re-hash every file and require the exact file set. Returns the number of files."""
        found = inventory(self.base)
        found.pop("bundle.json", None)
        need(found == self.meta["files"], "bundle content differs from its manifest")
        need(sha256(canonical(self.meta["files"])) == self.meta["files_sha256"], "bundle manifest digest")
        return len(found)


def load(base: Path, expect_sha256: str | None = None) -> Bundle:
    raw = (Path(base) / "bundle.json").read_bytes()
    if expect_sha256 is not None:
        need(sha256(raw) == expect_sha256, "bundle.json is not the reviewed one")
    meta = json.loads(raw)
    need(meta.get("schema") == SCHEMA, "unknown bundle schema")
    check_identity(meta["slot"], meta["release"], meta.get("provenance", {}))
    return Bundle(Path(base), meta)


def check_identity(slot: str, release: str, provenance: dict) -> str:
    """Slot, release and provenance must agree; returns the provenance kind."""
    kind = provenance.get("kind")
    need(kind in PROVENANCE_REQUIRED, f"bundle provenance kind {kind!r} unknown")
    missing = [k for k in PROVENANCE_REQUIRED[kind] if provenance.get(k) in (None, "")]
    need(not missing, f"{kind} provenance lacks {', '.join(missing)}")
    need(bc.SLOT.fullmatch(slot) is not None, f"slot {slot!r}")
    build = slot.split("eye", 1)[1]
    if kind == "upstream-signed":
        need(bc.RELEASE.fullmatch(release) is not None and build.isdigit(),
             "an upstream-signed bundle uses an upstream release and a plain slot (aurora/eye<build>)")
        need(provenance["signer"] == PUBLISHER, "upstream-signed bundles name the pinned publisher")
    else:
        variant = provenance["variant"]
        need(variant in LOCAL_VARIANTS, f"local variant {variant!r}")
        need(build[-1:].isalpha(), "a local build needs a lettered slot (aurora/eye79d)")
        need(provenance["signed_by_upstream"] is False, "a local build is not signed by upstream")
        if variant == "full":
            need(bc.LOCAL_RELEASE.fullmatch(release) is not None and provenance["base_release"] != release
                 and provenance.get("config_sha256"),
                 "a full local build needs a tagged release (7.3.0-1-79-<tag>-ARCH) and its config_sha256")
        else:
            need(bc.RELEASE.fullmatch(release) is not None and provenance["base_release"] == release and
                 provenance.get("replaced_modules") and provenance.get("kernel_image_sha256"),
                 "a module overlay keeps the signed release and lists replaced_modules and kernel_image_sha256")
    need(build.rstrip("abcdefghijklmnopqrstuvwxyz") == release.split("-")[2],
         "slot number does not match the kernel build")
    return kind


def describe(meta: dict) -> str:
    p = meta.get("provenance", {})
    if p.get("kind") == "upstream-signed":
        return (f"upstream-signed: {p['package']} (sha256 {p['package_sha256'][:16]}), signer {p['signer'][-16:]}, "
                f"{p['release_tag']}, linux {p['kernel_commit'][:12]}")
    if p.get("kind") == "local-build" and p.get("variant") == "module-overlay":
        return (f"LOCAL MODULE OVERLAY on the signed {p['base_release']} kernel (image unchanged): "
                f"{', '.join(Path(m['path']).name for m in p['replaced_modules'])} replaced, "
                f"{len(p['patches'])} patch(es), source {p['source_commit'][:12]}, built by {p['builder']}")
    if p.get("kind") == "local-build":
        return (f"LOCAL BUILD, not signed by upstream: {meta['release']} from {p['base_release']} + "
                f"{len(p['patches'])} patch(es), source {p['source_commit'][:12]}, built by {p['builder']}")
    return "unknown provenance"


def assemble(dest: Path, *, slot: str, release: str, payload_dir: Path, modules_dir: Path,
             default_stage2: bytes, provenance: dict, policies: tuple[str, ...] = ("plain", "guarded")) -> Bundle:
    """Create a new bundle directory (must not exist) from verified inputs."""
    need(not os.path.lexists(dest), f"{dest} exists; bundles are immutable")
    check_identity(slot, release, provenance)
    work = dest.with_name(dest.name + ".partial")
    if os.path.lexists(work):
        shutil.rmtree(work)
    work.mkdir(mode=0o700)
    for name in bc.PAYLOAD:
        _copy_file(payload_dir / name, work / "efi" / slot / name)
    for dirpath, dirnames, filenames in os.walk(modules_dir):
        dirnames.sort()
        rel = Path(dirpath).relative_to(modules_dir)
        for name in dirnames:
            need(stat.S_ISDIR(os.lstat(Path(dirpath) / name).st_mode), "link in module tree")
            (work / "root/usr/lib/modules" / release / rel / name).mkdir(parents=True, exist_ok=True)
        for name in filenames:
            _copy_file(Path(dirpath) / name, work / "root/usr/lib/modules" / release / rel / name)
    (work / "loaders").mkdir()
    for policy in policies:
        allowed = bc.RESTRICTED_POLICIES.get(policy)
        need(allowed is None or (provenance.get("kind") == "upstream-signed" and
                                 allowed.get(release) == provenance.get("package_sha256")),
             f"the {policy} loader is only for the signed packages of {', '.join(sorted(allowed or {}))}")
        (work / "loaders" / f"{policy}.bin").write_bytes(bc.derive_trial(default_stage2, slot, policy))
    files = inventory(work)
    meta = {"schema": SCHEMA, "slot": slot, "release": release, "created": now_utc(),
            "default_stage2_sha256": sha256(default_stage2), "policies": list(policies),
            "provenance": provenance, "files": files, "files_sha256": sha256(canonical(files)),
            "module_tree_sha256": tree_digest({k: v for k, v in files.items()
                                               if k.startswith(f"root/usr/lib/modules/{release}/")})}
    (work / "bundle.json").write_bytes(json.dumps(meta, indent=1, sort_keys=True).encode() + b"\n")
    for dirpath, dirnames, filenames in os.walk(work):
        os.chmod(dirpath, 0o700)
    os.rename(work, dest)
    bundle = load(dest)
    bundle.verify()
    return bundle


def from_trial71(project: Path, dest: Path) -> Bundle:
    """Bundle the build 71 candidate exactly as the previous worker prepared and verified it
    (kernel/trial-71, manifest pinned) with the EFI readback copy of the default Stage 2."""
    kernel = project / "kernel"
    manifest_raw = (kernel / "trial-71/manifest.json").read_bytes()
    need(sha256(manifest_raw) == TRIAL71["manifest_sha256"], "kernel/trial-71/manifest.json is not the pinned one")
    manifest = json.loads(manifest_raw)
    report_raw = (kernel / "trial-71/report.json").read_bytes()
    need(sha256(report_raw) == manifest["report.json"], "trial-71 report changed")
    report = json.loads(report_raw)
    need(report["new"] == TRIAL71["release"] and report["package"] == TRIAL71["package_sha256"], "report identity")
    # Re-hash the parts we take: the eye71 payload and the 71 module tree.
    taken = {k: v for k, v in manifest.items()
             if k.startswith("aurora/eye71/") or k.startswith(f"root/usr/lib/modules/{TRIAL71['release']}/")}
    for rel, digest in taken.items():
        need(sha256_file(kernel / "trial-71" / rel)[0] == digest, f"trial-71 file changed: {rel}")
    need({f"aurora/eye71/{n}": manifest[f"aurora/eye71/{n}"] for n in bc.PAYLOAD} ==
         {f"aurora/eye71/{n}": report["payload"][TRIAL71["release"]][n] for n in bc.PAYLOAD}, "payload vs report")
    default = (kernel / "loaders-58-71/aurora/stage2.bin").read_bytes()
    need(sha256(default) == report["observed_stage2"] == TRIAL71["default_stage2_sha256"],
         "the EFI readback copy of the default Stage 2 is not the measured one")
    provenance = {"kind": "upstream-signed", "signer": PUBLISHER,
                  "signature_sha256": TRIAL71["signature_sha256"],
                  "signature_checked_by": "kernel/prepare.py authenticate() (gpgv, pinned key 61958de6...)",
                  "source": "kernel/trial-71 (prepared and verified 2026-12-17)",
                  "trial_manifest_sha256": TRIAL71["manifest_sha256"], "report_sha256": sha256(report_raw),
                  "package": TRIAL71["package"], "package_sha256": TRIAL71["package_sha256"],
                  "release_tag": TRIAL71["tag"], "kernel_commit": TRIAL71["kernel_commit"],
                  "board_output_sha256": report["board"]["output_sha256"],
                  "default_stage2_source": "kernel/loaders-58-71/aurora/stage2.bin (owner EFI readback)"}
    return assemble(dest, slot="aurora/eye71", release=TRIAL71["release"],
                    payload_dir=kernel / "trial-71/aurora/eye71",
                    modules_dir=kernel / "trial-71/root/usr/lib/modules" / TRIAL71["release"],
                    default_stage2=default, provenance=provenance)


TRIAL71 = {
    "manifest_sha256": "5ad950899f8b748a8f72cc7722b118635f802a1211c7ef1dc7bf55eb4d36ddd0",
    "release": "7.3.0-1-71-ARCH",
    "package": "linux-aurora-7.3.0.aurora1-71-aarch64.pkg.tar.xz",
    "package_sha256": "ce23e7f2acf22330a03954ee65a595a7e5cf1fa4800fead7d2303ae496db5d40",
    "tag": "testing-20261216.9",
    "kernel_commit": "e5ad5200035c3c17ee2f90e7a7be6af5b41b91c0",
    "signature_sha256": "f24174d46056ec14f072a7bc4e0f77d4217432ea493bad2af01115ff73b710e9",
    "default_stage2_sha256": "0449c2c5e110719b6e8b64f2d3946435a694f6e60b1e294603806a812509ade7",
}
