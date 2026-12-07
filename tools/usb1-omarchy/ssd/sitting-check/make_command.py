#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render the lines that fetch ilinux-sitting-check from a pinned commit.

  python3 -I -B tools/usb1-omarchy/ssd/sitting-check/make_command.py baseline <commit> > .../command.txt
  python3 -I -B tools/usb1-omarchy/ssd/sitting-check/make_command.py fetch <commit> > .../fetch-command.txt

Both download the tool as committed at <commit> (its digest comes from git, not from the working
tree), check its SHA-256 and that Python can parse it.
- baseline: the owner's one-paste line; it runs the read-only baseline with sudo.
- fetch: for M1 over SSH; it puts the checked tool at ~/ilinux-sitting-check (replacing an older
  copy only after the new one has passed) and runs nothing. M1 then runs its subcommands with
  `sudo -n python3 -I -B ~/ilinux-sitting-check ...`.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
PATH = "tools/usb1-omarchy/ssd/sitting-check/ilinux-sitting-check"
MAX_BYTES = 65536
FAILED = "Sitting check download or verification failed. Stop here."


def committed(commit, repo=REPO):
    """The tool's bytes at COMMIT, exactly what raw.githubusercontent.com serves for it."""
    return subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{PATH}"], capture_output=True,
                          check=True, timeout=30).stdout


def command(kind, commit, data):
    if kind not in ("baseline", "fetch"):
        raise ValueError("the kind is baseline or fetch")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("use the full lowercase commit that holds the sitting check")
    if not 0 < len(data) < MAX_BYTES:
        raise ValueError("the tool exceeds the download cap")
    digest = hashlib.sha256(data).hexdigest()
    download = (
        "(t=$(mktemp) || exit 1; trap 'rm -f \"$t\"' EXIT; "
        f"curl -q -fsS --proto '=https' --max-time 30 --max-filesize {MAX_BYTES} -o \"$t\" "
        f"'https://raw.githubusercontent.com/nickyrice04/ilinux/{commit}/{PATH}' && "
        f"[ \"$(sha256sum \"$t\" | cut -d' ' -f1)\" = '{digest}' ] && "
        "python3 -I -B -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' \"$t\" || "
        f"{{ printf '%s\\n' '{FAILED}' >&2; exit 1; }}; "
    )
    if kind == "baseline":
        line = download + "sudo python3 -I -B \"$t\" baseline)"
    else:
        line = (download + "install -m 0644 \"$t\" \"$HOME/ilinux-sitting-check\" && "
                f"printf '%s\\n' \"Sitting check ready: $HOME/ilinux-sitting-check ({digest[:12]})\")")
    subprocess.run(["/bin/bash", "-n", "-c", line], check=True, timeout=5)
    return line


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: make_command.py baseline|fetch <commit>")
    kind, commit = sys.argv[1], sys.argv[2]
    print(command(kind, commit, committed(commit)))
