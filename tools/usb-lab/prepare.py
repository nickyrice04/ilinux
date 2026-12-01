#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Prepare the two one-paste commands and private USB1 kit without contacting a target."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IMAGE = ROOT / "build/j716c-ram2-upstream-comparison/usb-stage1-layout-only.macho"
IMAGE_SHA = "69f90c75f7ba2bb201d90061b235e414db2aacbecd6d474e388afa8122ff9e59"
RAM2 = ROOT / "tools/ram2-enrollment"
STOCK_ARCHIVE = "ilinux-usb1-stock-v3.zip"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate_publisher(data):
    """Require the ARM64 executable's UUID without exposing its value."""
    if len(data) < 32:
        raise ValueError("Publisher header truncated")
    magic, cpu, _, kind, count, size, _, _ = struct.unpack_from("<8I", data)
    if (magic, cpu, kind) != (0xfeedfacf, 0x100000c, 2) or not 0 < count <= 128 or size > len(data) - 32:
        raise ValueError("Publisher must be a bounded ARM64 Mach-O executable")
    cursor, uuids = 32, 0
    for _ in range(count):
        if cursor + 8 > 32 + size:
            raise ValueError("Publisher load-command header truncated")
        command, length = struct.unpack_from("<II", data, cursor)
        if length < 8 or length % 8 or cursor + length > 32 + size:
            raise ValueError("Publisher load-command bounds")
        if command == 0x1b:
            if length != 24 or not any(data[cursor + 8:cursor + 24]):
                raise ValueError("Publisher UUID command malformed or zero")
            uuids += 1
        cursor += length
    if cursor != 32 + size or uuids != 1:
        raise ValueError("Publisher requires exactly one LC_UUID")


def build_publisher(output):
    # Keep the linker's default content-derived LC_UUID. Modern dyld rejects
    # the former -no_uuid build before it can enter the argument guard.
    subprocess.run(["/usr/bin/xcrun", "clang", "-arch", "arm64", "-mmacosx-version-min=13.0",
                    "-O2", "-Wall", "-Wextra", "-Werror",
                    str(HERE / "publish.c"), "-o", str(output)], check=True, timeout=30)
    validate_publisher(output.read_bytes())
    # No arguments: original C returns 2 before reaching renamex_np.
    probe = subprocess.run([str(output)], capture_output=True, timeout=5)
    if probe.returncode != 2 or probe.stdout or probe.stderr:
        raise ValueError("Publisher no-write launch probe failed")


def prepare(out):
    if out.parent != ROOT / "build" or out.resolve() != out:
        raise ValueError("Choose a new kit directory directly under build/")
    image = IMAGE.read_bytes()
    if len(image) != 153190400 or sha(image) != IMAGE_SHA:
        raise ValueError("First-stage identity mismatch")
    out.mkdir(mode=0o700)
    base = runpy.run_path(str(RAM2 / "prepare.py"))

    def render(name):
        return (base["render"](name).decode().replace("RAM2", "USB1").replace("ram2", "usb1")
                .replace(base["RAM2"], IMAGE_SHA))

    writer = render("enroll_recovery_v3.sh")
    writer_sha = sha(writer.encode())
    shared = writer[:writer.index("main() {")]
    stock = shared + f"WRITER_SHA='{writer_sha}'\n" + (HERE / "stock-body.sh").read_text()
    for script in (writer, stock):
        subprocess.run(["/bin/bash", "-n"], input=script.encode(), check=True)
    build_publisher(out / "publish")
    for name in ("classify.c", "build_classifier.py"):
        (out / name).write_text(render(name))
    builder = runpy.run_path(str(out / "build_classifier.py"))
    classifier = out / "classifier"
    builder["build"](classifier)
    helper_sha = sha((classifier / "usb1-classify").read_bytes())
    (out / "verify_selected.py").write_text(render("verify_selected.py").replace(base["M5_HELPER"], helper_sha))
    members = {"stage.sh": stock.encode(), "enroll.sh": writer.encode(),
               "publish": (out / "publish").read_bytes(), "usb1.macho": image}
    archive = out / STOCK_ARCHIVE
    with zipfile.ZipFile(archive, "x") as zipped:
        for name, data in members.items():
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            zipped.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    size = archive.stat().st_size
    kit_sha = sha(archive.read_bytes())
    # Input is opened by the desktop user. Only pinned archive members reach
    # root-owned scratch. No network, Xcode or Python on the stock Lab.
    shell = (
        'set -eu; umask 077; [ "$(/usr/bin/sw_vers -buildVersion)" = 26B131 ] && '
        '[ "$(/usr/sbin/diskutil info -plist / | /usr/bin/plutil -extract VolumeName raw -o - -)" = "iLinux Boot Lab" ] || exit 2; '
        't=$(/usr/bin/mktemp -d /private/tmp/ilinux-usb1.XXXXXXXX); '
        "trap \"/bin/rm -f -- \\\"$t/kit.zip\\\" \\\"$t/stage.sh\\\" \\\"$t/enroll.sh\\\" \\\"$t/usb1.macho\\\" \\\"$t/publish\\\"; /bin/rmdir -- \\\"$t\\\"\" EXIT; "
        f'/bin/dd bs=65536 count={size // 65536 + 2} of="$t/kit.zip" 2>/dev/null; '
        f'[ "$(/usr/bin/stat -f %z "$t/kit.zip")" = {size} ] && '
        f'[ "$(/sbin/sha256 -q "$t/kit.zip")" = {kit_sha} ] || exit 3; '
        'for f in stage.sh enroll.sh usb1.macho publish; do /usr/bin/unzip -p "$t/kit.zip" "$f" > "$t/$f"; done; '
        '/bin/chmod 700 "$t/publish"; /bin/bash "$t/stage.sh" --stage'
    )
    import shlex
    stock_command = "/usr/bin/sudo /bin/bash -c " + shlex.quote(shell) + f' < "$HOME/Downloads/{STOCK_ARCHIVE}"'
    recovery_command = (
        '(f="/Volumes/iLinux Boot Lab - Data/iLinux-USB1/enroll.sh"; '
        f'[ "$(/sbin/sha256 -q "$f")" = "{writer_sha}" ] && /bin/bash -n "$f" && '
        '/bin/bash "$f" --enroll-approved)'
    )
    for name, command in (("stock-command.txt", stock_command), ("recovery-command.txt", recovery_command)):
        subprocess.run(["/bin/bash", "-n", "-c", command], check=True)
        (out / name).write_text(command + "\n")
    for name in ("stage.sh", "enroll.sh"):
        (out / name).write_bytes(members[name])
    return {"kit_bytes":size, "kit_sha256":kit_sha, "writer_sha256":writer_sha,
            "classifier_sha256":helper_sha, "image_sha256":IMAGE_SHA, "staged":False, "installed":False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(json.dumps(prepare(parser.parse_args().output.absolute()), indent=2))
