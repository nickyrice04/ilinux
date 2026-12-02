#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the one-paste Recovery line and the corrected desktop readback. Contacts no target."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = HERE / "reenroll_recovery.sh"
MAX_BYTES = 20000
# The exact rendered readback that passed after the USB1 enrollment on December 1.
REVIEWED_VERIFIER = ROOT / "build/usb1-stock-lab-v1/verify_selected.py"
REVIEWED_VERIFIER_SHA = "4a6ec08e4fc2ed5819a21ca891116f0177c566ef13430d407e5f3bf870cbc2c0"
ENABLED_PHASE = b'return lab == "Permissive" and ctrr == "Enabled" and present and exact'
DISABLED_PHASE = b'return lab == "Permissive" and ctrr == "Disabled" and present and exact'


def command(commit):
    """The RAM1 v3 and RAM2 transport form, pinned to one commit and this script's digest."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Use the full lowercase commit that contains the reviewed script")
    data = SCRIPT.read_bytes()
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("Script exceeds the download cap")
    line = (
        "(t=$(/usr/bin/mktemp -t ilinux-usb1ctrr) || exit 1; trap '/bin/rm -f \"$t\"' EXIT; "
        f"/usr/bin/curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/tools/usb1-ctrr/reenroll_recovery.sh' && "
        f"[ \"$(/sbin/sha256 -q \"$t\")\" = '{hashlib.sha256(data).hexdigest()}' ] && /bin/bash -n \"$t\" || "
        "{ printf '%s\\n' 'USB1 CTRR download or verification failed. Stop here.' >&2; exit 1; }; "
        "/bin/bash \"$t\" --reenroll-approved)"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


def corrected_verifier(data, check_pin=True):
    """Change one expectation: the enrolled Lab must read Kernel CTRR Disabled."""
    if check_pin and hashlib.sha256(data).hexdigest() != REVIEWED_VERIFIER_SHA:
        raise ValueError("Reviewed readback source changed")
    if data.count(ENABLED_PHASE) != 1 or DISABLED_PHASE in data:
        raise ValueError("Expected exactly one enrolled-phase expectation")
    return data.replace(ENABLED_PHASE, DISABLED_PHASE)


def write_verifier(name):
    if not re.fullmatch(r"usb1-ctrr-[a-z0-9-]{1,40}", name):
        raise ValueError("Use a fresh usb1-ctrr-* directory name")
    destination = ROOT / "build" / name
    destination.mkdir(mode=0o700)
    data = corrected_verifier(REVIEWED_VERIFIER.read_bytes())
    with (destination / "verify_selected.py").open("xb") as output:
        output.write(data)
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("command").add_argument("commit")
    actions.add_parser("verifier").add_argument("directory_name")
    args = cli.parse_args()
    if args.action == "command":
        print(command(args.commit))
    else:
        print(write_verifier(args.directory_name))
