# Faster app launches

**December 27 update.** The existing login job now preloads 967 distinct files
(2,227 MiB) with zero missing entries. In six paired tests the preload itself
took 172 ms cold and 25 ms warm, down from 208 and 52 ms on identical files.
The app timings below are from the earlier launch study. See the
[new measurements and version rollback](../earlier/footprint/README.md).

**Apply two changes now: Blender opens a second sooner every time, and the first launch of each big app after login is quicker. Leave the uwsm package alone.** Everyday launches of the terminal, Files and Chromium already spend most of their time in the app itself.

    ./apply.sh      # Blender and read-ahead. No root, no logout
    ./check.sh      # state of every part, changes nothing
    ./undo.sh       # puts everything back

| # | Change | What you notice | Before | After | When |
|---|---|---|---|---|---|
| 1 | `blender`: its Python code comes already compiled | Every start draws about 1 s sooner | 1,811 ms | **781 ms** | Next start |
| 2 | `readahead`: loads your usual apps into memory at login | First launch of each app after login | ChatGPT 1,437 ms, Claude 939, Chromium 547, Files 467, terminal prompt 125 | **1,181 ms, 826, 403, 354, 90** | Next login |
| 3 | `files-menu`, optional: `./apply.sh files-menu` | Files opens a little faster. Send via LocalSend and Transcode move to right-click > Scripts | 342 ms | **265 ms** | After closing Files |
| 4 | `pipes`, optional: `./apply.sh pipes` | Nothing. The USB mounter and monitor watcher start 0.9 s sooner after login | 1,055 ms | 125 to 154 ms | Next login |

Medians of 5 to 12 runs on this machine in an invisible desktop, order alternated. Every paired run in rows 1 to 3 was faster. In the last two weeks the launcher started Chromium about 26 times, the terminal 25, Claude 19, ChatGPT 13, Files 4 and Blender never.

**Do not install the uwsm package.** It removes a real one-second wait, but in 12 logins that wait only ever hit the two helpers in row 4. Your first app came 3 to 23 s after login, when launching takes 23 to 31 ms with any version. The package needs root and a logout, replaces the program that starts your desktop, and the next system update removes it. `pipes` gives nearly the same gain without that. If you still want it, run `uwsm-package/apply.sh`. If the desktop then does not appear:
1. Press Ctrl+Option+F2 (with Fn if nothing happens) and log in.
2. `sudo pacman -U /var/lib/eyelinux-uwsm/uwsm-0.27.1-1-any.pkg.tar.gz`
3. `sudo systemctl restart sddm`

**Where the time goes, key press to window**

| | Scripts and process start | of which waiting for systemd | Python | The app |
|---|---|---|---|---|
| Terminal, 89 ms | 35 ms, 39% | 5 ms | none | 54 ms |
| Files, about 365 ms | 23 ms, 6% | 5 ms | 77 ms, 21% | 265 ms |
| Chromium, about 340 ms | 55 ms, 16% | 5 to 10 ms | none | 284 ms |
| Chromium from the menu, about 360 ms | 77 ms, 21% | 5 ms | none | 284 ms |

The Omarchy menu opens inside the running shell and starts no process; its opening time was not measured. Waiting for other services costs Files about 7 ms and Chromium nothing measurable. The largest piece left is `gtk-launch`, 42 ms per menu launch, where `gio launch` takes 6. It is in Omarchy's own files with no supported override, so suggest it to Omarchy.

**What can go wrong**
- `blender`: adds 33 MB. If Blender's files change, `check.sh` says so; run `./undo.sh blender`.
- `readahead` runs once in the background. The current lists cover about 2.2 GiB of reclaimable file cache. Missing files are skipped and `check.sh` warns when many are gone. The list generator keeps a shorter versioned library name when it refers to the same file. `python3 -IB readahead/test_preload.py` exercises the loader and generator.
- `files-menu`: a picture or video without a normal file ending is no longer offered for Transcode.

**No difference found:** Chromium flags and extensions, Files' drawing engine. **Not tested:** a real login with any of this, and Orca's gain from read-ahead.

Raw numbers are in `evidence/`. `lab/` records how they were taken; its large inputs were deleted.
