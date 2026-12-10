#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the one-paste line that prepares v10 on the system installed on the SSD.

  python3 -I -B tools/usb1-omarchy/ssd/update-v10/make_command.py <commit> > tools/usb1-omarchy/ssd/update-v10/prepare-command.txt

The line downloads apply-v10 from that commit, checks its SHA-256 and that it parses, and runs
prepare with the same commit: prepare downloads the kernel package and the tools, checks each
against its pin, and installs the script as ilinux-v10 for the steps after it.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "apply-v10"
PATH = "tools/usb1-omarchy/ssd/update-v10/apply-v10"
MAX_BYTES = 60000


def command(commit, script=SCRIPT):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("use the full lowercase commit that holds v10")
    data = script.read_bytes()
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("script exceeds the download cap")
    line = (
        "(t=$(mktemp) || exit 1; trap 'rm -f \"$t\"' EXIT; "
        f"curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/{PATH}' && "
        f"[ \"$(sha256sum \"$t\" | cut -d' ' -f1)\" = '{hashlib.sha256(data).hexdigest()}' ] && "
        "python3 -I -B -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' \"$t\" || "
        "{ printf '%s\\n' 'v10 download or verification failed. Stop here.' >&2; exit 1; }; "
        f"sudo python3 -I -B \"$t\" prepare {commit})"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    print(command(sys.argv[1]))
