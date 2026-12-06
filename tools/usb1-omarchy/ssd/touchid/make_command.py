#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pin the Touch ID kit's files in apply-touchid, and render the one-paste install line.

  python3 -I -B tools/usb1-omarchy/ssd/touchid/make_command.py --pin
  python3 -I -B tools/usb1-omarchy/ssd/touchid/make_command.py <commit> > tools/usb1-omarchy/ssd/touchid/install-command.txt

--pin writes each kit file's SHA-256 into apply-touchid's FILES list (apply-touchid itself is
checked by the line). The line downloads apply-touchid from the commit, checks its SHA-256 and
syntax, and runs "apply-touchid install <commit>", which downloads the kit's files from the same
commit and the packages from their sources, each checked against its pin.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SCRIPT = HERE / "apply-touchid"
PATH = "tools/usb1-omarchy/ssd/touchid/apply-touchid"
MAX_BYTES = 40000
ENTRY = re.compile(r'^(    "([^"|]+)\|([0-7]{4})\|([^"|]+)\|)([0-9a-f]{64}|SELF)(")$', re.M)


def entries(text):
    """(target, mode, repository path, pin) for each FILES entry."""
    return [(m[2], m[3], m[4], m[5]) for m in ENTRY.finditer(text)]


def pinned(text, root=ROOT):
    """The script text with every FILES pin set to its file's SHA-256 in this checkout."""
    def pin(match):
        if match[5] == "SELF":
            return match[0]
        return match[1] + hashlib.sha256((root / match[4]).read_bytes()).hexdigest() + match[6]
    return ENTRY.sub(pin, text)


def command(commit, script=SCRIPT):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("use the full lowercase commit that holds the Touch ID kit")
    data = script.read_bytes()
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("script exceeds the download cap")
    if pinned(data.decode()) != data.decode():
        raise ValueError("apply-touchid's pins are stale: run make_command.py --pin first")
    line = (
        "(t=$(mktemp) || exit 1; trap 'rm -f \"$t\"' EXIT; "
        f"curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/{PATH}' && "
        f"[ \"$(sha256sum \"$t\" | cut -d' ' -f1)\" = '{hashlib.sha256(data).hexdigest()}' ] && bash -n \"$t\" || "
        "{ printf '%s\\n' 'Touch ID download or verification failed. Stop here.' >&2; exit 1; }; "
        f"sudo bash \"$t\" install {commit})"
    )
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


if __name__ == "__main__":
    if sys.argv[1:] == ["--pin"]:
        SCRIPT.write_text(pinned(SCRIPT.read_text()))
        for target, mode, path, pin in entries(SCRIPT.read_text()):
            print(f"{pin[:12]}  {path}")
    elif len(sys.argv) == 2:
        print(command(sys.argv[1]))
    else:
        sys.exit(__doc__)
