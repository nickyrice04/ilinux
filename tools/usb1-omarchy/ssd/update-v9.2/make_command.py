#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the one-paste lines that run apply-update on the system installed on the SSD.

  python3 -I -B tools/usb1-omarchy/ssd/update-v9.2/make_command.py <commit> <variant> > tools/usb1-omarchy/ssd/update-v9.2/update-<variant>-command.txt
  python3 -I -B tools/usb1-omarchy/ssd/update-v9.2/make_command.py <commit> --revert > tools/usb1-omarchy/ssd/update-v9.2/revert-command.txt

Each line downloads apply-update from that commit and checks its SHA-256 and syntax. An update
line runs it with the same commit and a variant: it downloads the tree maker from that commit,
checks it against its pin and makes that variant's tree from the installed v9.1 tree. The revert
line runs it with --revert, which puts v9.1's tree back.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "apply-update"
PATH = "tools/usb1-omarchy/ssd/update-v9.2/apply-update"
MAX_BYTES = 30000


def variants(script=SCRIPT):
    return re.findall(r'^\s+"([a-z]+)\|[0-9a-f]{64}"$', script.read_text(), re.M)


def command(commit, action, script=SCRIPT):
    """ACTION is a variant of the script's VARIANTS, or --revert."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("use the full lowercase commit that holds v9.2")
    if action != "--revert" and action not in variants(script):
        raise ValueError("unknown variant " + repr(action))
    data = script.read_bytes()
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("script exceeds the download cap")
    run = "--revert" if action == "--revert" else f"{commit} {action}"
    line = (
        "(t=$(mktemp) || exit 1; trap 'rm -f \"$t\"' EXIT; "
        f"curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/{PATH}' && "
        f"[ \"$(sha256sum \"$t\" | cut -d' ' -f1)\" = '{hashlib.sha256(data).hexdigest()}' ] && bash -n \"$t\" || "
        "{ printf '%s\\n' 'v9.2 update download or verification failed. Stop here.' >&2; exit 1; }; "
        f"sudo bash \"$t\" {run})"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    print(command(sys.argv[1], sys.argv[2]))
