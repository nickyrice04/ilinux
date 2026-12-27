# Camera space on floating workspaces, in games and in the toolbar view

**Follow-up, 05:20 EST.** The compiled replay now reproduces all four traces with the actual Lua modules and the archived Hyprland controller. The report below records the earlier simulation. Nothing was deployed.

**Three of the 12 remaining differences are real faults, and floating workspaces have two bigger ones that the review did not cover.** A small Lua patch fixes them. It has only been tested in a Python port of the simulator. Lua has not run it, nothing was compiled, and nothing is installed.

| Situation | Installed | Reviewed candidate | Candidate + patch |
|---|---|---|---|
| Another window opens on a floating workspace | app drops out of full screen | same | stays full screen |
| Full screen for a floating window, with Omarchy's titlebar plugin | starts at 62 px, with a 30 px empty band | same | starts at 32 px, like a tiled window |
| Game in full screen on a floating workspace, another window opens | game shrinks and stops keeping the screen awake | same | neither |
| Toolbar view, Alt+Tab or group tab away and back | only maximized | toolbar gone | toolbar view, as in stock |
| Carry a window onto a workspace with a full-screen one (Super+Shift+N) | only maximized | same | full screen, as in stock |

I read public Omarchy and titlebar sources. I did not check whether this Mac has that version, the plugin or any floating workspaces.

## Which files to use

| File | Applies to | SHA-256 of the result |
|---|---|---|
| candidate/cutout.lua, or [candidate.patch](candidate.patch) | **new**: the reviewed candidate, `dfd003a7…` | `c6bbeff05e9f0b612446970c957c58702f9498a60a3e2d473efe67ac0ecc9bcf` |
| [installed.patch](installed.patch) | **installed**: `summit/cutout/cutout.lua`, `210c09e1…` | `c4e897b4e0678604d91da8e5f215a1558f439311b78ac0750a8a4f73be8bcb1c` |

I recommend the first. The second only fixes the floating workspace, titlebar and game rows. Neither changes `Cutout.qml`. Full base hashes are in [results.json](results.json).

Use the combined revision trial instead of installing this earlier version. Do not replace project files in `summit/cutout`. The trial needs the originals for both directions. [See the undo rehearsal](../dayone/README.md).

## The 12 differences

| Sequence | What happens | Decision |
|---|---|---|
| 856, 1731 | Toolbar view is lost after Alt+Tab or a group tab. The review counted these as stock's mistake, but stock is right. | **fixed** |
| 1165 | After F11 and an external display, the window forgets it was maximized | **fixed** |
| 72, 1590 | Caused by the review's baseline, which made stock forget the toolbar view | no fault |
| 746, 1946 | Stock tells the app the wrong state; the module is right | no change |
| 62, 916 | Toolbar view is forgotten after F11 and an external display | no change: the fix would bring back a stock fault where a tile's app still thinks it is full screen |
| 333, 1469 | Ends maximized instead of tiled; it had been maximized before | harmless, no change |
| 612 | Super+Alt+F on a window underneath makes it full screen | rare, no change |

**The review's own comparison will now report 63 differences instead of 12.** That is expected: 53 of the 63 disappear once stock is allowed to remember the toolbar view.

## Causes

- **Floating workspaces.** The module uses Hyprland's "maximized" mode internally. When a window opens, Omarchy's `workspace-modes.lua` un-maximizes the others, including ours. Stock full screen ignores that request. The patch ignores it for our windows only.
- **30 px band.** The titlebar plugin reserves its height on every floating window. `decorate = false` hides the bar but keeps the space. The patch sets the plugin's `no_bar` for our tag. Omarchy opens Steam games floating, so this affects them on any workspace.
- **Top hover.** The bar sits above windows in this mode, floating or not, so hover needs no change. While a game holds the pointer, the bar can't be reached. That is intended.
- **Idle timers ([dimcycle](../dimcycle/README.md)).** The module adds idle checks only right after an action, and none in an hour of full screen. Its fix does not cover the game case, because the game really does stop asking to stay awake. With a controller, the screen could then dim after 90 s and lock after 300 s (saved settings). This patch prevents that.
- **Direct display of games.** Full-screen fast paths need Hyprland's real full-screen mode, but they are off in the Hyprland and Omarchy defaults I read. I found no loss there.

## Results

All results are simulated. The port first had to match the review's saved C++ results: all counts over 2,000 sequences and all 12 printed sequences are identical.

| | Installed | Installed + patch | Candidate | Restore afterwards | Candidate + patch |
|---|---:|---:|---:|---:|---:|
| Named checks passed, of 26 | 11 | 17 | 13 | 18 | **26** |
| Differ from stock: floating workspace with titlebars, of 1,000 | 988 | 138 | 988 | 30 | **26** |
| Differ from stock: normal workspace, with carrying, of 1,000 | 597 | | 116 | | **33** |
| Differ from stock: the review's actions, of 2,000 | | | 80 | | **27** |
| Messages to apps when a window opens over a game (stock: 1) | 3 | | 3 | 4 | **1** |

- These rows let stock remember the toolbar view, so 80 here corresponds to the review's 12.
- Of the last 27, 21 involve an external display. In 17 of those, the toolbar view comes back as plain full screen.
- No version left wrong strips, leftover table entries or idle wakeups. All eight deliberate faults were caught.
- F11 costs the same as before: two messages and two timer wakeups, against one and none in stock.

**Rejected: restore afterwards.** This lets Omarchy drop the window and puts it back 1 ms later. The new window ends up hidden underneath, and the apps get four messages instead of one.

**Possible in Omarchy instead.** `workspace-modes.lua` could skip windows tagged `eyelinux-cutout`. That is one line, but updates would overwrite it.

## Compared with macOS

- **Same:** Apple says a full-screen window's contents are placed [within the safe area](https://developer.apple.com/documentation/appkit/nsscreen/safeareainsets), below the camera. A window that opens should not change that.
- **Different:** Apple leaves custom full-screen views, such as games, to handle the camera themselves. Here the module insets them too.
- There is no matching Mac measurement in `summit/mac-reference`.

## Run separately

fixture/run compiles the review's simulator in a temporary copy, with small additions for titlebars and carried windows. It compares the real Lua files with the port's expected output. **I have not run or compiled it.** Use a disposable CPU-only namespace. It also runs the review's 67 checks on the patched file, whose result I can't predict from the port.

To repeat my tests (about 22 s), from this directory:

```sh
taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IB test_floating.py
```

[scenes.py](scenes.py) prints the named checks, and [shrink.py](shrink.py) prints the shortest version of each of the 12.

## Still needs physical checks

1. Which Omarchy version is installed, and whether the titlebar plugin and floating workspaces are in use.
2. Config reload shows no errors with the patched file.
3. Floating workspace: F11, then open another window. The app stays full screen and the new window is on top.
4. A floating window in full screen starts right below the camera. Its titlebar returns afterwards. Chromium keeps its own titlebar setting.
5. A Proton game and an X11 game: picture not stretched at 1728x1085, pointer aim correct, bar reachable once the game releases the pointer, screen stays awake with a controller.
6. Chromium toolbar view: Alt+Tab, group tab, config reload and a video, each time back to the toolbar.
7. Super+Shift+N onto a workspace with a full-screen window.
8. Undo during full screen and in the toolbar view.

## What failed along the way

- I first thought new tiled windows would only be maximized in the reviewed candidate. The source showed the review was right.
- My first toolbar memory was lost on a config reload. It is now kept as a window tag.
- My patch briefly made a window maximized on an external display go full screen when moved to the laptop. The random test found it. It is fixed and has its own check.
- My undo check first failed because the port lacked the module's pause flag. One deliberate fault was missed until I added a check.
- One inspection command waited for input and hung for 120 s. I stopped it.
- Some small file commands (`cat`, `ls`, `sed`, `grep`, `mkdir`, `rm`) ran outside the CPU 4 wrapper. Tests did not.

Public sources are listed with their hashes in [sources.txt](sources.txt). Hyprland was read from `summit/cutout/lab/hypr`.
