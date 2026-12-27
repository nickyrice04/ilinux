# Path check of the three glfix sessions · 21 December 2026

The CMake path correction is integrated in the [session wrapper](../contain.py). No build or GPU trial ran. The path tests still recreate the broken version in memory. The parent [checkpoint](../../CHECKPOINT.md) records the integrated tools and limits.

## The flaw

`contain.py` sets `HOME=/tmp` in every session. `piglit.py` finds the staged cmake through `Path.home()`, so it would look in the session's empty `/tmp`.

The build session would fail at its last step, the first piglit command, after both Mesa builds had finished. The driver trees in `out/` would survive, but `out/piglit` would be missing. The shim session would then fail at its piglit step too, and the only retry is the whole build session.

The fix sets `HOME` to the user's real home, which is read-only inside the session. Temporary files still go to `/tmp` through `TMPDIR`.

## Checked, no change needed

| Area | Result |
| --- | --- |
| Read-only mounts | Every writable mount in the inner sandboxes is in scratch, `evidence/` or `out/`. `scratch/mesa.git` is read-only, and its setup already matches, so nothing tries to write there. |
| Inputs under private `/run` and `/tmp` | cmake was the only one hidden. The toolchain, dependencies, git stores, packages and glmatrix all exist. Only GPU mode needs `/run`, for its lock, and it has no session. |
| Scratch (`C.WORK`) | It starts empty each time. Light and build both export the sources first. Shim does not use it. |
| Between sessions | Only `out/` and `evidence/` carry over. Shim needs a complete build session. Build does not need light. |
| Pins | Package records use relative paths. No inner sandbox sees the scratch path, so moving it does not change the build. |
| Temporary files | Reports are written and renamed inside the same writable folder. |
| Overlays | All source folders exist, and none contains the scratch folder. |

## Cleanup and tests

Scratch now expires automatically. The integrated tools disable `build.py clean` and require a light or build session for `build.py env`. A second lock protects the worker if the outside caller disappears.

```sh
nice -n19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- \
  python3 -IB summit/bridge79/glfix/containment/pathcheck/test_paths.py
```

All 8 tests pass. They patch the staged tools in memory, let them build their real sandbox commands, and look up each path in the session's own mount list. The control runs the previous `contain.py` and finds exactly the cmake path. Seven existing cases from `test_contain.py` also pass with the fix.

## Not verified

- **Nested mounts:** whether the kernel allows the inner sandbox its overlay, `/proc` and `/dev`. The light session's preflight tests this first. It does not run piglit's sandbox.
- **Scratch size:** the 4.5 GiB estimate for the 6 GiB scratch does not include the piglit and waffle sources and builds.
- **Contents:** folders were checked for presence, not hashed. The tools do that themselves.
- **CPU topology folder:** the shim launches bind one folder from `/sys`. It was not looked at here.
