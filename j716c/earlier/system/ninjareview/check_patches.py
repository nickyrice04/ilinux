"""Check the pins and that the patches apply to pristine v1.13.2 and reverse.

python3 -IBS check_patches.py            uses ../qos/ninja/v1.13.2.tar.gz
Works in a private folder here and removes it. Never compiles or runs Ninja.
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import tarfile
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
TARBALL = HERE.parent / "qos/ninja/v1.13.2.tar.gz"


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def tree(root):
    return {str(p.relative_to(root)): sha(p)
            for p in sorted(root.rglob("*")) if p.is_file()}


def patch(root, name, *flags):
    r = subprocess.run(["patch", "-p1", "--fuzz=0", "--no-backup-if-mismatch",
                        *flags, "-i", str(HERE / "patches" / name)],
                       cwd=root, capture_output=True, text=True)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert "offset" not in out and "fuzz" not in out, out


def main():
    pins = json.loads((HERE / "pins.json").read_text())
    assert sha(TARBALL) == pins["release"]["tarball_sha256"], "release tarball"
    for name, want in pins["patches"].items():
        assert sha(HERE / "patches" / name) == want, name
    with tempfile.TemporaryDirectory(dir=HERE, prefix=".check-") as tmp:
        with tarfile.open(TARBALL) as t:
            t.extractall(tmp, filter="data")
        root = pathlib.Path(tmp) / "ninja-1.13.2"
        before = tree(root)
        main_patch, tests = pins["patches"]
        patch(root, tests, "--dry-run")       # each applies on its own
        patch(root, main_patch)
        after = tree(root)
        changed = {f for f in before.keys() | after.keys()
                   if before.get(f) != after.get(f)}
        assert changed == set(pins["files"]) - {"src/build_test.cc"}, changed
        patch(root, tests)
        after = tree(root)
        for f, want in pins["files"].items():
            assert [before[f], after[f]] == [want["v1.13.2"], want["patched"]], f
        patch(root, tests, "-R")
        patch(root, main_patch, "-R")
        assert tree(root) == before, "reverse"
    removed = [x for name in pins["patches"]
               for x in (HERE / "patches" / name).read_text().splitlines()
               if x.startswith("-") and not x.startswith("---")]
    assert removed == ["-  enum { OPT_VERSION = 1, OPT_QUIET = 2 };"], removed
    print("ok: pins match, both patches apply with no fuzz or offset and "
          "reverse exactly, one stock line changed")


if __name__ == "__main__":
    sys.exit(main())
