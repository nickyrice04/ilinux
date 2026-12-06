#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the one-paste line that runs ilinux-sleep-check from a pinned commit.

  python3 -I -B tools/usb1-omarchy/ssd/sleep-check/make_command.py <commit> > tools/usb1-omarchy/ssd/sleep-check/command.txt

The line downloads the tool as committed at <commit> (its digest comes from git, not from the
working tree), checks its SHA-256 and that Python can parse it, and runs it with sudo. The tool is
read-only: it saves its report in two new folders and changes nothing else.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
PATH = "tools/usb1-omarchy/ssd/sleep-check/ilinux-sleep-check"
MAX_BYTES = 65536


def committed(commit, repo=REPO):
    """The tool's bytes at COMMIT, exactly what raw.githubusercontent.com serves for it."""
    return subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{PATH}"], capture_output=True,
                          check=True, timeout=30).stdout


def command(commit, data):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("use the full lowercase commit that holds the sleep check")
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("the tool exceeds the download cap")
    line = (
        "(t=$(mktemp) || exit 1; trap 'rm -f \"$t\"' EXIT; "
        f"curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/{PATH}' && "
        f"[ \"$(sha256sum \"$t\" | cut -d' ' -f1)\" = '{hashlib.sha256(data).hexdigest()}' ] && "
        "python3 -I -B -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' \"$t\" || "
        "{ printf '%s\\n' 'Sleep check download or verification failed. Stop here.' >&2; exit 1; }; "
        "sudo python3 -I -B \"$t\")"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


if __name__ == "__main__":
    commit = sys.argv[-1]
    print(command(commit, committed(commit)))
