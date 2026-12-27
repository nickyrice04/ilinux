# Blender launch review

**Put the compiled Python files inside the private Blender release, and skip step 1's separate folder.** This covers more of the startup work, changes no launcher and is easier to undo. [`release.py`](release.py) does it and passes its offline tests.

**Nothing is installed, and Blender was not started.** The time saved in a real launch is still unmeasured.

## Where step 1 works and where it does not

The [step 1 candidate](../appstart/README.md) is sound at its core. Both launchers pass its folder to Blender. Its file layout matches Python's own for all 1,570 files. An edited source is compiled again, even with the same size and time. These cases have little or no effect:

| Case | Result with step 1 | Evidence |
|---|---|---|
| **Default keymap**, 459 KB of Python run at every windowed start | Still compiled each time. About 68 ms, estimated from source size. | `presets` is missing from [`FOLDERS`](../appstart/bytecode.py), line 29. Blender loads the keymap [only with a window](https://github.com/blender/blender/blob/v5.2.3/source/blender/windowmanager/intern/wm.cc#L423), so the saved background launches never included it. |
| **Our graphics lab** | No effect, so a before and after test there would wrongly show no gain | `apps.py` line 47 builds its own environment. Its launcher routes run in a sandbox without the compiled folder. |
| **Shots movie projects** (`--vse`) | No effect | [`vse.py`](https://github.com/nickyrice04/eyelinux/blob/main/apps/media/shots/vse.py) line 36 starts Blender without a launcher |
| **Your own add-ons** that already have compiled files | Slower. Python ignores those files and compiles the add-on each time. | The step 1 README notes this. A test confirms it. |
| **Files added by an update** | Compiled each time, and `verify` does not list them | Test |

Two undo problems matter more:

* **Undo and verify refuse to run once the system moves to Python 3.15** (line 136), while the launchers keep using the folder.
* **Undo refuses when a compiled file is damaged.** A file cut short makes Blender's import fail, so this is when undo is needed most. Deleting the folder's `ready` file by hand gets Blender starting again.

Step 1 also changes two launchers whose hashes are recorded in places its README does not list: [`pins.json`](../../bridge79/graphics/pins.json) (both launchers) and [`blender_private.sh`](https://github.com/nickyrice04/eyelinux/blob/main/apps/launchers/test/blender_private.sh).

## The three options

| | **Inside the release** (recommended) | Step 1, separate folder | Step 2, hash record |
|---|---|---|---|
| Removes | Compiling any of 1,583 eligible files, including the keymap | Compiling any of 1,570 eligible files | Repeat hashing of the program |
| Saving per launch | About 400 ms for 114 startup files, plus about 68 ms for the keymap (estimate) | About 400 ms for the same 114 files | 57 ms, or 113 ms for the Vulkan button (estimates) |
| Works in the lab and movie projects | Yes | No | No |
| Your add-ons' compiled files | Still used | Ignored | Not affected |
| Launchers changed | None | 2 | 3 |
| Undo | Works with any Python version and with damaged files | Refuses in both cases | Record disappears at logout |

The 400 ms comes from the step 1 measurement, 415.7 ms down to 16.2 ms outside Blender. Both options use the same file format and check. I made no timings.

Step 2 is separate and can wait. Half of its gain on the Vulkan button comes from hashing the program once instead of twice. The three-line [`one-hash.diff`](one-hash.diff) does that alone, saving an estimated 57 ms. It changes `eyelinux-gfx`, so update its hash in `pins.json` and the installed graphics `manifest.json`. I found no other repeated program hash within a launch.

## How the recommended version works

`release.py add` checks the Blender folder against its receipt, compiles into a temporary folder, moves the results into place and records the new tree. It keeps the original receipt for undo.

* The existing `install-creative.py` checks still work, because the receipt covers the compiled files.
* If `add` fails, it restores everything. If it is killed, Blender still starts correctly and `undo` cleans up.
* If a source changes later, Python compiles the new text. `verify` lists changed and new files.
* A different Python version ignores the files.
* Do not combine it with step 1. The separate folder would hide these files.

**Versions match.** The private Python is 3.14.10 and the system one is 3.14.8. Their import code is identical, and [both use format 3627](https://github.com/python/cpython/blob/v3.14.10/Include/internal/pycore_magic_number.h).

**Timestamps are not safe here.** All 809 Blender scripts in our source copy have the same modification time, to the second. That is why each compiled file carries a hash of its source.

## Linux and macOS

* **Agree:** Apple says "[If you must modify your bundle, do it before signing](https://developer.apple.com/library/archive/technotes/tn2206/_index.html)." This does the same, with generated files in place before the receipt is written. Arch also [compiles Blender's scripts when it builds the package](https://gitlab.archlinux.org/archlinux/packaging/packages/blender/-/blob/main/PKGBUILD#L238). Our private copy has no compiled files.
* **Diverge:** our launchers hash the whole program on each start. macOS checks signed pages as they load.
* The Mac reference has no Blender launch timing to compare.

## Install and undo

```sh
cd ~/Projects/eyelinux/summit/system/launchreview
app=~/.local/share/eyelinux/parity-blender-5.2.3
receipt=~/Projects/eyelinux/parity/reports/blender-tree.json
python3 -IB release.py add "$app" "$receipt"
python3 -IB release.py verify "$app" "$receipt"
python3 -IB release.py undo "$app" "$receipt"
```

Expect about 34 MB of disk, based on the step 1 build. After reinstalling Blender, run `add` again.

## Still needs a physical check

1. Run `eyelinux-blender --debug-python` before and after `add`. Compare the printed `time bl_ui` and `time bl_operators` lines.
2. Time at least four alternating pairs of windowed launches. Background launches leave out the keymap.
3. Open a project with your usual add-ons, then run `verify` again.

## Tests and limits

All 26 tests pass. They use small generated trees, the real launcher code with every program start replaced, and Python's own import code. No test starts another process.

```sh
run() { taskset -c 6 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IB "$@"; }
run tests/test_release.py
run tests/test_step1.py
```

* `release.py` has not run on the full Blender tree. On the project's source copy I only counted files and compiled the two keymap files in memory.
* I read the step 1 and step 2 tests but did not run them, because they start other programs.
* **An older gap, not fixed here:** both launchers check `blender_launch.py` and then import it by name. An old compiled copy beside it with a matching time and size would run instead. `vse.py` avoids this by running the source text it reads. Do the same at the next launcher change.
* Neither option protects against a program running as you.
* A few small file operations ran outside the CPU wrapper. The public source files I downloaded are deleted.

**Later integration.** Prefer the smaller, pre-publication proposal for an attended release trial. It limits writes to a new staging copy, avoids a system-wide sync and covers the two measured keymap scripts. Leave the in-place commands above unused.
