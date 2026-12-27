# Opening text and project files like Files does

**The wrong-app problem can be fixed without `DE=gnome3`, a PATH change or a new file manager. The false success code cannot, until xdg-utils 1.3.** The candidate shows a message when nothing opens, so the person at the screen can tell even though the calling app cannot.

Nothing is installed, and no real `xdg-open`, `gio` or app was run. The results come from a Python model written from the installed scripts and the matching source. It reproduces all 192 results it covers from the [openpath lab](../openpath/README.md), which used the real tools.

## The candidate

Omarchy already sends web links through its own launcher with `~/.config/hyprland-mimeapps.list`. The bridge adds 11 file types to that list. For those types, `xdg-open` starts a small script that runs `gio open`, the resolver Files uses.

GIO must never pick the bridge itself, or it would loop. The bridge's desktop entry therefore names a `TryExec` file that does not exist. GIO skips such entries and `xdg-open` ignores the key. If GIO ever picks it anyway, the script notices and stops after one repeat.

If the script or its entry goes missing, `xdg-open` behaves as it does today. Defaults chosen in Files keep working, and now apply to these types in `xdg-open` too.

## Simulated results

"A" is the openpath handler patch and "B" is its `DE=gnome3` setting. The full table has every case.

| Opened with `xdg-open` | Today | A | B | Bridge | Bridge and A |
|---|---|---|---|---|---|
| Text, C, XML, Makefile, `.gd` | nvim, no terminal | nvim, no terminal | nvim in a terminal | nvim in a terminal | nvim in a terminal |
| Markdown | nvim, no terminal | nvim, no terminal | Omawrite | Omawrite | Omawrite |
| `project.godot` | nvim, no terminal | nvim, no terminal | Godot | Godot | Godot |
| `scene.blend` | Nothing | Blender | Blender | Blender | Blender |
| `scene.blend`, typed as a relative name | Nothing | **Refused** | Blender | Blender | Blender |
| Compressed `.blend` | Files | Files | Blender | Blender | Blender |
| `scene.blend1` backup | Nothing | Blender | Refused | Refused | Blender |
| Compressed `.blend1` | Files | Files | Files | Files | Files |
| MOV, PNG, PDF, HTML, folder | Right app | Right app | Right app | Unchanged | Unchanged |
| JSON, Python | Chromium | Chromium | nvim in a terminal | Unchanged | Unchanged |
| `open a b` | Nothing, exit 1 | Nothing, exit 1 | Nothing, exit 1 | Nothing, exit 1 | Nothing, exit 1 |

- **Names:** 12 unusual names worked as paths and URLs, including spaces, quotes, `$(…)`, line breaks and right-to-left text. Anchors such as `#L3` worked too.
- **Unaffected types:** all 13 test files outside the list start exactly as they do today.
- **Waiting:** `xdg-open` returns once the file is handed over. Today it waits until the app closes.

### When something is missing

| Missing | Today | Bridge |
|---|---|---|
| nvim, other text apps present | LibreOffice | LibreOffice |
| Every text app | Chromium | Message |
| Terminal launcher | nvim, no terminal | Message |
| Blender handler | Chromium | Message |
| Blender launcher | Nothing | Message |
| Our handler's script, entry left behind | Nothing | **Nothing** |
| `gio` missing, or crashing as it did five times in openpath | nvim, no terminal | Message |

Every case returns 0. The silent row has a separate fix, direct-exec.patch, applied after A. It makes the handler script itself the command, so both resolvers notice when it is gone.

## Why the success code stays wrong

`xdg-open` 1.2.1 runs the app and then always exits 0. No list or desktop entry can change that. `gio open` does report a missing app, but it also returns 0 once an app has started, even if that app fails.

xdg-utils 1.3.0-rc.1 returns 4 when the app or bridge reports a failure. The bridge already passes on `gio`'s error, so callers would see it after that update.

## Corrections to openpath

- **A does not cover relative names.** `xdg-open` passes `scene.blend` as typed, and our handler accepts only full paths. The bridge avoids this.
- **B stops working in 1.3.0-rc.1.** That version clears `DE` first and reads `XDG_UTILS_OPEN_OVERRIDE_DE` instead. In the model, the bridge works with both versions.
- **1.3.0-rc.1 may break text files without the bridge.** It fixes quotes and several files, but starts terminal apps through `xdg-terminal`, which is not installed here.

## Other barriers

- **Several files:** Omarchy's `open` passes them all to `xdg-open`, which accepts one, and hides the error. An optional function fixes this. I have not run it.
- **Shell scripts have no app in either route.** Omarchy's list uses the old type name `application/x-shellscript`. It needs `text/x-shellscript=nvim.desktop`. Add that type to the bridge at the same time.
- **Omarchy's default editor menu does not affect opened files.** It sets the editor for Omarchy's own launchers, not the file defaults.
- **Other text types go to Chromium.** By the packaged defaults, `file` can report 78 text types. Nine reach nvim without a terminal, 66 match no app and three have their own app. I left the 66 alone because something visible opens. Your own settings were not read.
- **Empty files:** GIO has no app for them, so the bridge leaves them with Chromium.

## Alternatives rejected

| Option | Why not |
|---|---|
| `Hidden=true` instead of `TryExec` | GIO's default lookup does not check `Hidden`. The model loops until stopped |
| Same list in `~/.local/share/applications` | Needs no edit to an existing file, but any default chosen in Files bypasses it |
| Send text to `omarchy-launch-editor` | Fixes plain text, but opens `project.godot` and Markdown in the editor |
| Have the handler stop `xdg-open` to force an error | It would mean killing the calling process |

## Cost

- **Measured:** starting the bridge's Python takes about 8 ms (three sets of 20 on one low-priority core, minus a control).
- **Estimated:** about 20 ms more than today's 74–85 ms, counting `gio` from openpath's timings. The full route has not been timed.

B is faster, at 9–33 ms in openpath, because it skips the shell fallback.

## Compared with macOS

From Apple's documentation, with nothing measured on a Mac.

- **Same goal:** [Launch Services](https://developer.apple.com/library/archive/documentation/Carbon/Conceptual/LaunchServicesConcepts/LSCConcepts/LSCConcepts.html) makes one decision for every app, and an explicit user choice comes first. The bridge gives these 11 types the same property.
- **Different:** an app that opens a file [receives an error](https://developer.apple.com/documentation/appkit/nsworkspace/open(_:configuration:completionhandler:)) if it fails. `xdg-open` 1.2.1 has no equivalent.

## Install and undo

Apply A first, using the openpath steps. From the project root:

```sh
python3 -IB summit/system/filebridge/candidate/setup.py install
python3 -IB summit/system/filebridge/candidate/setup.py status
python3 -IB summit/system/filebridge/candidate/setup.py undo
```

- Install adds two files and 11 lines. It skips any of these types already set in that list, and refuses a linked list or a home folder that needs quotes.
- Undo restored the packaged Omarchy list byte for byte in the tests. Run it before editing the candidate.
- B is not needed. If both are present, B takes over and the bridge is unused.

## Plan for a private stand-in

1. Run `python3 -IB tests/standin.py`. It uses the real `xdg-open` and `gio` with openpath's mock apps in a synthetic home. **I have not run it.** Expect `72 of 72 as predicted`.
2. Limit memory with a control group, not `--as`. The five `gio` crashes came from too little address space. The lab also sets `MALLOC_ARENA_MAX=1`, after which openpath had 260 clean runs. Stop at the first crash.
3. Repeat these by hand in the same lab: a relative name, no text app, no terminal launcher and a missing handler script. Compare with the `files` and `failures` sections of the results.
4. Create the `TryExec` file on purpose. Expect one message and no loop.

## Still needs a physical check

1. Open a text file, a `.blend` and a `project.godot` from Chromium's downloads. Check that each window gets focus.
2. Run `open notes.txt`, then close that terminal. The new editor window should stay.
3. Open a file with no app and confirm that the message appears.
4. Open a real `.zst` archive. Files now starts through D-Bus, which the model does not cover.
5. Run `status` after an Omarchy update, which could replace the list.

## Tests

`./check.sh` runs 16 tests in about two seconds and compares a fresh run with the saved results. `python3 -IB tests/cases.py` prints every case.

- **Assumed:** each fixture states the type `file` would report. The openpath types are confirmed by its real runs. The others come from the rules for `file` 5.48.
- **Sources:** installed xdg-utils 1.2.1, xdg-utils 1.3.0-rc.1, GLib 2.90.1, packaged Omarchy lists and Apple pages. I deleted the downloads.
- **Outside the brief:** I counted the entries in your application folder without opening them. A few shell built-ins and edits ran outside the CPU wrapper. Nothing crashed.

## Private verification after review

The packaged-tools comparison now covers 72 predictions, all matching, four more route variants and the direct command proposal. The revised project patch, backup patterns and native option are in that folder. No live changes.
