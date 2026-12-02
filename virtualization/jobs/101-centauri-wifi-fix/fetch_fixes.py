#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host only: fetch the pinned upstream Wi-Fi fixes as patch text through the GitHub CLI.

The patches are GPL code from aurora-silicon/linux. They go to a private directory under
build/ and are checked against fixes.json; nothing here applies or runs them.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def diff_digest(text):
    """SHA-256 of the diff itself: from the first 'diff --git' line to a '-- ' signature or the end."""
    lines = text.split("\n")
    start = next((i for i, line in enumerate(lines) if line.startswith("diff --git ")), None)
    if start is None:
        raise ValueError("no diff in patch")
    end = next((i for i in range(start, len(lines)) if lines[i] == "-- "), len(lines))
    return hashlib.sha256(("\n".join(lines[start:end]) + "\n").encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory directly under build/")
    args = parser.parse_args()
    out = args.output.resolve()
    if out.parent != ROOT / "build" or out.exists():
        raise SystemExit("choose a new directory directly under build/")
    pins = json.loads((HERE / "fixes.json").read_text())
    out.mkdir(mode=0o700)
    for fix in pins["fixes"]:
        text = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.patch",
                               "repos/aurora-silicon/linux/commits/" + fix["commit"]],
                              check=True, capture_output=True, text=True, timeout=60).stdout
        if diff_digest(text) != fix["diff_sha256"]:
            raise SystemExit("patch differs from its pin: " + fix["commit"])
        (out / (fix["commit"] + ".patch")).write_text(text)
    print(json.dumps({"fixes": len(pins["fixes"]), "directory": out.name}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
