# Which app opens a file

**Double-clicking in Files works. Opening the same file through `xdg-open` often does not, and it reports success anyway.** Chromium's downloads, Electron apps, Blender's folder buttons and Omarchy's `open` command all use `xdg-open`.

One of these faults is ours. The Blender and Godot entries we install put quotes in their command line, and `xdg-open` keeps the quotes as part of the file name. A `.blend` opened from Chromium's downloads therefore starts nothing and shows no error.

Two changes are ready. **Nothing is installed**, and no real app was started.

| Candidate | What it does | Undo |
|---|---|---|
| **A. Handler patch** (recommended) | Fixes our two entries, opens Blender's `.blend1` backups and explains missing or remote files | Reinstall the current version, steps below |
| **B. Session setting** (optional) | Makes `xdg-open` ask the same system library as Files (GIO) | Delete one file and log in again |

## Results

Synthetic files and stand-in apps, with the real `xdg-open` 1.2.1, GIO 2.90.1 and our real handler and installer.

| File | `xdg-open` today | With A | With B | With A and B | Files today | Files with A |
|---|---|---|---|---|---|---|
| `scene.blend` | **Nothing opens** | Blender | Blender | Blender | Blender | Blender |
| Compressed `.blend` | **Files, as an archive** | Files | Blender | Blender | Blender | Blender |
| `scene.blend1` backup | **Nothing opens** | Blender | Refused | Blender | **Refused** | Blender |
| Compressed `.blend1` | Files | Files | Files | Files | Files | Files |
| `project.godot` | **nvim, no terminal** | nvim, no terminal | Godot | Godot | Godot | Godot |
| Text or Markdown | **nvim, no terminal** | nvim, no terminal | Right app | Right app | Right app | Right app |
| EXR frame | **Chromium** | Chromium | Error | Error | Error | Error |
| MOV, PNG, folder | Right app | Right app | Right app | Right app | Right app | Right app |
| Missing file | Error | Error | Error | Error | Error | Error |
| 12 unusual `.blend` names, as path and URL | **0 of 24** | 24 | 24 | 24 | 12 of 12 | 12 of 12 |

The unusual names include spaces, both quote marks, `$(…)`, backticks, `%20`, `#`, `?`, backslashes, a line break, a leading dash, a colon, emoji and right-to-left text. No name was run as a command. Files was tested with paths only. The full table is saved.

## Why it happens

Hyprland is not on the list of desktops `xdg-open` knows, so it uses a fallback written in shell. That fallback:

1. splits the app's command on spaces and keeps the quotes
2. identifies files with `file`, which looks only at content, so `project.godot` is "plain text"
3. ignores "run in a terminal", which nvim needs
4. returns 0 even when the app failed
5. waits until the app closes.

On GNOME the same script just runs `gio open`. Candidate B selects that branch.

## Cost of one cold open

| | `xdg-open` today | With B |
|---|---:|---:|
| Programs started before the app | 47–48 | 3 |
| `.blend`, until the stand-in starts | 85 ms (79–98) | 33 ms (26–39) |
| MOV, until the stand-in starts | 74 ms (61–89) | 9 ms (8–10) |
| Caller held by an app that runs for 1 s | 1.06 s | 0.02 s |

These are medians of ten runs on one low-priority core, so use them only as a rough scale. The `.blend` rows include our handler's Python start. The program counts include three D-Bus queries and six X11 queries, which stand-ins answered here. The real ones cost more. Blender then adds its own checks, estimated at 57 ms in [the start-up work](../appstart/README.md).

**The last row matters inside Blender.** Its "Show in Files" button, used by our review extension, waits for `xdg-open`. If Files is not already running, Blender may freeze until that window closes. I showed the wait with a stand-in, not with Blender or Files.

## What each candidate leaves open

- **A alone:** `project.godot`, text and compressed `.blend` files still go wrong through `xdg-open`.
- **B relies on undocumented behavior.** `xdg-open` reads a variable called `DE` without clearing it first. An update could change that. Other `xdg-*` tools read it too, and every app inherits it.
- **B changes two smaller things.** A relative name with a colon, such as `scene:v2.blend`, gives an error instead of opening Chromium. An unreadable file reaches the app instead of being refused. Web links, page anchors and the focus token were passed on correctly.
- **Saving a backup:** in Blender, Save writes to the `.blend1` file itself. Use Save As. This is from Blender's source.
- **Compressed `.blend1`:** declaring the extension as a Blender type fixed it in one trial. It needs a second generated index, so I left it out.
- **EXR frames** have no registered app. The Shots guide accepts them.
- **Several files:** `open a b` in a terminal opens neither and hides the error. Selecting several files in Files works. Each project gets its own editor.

## Alternatives that lost

- **Our own `xdg-open` in `~/.local/bin`.** Omarchy puts that folder last in PATH, so it would never be used. Placing it earlier needs root. It also did no better than B.
- **Installing `mimetype`,** which `xdg-open` prefers over `file`. From source, it would fix only the file type, not quotes, terminals or waiting.

## Other launchers checked

- **No change needed:** the movie, Studio and Shots actions in Files, the media chooser and the Eyelinux app pass names without a shell. The installed versions match each other's recorded hashes. The pending Studio and Shots candidate does not touch file associations.
- **Media chooser entry:** its command is quoted too. That is harmless now because it claims no file types. Remove the quotes before adding any.
- **Your choice:** double-clicking a `.blend` always uses the standard Blender launcher. It ignores a renderer chosen with `eyelinux-gfx select blender`.

## Compared with macOS

From Apple's documentation. Nothing was measured on a Mac, and the [Mac reference](../../mac-reference/README.md) has no open-with data.

| | macOS | Here |
|---|---|---|
| Who decides | [Launch Services](https://developer.apple.com/library/archive/documentation/Carbon/Conceptual/LaunchServicesConcepts/LSCConcepts/LSCConcepts.html), with your explicit choice first | Files uses GIO. `xdg-open` decides separately. B makes them agree |
| File type | [More than the extension](https://developer.apple.com/documentation/uniformtypeidentifiers/uttype-swift.struct/init(filenameextension:conformingto:)), and apps can [declare their own types](https://developer.apple.com/documentation/uniformtypeidentifiers/defining-file-and-data-types-for-your-app) | GIO uses name and content. `xdg-open` uses content only |
| Handing over files | An "open document" event with [a list of URLs](https://developer.apple.com/documentation/appkit/nsworkspace/open(_:withapplicationat:configuration:completionhandler:)). There is no command line to split | A command line. Our entries take one file per start |
| No app found | The lookup [returns nil](https://developer.apple.com/documentation/appkit/nsworkspace/urlforapplication(toopen:)-7qkzf), so the caller can tell | GIO returns an error. `xdg-open` tries a browser |

## Install and undo

**A**, from the project root:

```sh
git apply --check summit/system/openpath/candidate/handlers.patch
git apply summit/system/openpath/candidate/handlers.patch
python3 -IB summit/desktop/file_handlers.py undo
python3 -IB summit/desktop/file_handlers.py install
```

To go back, run `undo`, reverse the patch with `git apply -R`, then `install`. A test covers both directions and confirms your defaults stay unchanged.

**B**: try it on one file first with `DE=gnome3 xdg-open FILE`. To keep it, copy `candidate/60-eyelinux-open` to `~/.config/uwsm/env.d/` and log in again.

## Still needs a physical check

1. After A, download a `.blend` in Chromium and open it from the downloads list.
2. Double-click a real `.blend1`. Blender should show the backup's name.
3. With Files closed, press "Show in Files" in Blender. Check whether Blender freezes, then repeat with `DE=gnome3` set for Blender.
4. After B, open a text file, a folder and a web link from Chromium. Check that each window gets focus. Files starts through D-Bus, which this test could not cover.

## Tests

`./check.sh` runs 15 tests, seven deliberately broken versions of the patch and the comparison above. All tests pass and all seven are caught. `measure.py` repeats the timings, saved in cost.json.

- **My harness crashed `gio` five times** between 04:02:40 and 04:03:51. The memory limit left too little address space for its threads. With a smaller reservation, 260 repeats were clean. The crash log has five `gio` entries and no saved cores. You may have seen crash notifications.
- **One slip:** a `head` on `eyelinux-exporter`, our own program, put part of its binary header in my tool transcript. It is not in these files.
- Tests, builds and most inspection used the requested limits. Some short listings and text edits did not. I downloaded public Blender, Chromium, Electron, GLib and Apple pages to read, then deleted them.
- Chromium's behavior is from the source of the installed version, 153.0.8010.36. Electron's is from its main branch.
