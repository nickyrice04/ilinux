#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Guest only: prove the rebuild matches the pinned kernel except for the Wi-Fi module.

The pinned Image and every other module must come out byte-identical, which shows that the
toolchain, configuration and source are the ones the running kernel was built from. Only then
is the rebuilt Wi-Fi module kept: same name, same version magic, same dependencies and the
same exported symbols as the module it replaces.
"""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def modinfo(path, field):
    return subprocess.run(["modinfo", "-F", field, str(path)], check=True, capture_output=True,
                          text=True).stdout.strip()


def symbols(path, defined):
    flags = ["--defined-only"] if defined else ["--undefined-only"]
    out = subprocess.run(["llvm-nm", *flags, "--format=just-symbols", str(path)], check=True,
                         capture_output=True, text=True).stdout.split()
    return sorted(set(out))


def exports(path):
    return [name[len("__ksymtab_"):] for name in symbols(path, True) if name.startswith("__ksymtab_")]


def main():
    pins_path, reference, kernel, modules, out = map(Path, sys.argv[1:6])
    pins = json.loads(pins_path.read_text())
    release = (kernel / "include/config/kernel.release").read_text().strip()
    root = modules / "lib/modules" / release
    image_same = sha((kernel / "arch/arm64/boot/Image").read_bytes()) == sha((reference / "Image").read_bytes())

    old = {}
    with tarfile.open(reference / "modules.PRIVATE.tar.gz", "r:gz") as tar:
        for member in tar.getmembers():
            if member.isfile():
                prefix = "lib/modules/" + release + "/"
                if not member.name.startswith(prefix):
                    raise SystemExit("unexpected reference member")
                old[member.name[len(prefix):]] = tar.extractfile(member).read()
    new = {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}
    differing = sorted(name for name in set(old) | set(new) if old.get(name) != new.get(name))
    module = pins["module"]
    if not image_same or differing != [module]:
        print(json.dumps({"image_identical": image_same, "differing": differing[:40],
                          "differing_count": len(differing)}, indent=2))
        raise SystemExit("rebuild does not match the pinned kernel apart from the Wi-Fi module")

    scratch = out.parent / "old-module.ko"
    scratch.write_bytes(old[module])
    fresh = root / module
    fields = {field: (modinfo(scratch, field), modinfo(fresh, field)) for field in
              ("name", "vermagic", "depends", "license", "alias")}
    for field, (before, after) in fields.items():
        if before != after:
            raise SystemExit("module field changed: " + field)
    if exports(scratch) != exports(fresh):
        raise SystemExit("module exports changed")
    # Every symbol the new module needs comes from the kernel or a module it already depends on.
    provided = set()
    for line in (kernel / "Module.symvers").read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and (parts[2] == "vmlinux" or parts[2].split("/")[-1] in
                                fields["depends"][1].split(",")):
            provided.add(parts[1])
    needed = symbols(fresh, False)
    missing = [name for name in needed if name not in provided and not name.startswith("__")]
    if missing:
        raise SystemExit("unresolved symbols: " + ",".join(missing[:10]))
    added = sorted(set(needed) - set(symbols(scratch, False)))
    scratch.unlink()
    shutil.copyfile(fresh, out / "apple_centauri_t6050.ko")
    report = {
        "schema": "ilinux101-centauri-wifi-module-v1", "native_tested": False,
        "release": release, "image_identical_to_pinned": True,
        "other_files_identical": len(new) - 1, "replaced": module,
        "module": {"bytes": len(new[module]), "sha256": sha(new[module])},
        "replaced_module_sha256": sha(old[module]),
        "vermagic": fields["vermagic"][1], "depends": fields["depends"][1],
        "exports_unchanged": True, "new_undefined_symbols": added,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
