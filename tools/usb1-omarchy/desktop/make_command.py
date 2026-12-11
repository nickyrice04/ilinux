#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the one-paste line that installs the iLinux desktop add-ons (Displays menu, microphones).

  python3 -I -B tools/usb1-omarchy/desktop/make_command.py <commit> > tools/usb1-omarchy/desktop/install-command.txt

The line downloads install-desktop from that commit, checks its SHA-256 and that it parses, and runs
it as the desktop account (no sudo) with the same commit: it downloads its three files from there,
each checked against its pin.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "install-desktop"
PATH = "tools/usb1-omarchy/desktop/install-desktop"
MAX_BYTES = 60000


def command(commit, script=SCRIPT):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("use the full lowercase commit that holds the add-ons")
    data = script.read_bytes()
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("script exceeds the download cap")
    line = (
        "(t=$(mktemp) || exit 1; trap 'rm -f \"$t\"' EXIT; "
        f"curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/{PATH}' && "
        f"[ \"$(sha256sum \"$t\" | cut -d' ' -f1)\" = '{hashlib.sha256(data).hexdigest()}' ] && "
        "python3 -I -B -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' \"$t\" || "
        "{ printf '%s\\n' 'Desktop add-ons download or verification failed. Stop here.' >&2; exit 1; }; "
        f"python3 -I -B \"$t\" {commit})"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    print(command(sys.argv[1]))
