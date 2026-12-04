#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the one-paste lines that run apply-update on the system installed on the SSD.

  python3 -I -B tools/usb1-omarchy/ssd/update-v9.1/make_command.py <commit> > tools/usb1-omarchy/ssd/update-v9.1/update-command.txt
  python3 -I -B tools/usb1-omarchy/ssd/update-v9.1/make_command.py --revert <commit> > tools/usb1-omarchy/ssd/update-v9.1/revert-command.txt

Each line downloads apply-update from that commit and checks its SHA-256 and syntax. The update
line runs it with the same commit, from which it downloads v9.1's files and checks each against
its own pin; the revert line runs it with --revert, which puts the v9 files back.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "apply-update"
PATH = "tools/usb1-omarchy/ssd/update-v9.1/apply-update"
MAX_BYTES = 30000


def command(commit, script=SCRIPT, revert=False):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("use the full lowercase commit that holds v9.1")
    data = script.read_bytes()
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("script exceeds the download cap")
    line = (
        "(t=$(mktemp) || exit 1; trap 'rm -f \"$t\"' EXIT; "
        f"curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/{PATH}' && "
        f"[ \"$(sha256sum \"$t\" | cut -d' ' -f1)\" = '{hashlib.sha256(data).hexdigest()}' ] && bash -n \"$t\" || "
        "{ printf '%s\\n' 'v9.1 update download or verification failed. Stop here.' >&2; exit 1; }; "
        f"sudo bash \"$t\" {'--revert' if revert else commit})"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


if __name__ == "__main__":
    print(command(sys.argv[-1], revert=sys.argv[1:-1] == ["--revert"]))
