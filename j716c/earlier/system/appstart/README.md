# Faster Blender, Godot and game launches

**Blender recompiles its Python interface on every start.** The private copy has 2,150 Python files and no compiled ones, and its launcher forbids saving any. Compiling only the 114 files named in Blender's own startup lists took **416 ms** on one Performance core. Loading them precompiled took **16 ms**.

The fix is built and tested offline. **Nothing is installed, and Blender was not started.** The saving in a real launch still needs one short check.

[Bytecode tool](bytecode.py) · Step 1 patches · Step 2 patches · [Hash record](verified.py) · Tests

## What was slow

| Cost on every launch | Measured or estimated | Amount |
|---|---|---:|
| Blender, compiling the 114 listed files | Measured, CPU 4 | 416 ms |
| Blender, compiling those plus everything they and the default add-ons import (281 files) | Measured for that set. The set comes from reading imports, so it can include files Blender skips. | 884 ms |
| Blender, SHA-256 of the 99 MB program | Estimated from 0.60 ms per MiB | 57 ms |
| **Blender Vulkan** button, which hashes the same file twice | Estimated | 113 ms |
| Godot, SHA-256 of 131 MB | Estimated | 75 ms |
| Godot C#, four files over 1 MiB | Estimated | 83 ms |
| Starting Python for any launcher | Measured | 11 ms |

In 37 saved launches from December 21, Blender took a median 1.20–1.32 s to reach the test script, depending on the graphics path. The compile time is inside that. Those runs used other cores and clocks, so do not subtract one figure from the other. Going through `eyelinux-gfx` added about 0.08 s, comparing separate test sessions.

## Step 1. Compile once (recommended)

`bytecode.py` compiles the private Python files into a separate folder. The launchers point Blender at it with `PYTHONPYCACHEPREFIX`. All current checks stay, including the full hash on each launch. The patch also removes the second hash behind the Vulkan button.

| Loading the same modules, median of 6 | 114 files | 281 files | After an update that keeps size and time |
|---|---:|---:|---|
| Compile from source (today) | 415.7 ms | 883.6 ms | Correct |
| **Compiled, checked against the source** | **16.2 ms** | **34.4 ms** | **Correct** |
| Compiled, checked by timestamp (Python's default) | 14.4 ms | 29.8 ms | **Runs the old code** |
| Compiled, unchecked | 14.2 ms | 29.3 ms | Never checked |

* Python reads each source file and compares its hash before using the compiled copy ([PEP 552](https://peps.python.org/pep-0552/)). An edited file is compiled from the new text. The check costs 2–5 ms.
* If the folder is missing, incomplete, shared or made for another version, the launcher ignores it and starts as it does today.
* Building all 1,570 eligible files took 4.1 s and 34 MB. A full verify took 0.23 s. This ran on the real source files in a temporary folder that I then removed.
* A 20-line C program that starts Python as [Blender 5.2.3 does](https://github.com/blender/blender/blob/v5.2.3/source/blender/python/intern/bpy_interface.cc) used the compiled files.

## Step 2. Hash once per login (optional)

After a full hash, `verified.py` saves the file's device, inode, size, mode, owner, link count and both timestamps under `/run/user`. The next launch compares them in 0.04 ms. Any difference means a full hash and the same refusal as today. The record disappears at logout.

This saves an estimated 57–83 ms per repeat launch, much less than step 1, for about 100 more lines in each launcher. I would add it only if step 1 is not enough.

## Linux and macOS

| | macOS | Here |
|---|---|---|
| Prepared launch data | [Apple says](https://developer.apple.com/documentation/xcode/reducing-your-app-s-launch-time) `dyld` caches launch work when an app is installed. [Its source](https://github.com/apple-oss-distributions/dyld/blob/fd8d0c4d52320ebf64db34f3cb280310d905c5ae/dyld/PrebuiltLoader.cpp) records inode, modification time and code hash. | Step 1 does the same for Python and checks file contents, not times. |
| Program integrity | The kernel [keeps the signature with the file](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/bsd/kern/mach_loader.c) and checks pages as they load. | The launcher reads and hashes the whole file. Step 2 keeps the result with the file's identity. |
| Editing a program in place | [Can crash it later](https://developer.apple.com/documentation/security/updating-mac-software), because the cached signature is not cleared | Changes the file's timestamp, so it is hashed again and refused |

The closest Linux match to Apple's page checks is [fs-verity](https://docs.kernel.org/filesystems/fsverity.html). Kernel 58 is built without it (`CONFIG_FS_VERITY is not set`). The Apple sources are the public main branches, not the builds in the [Mac reference](../../mac-reference/README.md). I have no Mac launch timing to compare.

## What did not work

* **Compiled files inside the Blender folder.** `install-creative.py` digests that whole tree, so its verify and remove steps would report "Blender tree changed".
* **The first version of the hash record.** It missed a write through an older shared memory mapping. Syncing the file before the hash fixes this, and a test shows both results.
* **My first launcher timings.** The harness rounded them to 17, 33 or 65 ms. I replaced it and discarded those numbers.
* **Hash record on small files.** With 1–8 MiB stand-ins, step 2 ranged from 1.6 ms slower to 9.3 ms faster. Its benefit on the real programs is a projection.

## Other launch paths, from source only

* **Eyelinux window.** Its app buttons work before the device snapshot finishes. I found no launch delay there.
* **Games.** The x86 launchers hash a 32–35 MB translator, an estimated 18–20 ms. `eyelinux-x64-prepared` also hashes the game and its saved code, about 70 ms of the 427 ms start in the [earlier test](https://github.com/nickyrice04/eyelinux/blob/main/apps/launchers/prepared-command.txt). I left these alone because the installers pin that shared block of code.
* **Steam.** The start script waits for the audio service, for up to three tries of 2 s each. Normal cost is unmeasured.

## Still needs a physical check

1. Build the folder and install the step 1 launcher. In Blender's Python console, `sys.pycache_prefix` should show the folder.
2. Time at least four alternating pairs of launches with and without it, to a usable window. Include one pair straight after a restart.
3. Open a project with your usual add-ons. Add-ons outside the private copy still compile each time, and any compiled files they shipped with are now ignored.
4. For step 2, time the first launch after login, which adds one file sync.

## Install and undo

```sh
cd ~/Projects/eyelinux/summit/system/appstart
app=~/.local/share/eyelinux/parity-blender-5.2.3
cache=~/.cache/eyelinux-blender-5.2.3-bytecode
python3 -IB bytecode.py build "$app" "$cache"
python3 -IB bytecode.py verify "$app" "$cache"
python3 -IB bytecode.py undo "$app" "$cache"
```

Undo works on its own. The launchers go back to compiling from source.

The patches apply to `parity/src/creative.py`, `summit/graphics/bin/eyelinux-gfx` and, for step 2, `summit/desktop/managed_launch.py`. Integration also has to update the launcher hash in `parity/reports/local/blender.json`, the installed graphics `manifest.json` and, for step 2, `COMMAND_PIN` in `managed_tool.py`. `creative.py` is a template, and `install-creative.py` fills in its remaining hash. Step 1 needs no change to the Godot or Zink commands.

## Tests and limits

All 43 tests pass, plus the embedded Python check. They use generated files and replace every program start. They cover same-size updates with restored times, replaced files, damaged or foreign records, full storage, interrupted builds, edited caches and unchanged refusals.

```sh
run() { taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IB "$@"; }
for t in test_verified test_bytecode test_launchers check_embed; do run tests/$t.py; done
run measure.py ~/.local/share/eyelinux/parity-blender-5.2.3 6
```

* A compiled file cut short makes Python stop with an error instead of falling back. The tool syncs before publishing, and `verify` finds such a file.
* Neither step protects against a program running as you. It could already edit the launchers.
* Tests and timings ran on CPU 4 within the shared limits, after 02:00. Before that I only read files, parsed saved results and wrote code. Small text edits and web reads were not all pinned. Two public kernel documents were briefly saved in `/tmp` and deleted.
