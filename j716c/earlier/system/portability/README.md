# Choosing the right launcher for x86 games

**Two patches are ready for review. Nothing is installed.** They fix a file check that offers to launch things that are not programs, and terminal advice that points to a launcher without x86 memory ordering.

| Patch | Changes |
|---|---|
| app.patch | **Check a file…** in the Eyelinux app, its Danish text and its tests |
| checker.patch | `eyelinux-game-check` and one test fixture |

## The problem

**Libraries were offered as games.** Both tools read only the first 64 bytes of a file. On Linux, a shared library and a modern program can look identical there. The app then showed **Open with Box32** or **Open with Box64**.

- For a 32-bit library, the launcher refuses with exit 126. Its message goes to a detached process, so the dialog closes and the user sees nothing. I reproduced this with the real app backend and the real launcher check.
- For a 64-bit library, the launcher's own check accepts the file, so Box64 would be started on it. I did not run that.
- Static and musl 32-bit programs had the same silent failure. `eyelinux-x86` declines them.

**Terminal advice skipped memory ordering.** The app already uses `eyelinux-x64-ordered`. The checker recommended `eyelinux-x64`, and `eyelinux-x64-wayland` for Wayland trouble. Neither asks for x86 ordering.

## The fix

Both tools now also read the program headers, the loader name and one flag in the dynamic table. A file with a dynamic table, no loader and no "position-independent program" flag is a library. The user is told to pick the game's program instead. If the ordered command is installed, the checker recommends it. It already includes the Wayland fix.

No permission, default, file association or launcher changes. The checker's JSON gains `launch.linux_x64_ordered_launcher` and `file.i386_other`. x86-64 programs keep the `box64` route.

## Results

Header checks only. No translator, game or selected file ran.

| Files | Before | Asking the launchers' own checks | Patched |
|---|---:|---:|---:|
| 34 synthetic files: wrongly offered | 18 | 7 | **0** |
| 10 of those that should launch: missed | 0 | 0 | **0** |
| 322 real x86 libraries: called a program | 25 | not run | **2** |
| 121 real x86 programs: missed | 0 | not run | **0** |
| CPU time for one check, in its own process | 2.4 ms | 31.0 ms | 2.4 ms |

- The two remaining libraries are copies of `libc.so.6`, which really can be run.
- The real files are mostly Box64's bundled libraries and test programs already in this project. They are not a sample of game folders. 16 of the 25 also had execute permission, so the app showed the Open button.
- **The alternative** was to ask each launcher before offering it. It gives the exact 32-bit answer, but still accepts 64-bit libraries and damaged files, and starts Python for every check. I kept the header rule. On all 16 synthetic 32-bit files it agrees with the launcher.
- The CPU times come from ten runs each on one low-priority core. Treat them as a rough scale.

The app's two game-file tests pass (242 checks) with stand-in launchers. Five deliberately weakened versions of the checker rule are all caught by the tests. The [full output](results.txt) is saved.

## Memory ordering by launcher

This comes from the [saved measurements](https://github.com/nickyrice04/eyelinux/blob/main/apps/launchers/ORDERING.md) and the launcher source. I ran no new ordering tests.

| Launcher | x86 ordering |
|---|---|
| `eyelinux-x64`, `eyelinux-x64-wayland` | No. The Wayland build showed 11.7 and 18.6 million forbidden results in two runs |
| `eyelinux-x64-ordered` | Yes, in hardware. No forbidden results in two runs |
| `eyelinux-x64-prepared` | Uses the ordered translator |
| `eyelinux-zink` | Same as the launcher it wraps |
| Steam with Proton | FEX requests it itself, per the [graphics notes](../../graphics/README.md) |
| `eyelinux-x86` (32-bit) | **No, and nothing says so** |

The 32-bit gap is still open. Box32 restarts itself while starting up (`src/core.c` 1329–1339), and a restart resets the ordering mode. The guard therefore has to be linked into Box32, as it was for the ordered 64-bit build. That is a large build, so I did not attempt it.

Until then, `BOX64_DYNAREC_STRONGMEM=1 eyelinux-x86 -- ./game` asks for software barriers for one launch. A test confirms the launcher passes the setting on. Whether it helps 32-bit games is untested. In the 64-bit game test the same setting took about 1.7 times as long.

## Compared with macOS

| Topic | Apple | Here |
|---|---|---|
| Program or library | Mach-O states the type. [XNU](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.1.9/bsd/kern/mach_loader.c#L1135) refuses to start a library | ELF has no such field, so the tools must infer it. This is what the patch adds |
| x86 ordering | Apple [describes a per-thread hardware switch](https://developer.apple.com/documentation/virtualization/accelerating-the-performance-of-rosetta) for Rosetta in Linux VMs | Same idea and the same `prctl`, but only in the ordered launchers |
| 32-bit Intel | [Dropped in macOS 10.15](https://support.apple.com/en-us/103076) | Works through Box32, without hardware ordering |
| Future | [General Rosetta support runs through macOS 27](https://developer.apple.com/documentation/apple-silicon/about-the-rosetta-translation-environment), then a subset for older games | Independent of Apple |

The XNU source is a nearby public version, not the exact one for either saved Mac build. Nothing was measured on macOS.

## What did not work

- The full Qt test file does not compile within 384 MiB. I ran its two game-file tests, unedited, through a small stand-in for QtTest. The dialog itself was only linted, with no new warnings.
- Two compile attempts hit the 45-second CPU limit before I found workable settings.
- A few short text-editing scripts, the patch dry runs and the downloads of public Apple pages ran without the resource wrapper. Every compile, test and file survey used it.

## To integrate

1. From `summit`, run `patch -p1 < system/portability/candidate/checker.patch`, then the same with `app.patch`. Both apply cleanly today and reverse cleanly with `-R`.
2. `game_menu.py` pins the checker by hash. Save the current one as a new file in `revisions/`, make it `PREVIOUS`, and set `CURRENT` to `64ff0ed54cb96bc2246873b68b15f302bc596fe2a8ae2e0c32b6a2759e5ab8ed`. `revise()` also names the `v1` file directly.
3. Change the x86-64 row in `desktop/GAMING.md` to `eyelinux-x64-ordered`.
4. Run `eyelinux/bin/test` and `desktop/test/games.sh --ui` without the 384 MiB limit.

## Still needs a physical check

- In the rebuilt app, pick a game's `.so` file and then its real program. Only the second should offer **Open**.
- Run a 32-bit version of the ordering test under Box32, with and without the barrier setting. If the default fails, build Box32 with the linked guard.
- Android x86-64 programs still count as Linux programs. I left this because it is unlikely in a game folder.

Repeat every check with `sh check.sh`. It works on private copies in `build/` and takes a few seconds.
