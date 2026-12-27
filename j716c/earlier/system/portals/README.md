# Screen sharing and file dialogs

**Follow-up.** The compiled offscreen comparison now covers the original and two policies. A window-specific ID is lost whenever the last session releases the manager. The simpler, always-ask window policy is the leading test candidate. Nothing changed in the live portal.

**The installed portal can share the wrong window.** If an app reuses an earlier window share and that window has closed, the portal picks another window of the same app and doesn't ask. This affects versions 1.4.1 (installed) and 1.5.0. The fix on upstream's `main` branch still leaves the simplest case open.

I found this by reading the source, and [upstream has a report of it on 1.4.1](https://github.com/hyprwm/xdg-desktop-portal-hyprland/issues/446). I did not share a screen, open a dialog or read your settings. **Nothing is installed.**

## Candidates

| | What it does | Status |
|---|---|---|
| **A. Window patch** | A reused share covers only the approved window. If it has closed, you are asked again | Applies to 1.4.1. **Not compiled.** Best sent upstream first |
| **B. 90-second picker limit** | Closes a forgotten share picker, which counts as Cancel | Ready for a supervised try |
| **C. Keep the GTK file dialog** | One settings line, needed before the next portal update | Tested on made-up files |
| **[Readiness check](portal_ready.py)** | Answers yes or no for sharing and for file dialogs in about 50 ms, from files only | Works. Says yes to both on Omarchy's package defaults |

None of these grants an app more access or changes a sandbox.

## Screen sharing

**Wrong window.** Chromium opens one share for its preview, then reuses that choice when you press Share. The gap is short in Chromium, but longer in apps that remember shares. These results come from hand-written models of each version's rule, and the tests check that the matching code is still in the source.

| The approved window | 1.4.1 and 1.5.0 | Upstream `main` | First try: compare addresses | A |
|---|---|---|---|---|
| Is still open | Shares it | Shares it | Shares it | Shares it |
| Closed, no other window of that app | Asks | Asks | Asks | Asks |
| Closed, one other window of that app | **Wrong window** | **Wrong window** | Asks | Asks |
| Closed, two others of that app | **Wrong window** | Asks | Asks | Asks |
| Closed, a new window of that app reuses its address | **Wrong window** | **Wrong window** | **Wrong window** | Asks |
| Closed, another app's window reuses its address | **Wrong app** | **Wrong window** | Asks | Asks |

A gives each window record a random number. That usually distinguishes a new record. When the final capture session ends, the manager may discard the records, so the next share may ask again during the same login. Shares of a whole screen are unaffected.

**You can't see that a share is reusable.** Omarchy allows reuse for every share and hides the picker's checkbox. In Chromium, reuse ends when the browser closes. An app that asks for lasting reuse gets it. Setting `hide_token_restore: false` in the picker's settings brings the checkbox back, still ticked. If you untick it, expect Chromium to ask twice.

**An open picker stops the portal.** It runs the picker and waits, doing nothing else.
- A share that is already running should get no new frames until you choose.
- If the app that asked quits first, file dialogs in every app can hang for up to about 25 seconds.
- Upstream has [a picker that stayed open for 82 minutes](https://github.com/hyprwm/xdg-desktop-portal-hyprland/issues/437) behind a locked screen. `main` still waits this way.

B only shortens the wait. The real fix is for the portal to keep working while the picker is open, which is a larger upstream change. That report also suggests a script that answers the picker for you. Don't use it, because it would share without asking.

**Other limits**
- A missing or crashed picker looks the same as pressing Cancel.
- 1.4.1 can [freeze a share for good](https://github.com/hyprwm/xdg-desktop-portal-hyprland/pull/424) when it runs out of buffers. 1.5.0 fixes that.
- Omarchy moves any window titled "… is sharing …" to a hidden workspace. That should include Chromium's bar with the Stop button, so stop from the meeting page.
- **Be careful with PipeWire updates.** On an M1, [sharing worked with 1.6.9 and never started with 1.6.12](https://github.com/hyprwm/xdg-desktop-portal-hyprland/issues/482). The cause isn't proven. You have 1.6.11, which that report doesn't cover.

## File dialogs

- **Choosing and cancelling worked** in the project's [earlier private test](https://github.com/nickyrice04/eyelinux/blob/main/apps/launchers/portal-results.txt). Cancel returned no file, and unusual names survived.
- **The dialog will change with a later portal update.** `main` adds its own file dialog, and Omarchy's settings put that portal first. Only the GTK dialog has been tested here, and Omarchy's floating-window rule names only that one. C keeps it.
- **Chromium's "All files" hides names without a dot,** such as `Makefile` or `LICENSE`, because it asks for `*.*`. This is still true on Chromium's `main`.
- **Apps we isolate ourselves:** the portal gives Flatpak and Snap apps access to the chosen file. An app started with plain `bwrap` gets only the normal path. If its sandbox doesn't include that folder, choosing works and opening fails.

## Our launchers

None of the installed ones blocks sharing or file dialogs.

| Launcher | Effect |
|---|---|
| `eyelinux-gfx` | Can add a graphics driver setting for the app. The portal runs separately and doesn't see it |
| `eyelinux-godot-dotnet` | Uses a private home folder. Portal dialogs still show your real one |
| Blender extension check | Uses `bwrap`, but only for a parser with no window |
| Browser test runner | Has no session bus on purpose, so it can't share a screen |

A wrapper that clears `XDG_CURRENT_DESKTOP` for the *portal* would turn sharing off. Clearing it for one app does not.

## Compared with macOS

From Apple's documentation. Nothing was measured on a Mac.

| | macOS | Here |
|---|---|---|
| Share picker | Apps can use [the system's own](https://developer.apple.com/documentation/screencapturekit/sccontentsharingpicker) | Omarchy's picker, started by the portal |
| Answer to the app | [Separate messages](https://developer.apple.com/documentation/screencapturekit/sccontentsharingpickerobserver) for chosen, cancelled and failed to start | Cancelled and failed look the same |
| Changing a running share | The picker can open for a running share | A new share and a new picker. The old one stalls meanwhile |
| Lasting access | Remote desktop apps need [Apple's approval](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.persistent-content-capture) | Any app can ask, and Omarchy's defaults allow it |
| File dialogs | [Run in a separate process](https://developer.apple.com/documentation/appkit/nsopenpanel). The chosen file is added to the app's sandbox | Also separate. Only Flatpak-style apps get a grant |

Apple's page about the screen recording permission refused my downloads, so I have not compared its prompts or renewals. The documentation doesn't say whether a running share keeps moving while the Mac picker is open.

## Install and undo

**Check your own setup** from the project root. It reads your portal and picker settings and changes nothing:

```sh
python3 -IB summit/system/portals/portal_ready.py
```

**B:** copy `candidate/share-picker-90s` to `~/.local/bin/`. In `~/.config/hypr/xdph.conf`, set `custom_picker_binary` to its full path, because `~` won't work. Log in again. To undo, restore `hyprland-preview-share-picker` and log in again.

**C:** add this line under `[preferred]` in `~/.config/xdg-desktop-portal/hyprland-portals.conf`, then log in again. Delete it to undo.

```ini
org.freedesktop.impl.portal.FileChooser=gtk
```

**A** needs a rebuilt `xdg-desktop-portal-hyprland` package. Undo by reinstalling the current one.

## Still needs a physical check

Use a test meeting with nothing private on screen.

1. Share a screen, then a window, from Chromium on the current versions. Repeat after any PipeWire or portal update.
2. Pick one of two Chromium windows, close it before pressing Share, and see which one appears.
3. While sharing a moving picture, open a second picker and watch the first share from another device.
4. With B, leave the picker open for 90 seconds. It should close as cancelled, and the next share should work.
5. Look for Chromium's Stop bar.
6. Check free space in `/dev/shm` before the first share. If the graphics path fails, the portal puts frames there, at about 31 MB per buffer for the built-in screen.

## Tests

`./check.sh` runs 22 tests on made-up files, confirms that A applies and runs the check on Omarchy's defaults. I also broke the code in nine ways. Two got through at first, so I added two tests, and now all nine are caught.

- The tests don't compile A or run B, because this task allowed only Python and text tools.
- The readiness check can't tell whether a share really works, and it assumes the standard settings folders.
- My first few file listings ran without the requested limits. Copies, deletions and some short listings did too.
- SOURCES.txt lists the public code I read. I kept the portal files that the tests need and deleted the rest.
