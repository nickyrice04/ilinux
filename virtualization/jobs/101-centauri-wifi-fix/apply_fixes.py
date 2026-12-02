#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Guest only: apply the pinned fixes to the extracted kernel tree, in order, with full context."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def diff_digest(text):
    lines = text.split("\n")
    start = next(i for i, line in enumerate(lines) if line.startswith("diff --git "))
    end = next((i for i in range(start, len(lines)) if lines[i] == "-- "), len(lines))
    return hashlib.sha256(("\n".join(lines[start:end]) + "\n").encode()).hexdigest()


def main():
    pins_path, patches, kernel = map(Path, sys.argv[1:4])
    pins = json.loads(pins_path.read_text())
    target, makefile = kernel / pins["target"], kernel / pins["makefile"]
    if sha(target) != pins["target_before_sha256"] or sha(makefile) != pins["makefile_before_sha256"]:
        raise SystemExit("kernel tree differs from the pinned source")
    applied = []
    for fix in pins["fixes"]:
        patch = patches / (fix["commit"] + ".patch")
        text = patch.read_text()
        if diff_digest(text) != fix["diff_sha256"]:
            raise SystemExit("patch differs from its pin: " + fix["commit"])
        touched = sorted({line.split()[2][2:] for line in text.split("\n") if line.startswith("diff --git ")})
        if touched != [pins["target"]]:
            raise SystemExit("patch touches other files: " + fix["commit"])
        # Default context: every context line must match. No fuzz, no offsets beyond git's own search.
        subprocess.run(["git", "apply", "--no-index", "--verbose", str(patch)], cwd=kernel, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        applied.append(fix["commit"][:12])
    if sha(target) != pins["target_after_sha256"]:
        raise SystemExit("patched driver differs from the pinned result")
    # The connect refusals are dev_dbg() and this kernel has no dynamic debug: compile them in.
    with makefile.open("a") as stream:
        stream.write(pins["makefile_line"] + "\n")
    print(json.dumps({"applied": applied, "target_after_sha256": sha(target),
                      "makefile_after_sha256": sha(makefile), "debug_messages": True}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
