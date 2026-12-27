# Keymap loss: review of the staged patches · 22 December 2026

**Dec 22 follow-up.** The compiled keyboard checks exercised the revised functions on private sockets. The combined seven-patch candidate corrected the modifier order in 48 switches. Full compositor and desktop testing remain on hold. The earlier findings below describe their original stage.

**The staged patches stop the crash, but the next key press is not safe.** Hyprland survives, no client is disconnected and I found no descriptor leak. The press is still sent, though, and the client reads it with its previous keymap or with none. For a normal keyboard nothing repairs this, even after space is free again.

I staged three small patches that close this. Everything here is source review plus an abstract model. Nothing was compiled, run in Hyprland, or tested with real shared memory. `resilience/keymap` was only read, and both staged patches still have the hashes the coordinator is compiling (`5db20d60d0536b1b`, `d9aeb2aeeb0f15f8`).

## Answers

| Question | Staged 0001 + 0002 |
|---|---|
| Does it type with the old layout? | **Yes, silently.** Hyprland and its keybinds use the new layout while clients keep the old one. |
| Does it recover? | **Input method grab: yes**, it retries on the next event, but that event is sent anyway. **Keyboard: no.** A reload with the same settings stops at "it did not change", because `setKeymap` stores the settings before it makes the files. `setKeyboard` ignores a keyboard that is already active. Only a changed keyboard setting or a new device makes the files again. |
| What do new apps get? | No keymap, permanently. |
| Are clients disconnected? | Not by a missing file any more. If descriptors run out, libwayland's own `dup` can still fail and disconnect a client. |
| Do descriptors leak? | None found: every failure branch closes what it opened, and so does libwayland. |

What a client does without a keymap depends on the toolkit. Qt and GTK assume a US layout, foot drops the key, and fcitx5 ignores keys until it gets a keymap. fcitx5 also keeps its last keymap from one text field to the next, so with an unchanged layout typing in the incident's situation would have continued by luck.

The staged test "works again after space is freed" calls `updateKeymapFD` directly. No code path in Hyprland does that after a failure.

**A related bug needs no shortage at all.** If the layout changes while a text field is active, the input method keeps the old layout until the next text field. Grabs compare only the keyboard, not its keymap. Hyprland `main` still does this. 0005 fixes it.

## Staged follow-up

Apply in order after 0001 and 0002, and **take all three together**.

| Patch | Change | Why |
|---|---|---|
| 0003 | A grab gets the read-only file that the keyboard already has. | Removes the allocation at the crash site. wlroots does the same. |
| 0004 | The two keymap files of a keyboard become sealed memfds. | A full `/dev/shm` no longer stops a layout change or a new keyboard. |
| 0005 | Before a press, make missing files again and send the keymap and modifiers. If that fails, do not send the press. | Makes recovery automatic and stops wrong-layout typing. |

- **0003 needs 0005.** Alone it is worse than staged in one case: the keyboard's update fails, but a copy for the grab would still have fitted.
- **0005 needs 0004.** With `/dev/shm` files, a full `/dev/shm` would block all typing in apps, including the command that frees the space.

### memfd or preallocation

- **memfd solves a problem that remains here.** `/dev/shm` is limited to half of memory by default. The internal mount behind `memfd_create` has no such limit (`shmem_fill_super`, Linux 7.3). In the incident, killing Python released about 53 GiB, but Hyprland still failed two minutes later. That fits a full `/dev/shm` with free memory, though no free-space reading was saved.
- **Preallocation solves nothing that remains.** It reports the same "no space" error that 0001 already reports, and it cannot make room.
- **The checked write is still needed**, because memory itself can run out.
- **Sealing is safe on this kernel.** Linux 6.7 and later allow read-only shared mappings of a write-sealed memfd; 6.6 did not. KWin shares its keymap this way with clients at `wl_keyboard` version 7 or later.

## Model results

Each cell counts key presses: *right* or *wrong* keymap, *none* (client has no keymap), or *held* (not sent). "Staged + retry" is the first candidate: 0005 without 0003 and 0004.

| Situation | Original | Staged | Staged + retry | + 0003 | + 0004 | + 0005 |
|---|---|---|---|---|---|---|
| Incident: text field, `/dev/shm` full | crash | 3 right | 3 right | 3 right | 3 right | 3 right |
| Same, input method just started | crash | 3 none | 3 none | 3 right | 3 right | 3 right |
| Second keyboard with another layout, full | crash | 3 wrong | 3 wrong | 3 right | 3 right | 3 right |
| Same-size layout change, full | 3 right | 3 right | 3 right | 3 right | 3 right | 3 right |
| Longer layout, full, then freed and reloaded | crash | 6 wrong | 3 right, 3 held | 6 wrong | 6 right | 6 right |
| New app after that failure, space free | crash | 3 none | 3 right | 3 none | 3 right | 3 right |
| Keyboard set up while full | crash | 3 none | 3 held | 3 none | 3 right | 3 right |
| No memory either, then freed | crash | 7 wrong | 3 right, 4 held | 7 wrong | 7 wrong | 3 right, 4 held |
| Text field after a failed update, no memory, then freed | crash | 6 right | 3 right, 3 held | 6 wrong | 6 wrong | 3 right, 3 held |
| Layout change in a text field, no shortage | 3 wrong | 3 wrong | 3 right | 3 wrong | 3 wrong | 3 right |

- A same-size layout change works even in the original, because the old files are closed first and free their pages. It fails when the new keymap is longer. By the same logic it would also fail if another program were still filling the space.
- Ten text field activations make 10 files before 0003 and none after it. Counted from the source, making a keyboard's two files takes 6 system calls instead of 18. Neither is a timing measurement.
- With enough space and no layout change during a text field, all six variants send identical events.

## Tests

```sh
W="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$W python3 -IB summit/system/keymapreview/tests/test_followup.py       # 28 tests, about 3 s
$W python3 -IB summit/system/keymapreview/tests/scenarios.py           # prints the table
$W python3 -IB summit/system/keymapreview/tools/make_followup.py check # patches match their generator
```

All 28 pass. They run the real function bodies of each variant, from the key event to the client, against synthetic objects. They include 80 random sequences that never break a rule with the full series, and 13 deliberate breakages that are each noticed. The staged suite also still passes (82 tests, 12 expected failures).

**What failed along the way:**
- My first layout test used same-size keymaps and showed no fault. That is now its own row.
- One breakage was missed until I added a text field activated without any keymap file. That case also exposed 0003's dependency on 0005.
- One run hit the 45 s CPU limit because the synthetic keymaps were rebuilt each time. They are now cached.

**Model limits:** key tracking for a real input method, xkbcommon and `applyConfigToKeyboard` are simplified; tests check the relevant source order instead. Text fields change only while no key is down, because the model's input method does not pass releases back.

## What remains

1. **Restarting Hyprland, or adding or removing a monitor, on a full `/dev/shm` can still crash it.** The dma-buf format table (`LinuxDMABUF.cpp:97`) has the same unchecked store. The "keyboard set up while full" row covers only the keyboard. `makeSealedFile` from 0004 would fit there as a separate patch.
2. **A client's virtual keyboard keymap can still crash Hyprland.** `VirtualKeyboard.cpp` reads the client's file through a mapping. On a full tmpfs, reading an unwritten part of that file needs a new page and can fail with SIGBUS. A bounded `pread` would avoid it.
3. **Some keys are never held:** the `pass`, `sendshortcut` and similar dispatchers, and keys captured for a remote machine. An input method can also see the release of a press that was held.

## macOS comparison

Apple's public XNU source backs a POSIX shared memory object with memory entries created by `ftruncate`, and reports failure there. There is no shared mount to fill, so 0004 moves Linux closer to that. `mac-reference` has no keyboard or shared memory measurements, and nothing was run on a Mac.

## Needs a supervised session

1. Compile the series and run `clang-format` and Hyprland's own tests. 0003 leaves `allocateSHMFile` unused. 0005 adds fields to `IKeyboard`, so plugins must be rebuilt.
2. In a nested compositor, never the live desktop: type in Qt, GTK, terminal, XWayland and fcitx5 text fields, then change the layout inside a text field.
3. Only with a small private tmpfs in place of `/dev/shm`: repeat a longer layout change while it is full.

## Sources

Hyprland is the pinned v0.56.2 copy in `cutout/lab/hypr`; the generator checks its hashes. The files below were fetched on 22 December 2026, read and deleted. Hashes are the first 16 digits of SHA-256.

| Source | Used for | Hash |
|---|---|---|
| Hyprland `main`: `InputMethodV2.cpp`, `IKeyboard.cpp`, `Seat.cpp` | not fixed upstream | `d5b8235475215b8d` `a19d7fd5b9fc3c01` `1fae560e9071bf08` |
| [wlroots `wlr_input_method_v2.c`](https://gitlab.freedesktop.org/wlroots/wlroots/-/raw/master/types/wlr_input_method_v2.c) | grab uses the keyboard's file | `00dcc821ad2685c6` |
| [`wayland.xml`](https://gitlab.freedesktop.org/wayland/wayland/-/raw/main/protocol/wayland.xml), [`input-method-unstable-v2.xml`](https://gitlab.freedesktop.org/wlroots/wlroots/-/raw/master/protocol/input-method-unstable-v2.xml) | key, release and mapping rules | `4831fd1cdbca6319` `aaf68b2aec481f50` |
| libwayland `connection.c`, `wayland-server.c` | failed `dup`, descriptor cleanup | `a6f8bf44091122ae` `77bfc0fdf911cf82` |
| [fcitx5 `waylandimserverv2.cpp`](https://raw.githubusercontent.com/fcitx/fcitx5/master/src/frontend/waylandim/waylandimserverv2.cpp) | keymap kept between grabs | `4c6bb63dac958b1c` |
| Qt `qwaylandinputdevice.cpp`, GTK `gdkkeymap-wayland.c`, foot `input.c` | behaviour without a keymap | `21948551a3d91e02` `61f25c0fb93d990f` `339ff8197b31264a` |
| [KWin `ramfile.cpp`](https://invent.kde.org/plasma/kwin/-/raw/master/src/utils/ramfile.cpp), `keyboard.cpp` | sealed memfd keymaps | `2213d656f562d381` `1bfa7a2fa0d4dfd4` |
| [Linux v7.3 `mm/shmem.c`](https://raw.githubusercontent.com/torvalds/linux/v7.3/mm/shmem.c), `mm/memfd.c` | mount limits, reads of unwritten pages, seals | `2c121971de2a6d84` `11cdcb62b2ca5f2e` |
| Linux `include/linux/mm.h`, v6.6 and v6.7 | when sealed read-only mappings became possible | `121c7be41ff20921` `c4d05947babe7a3f` |
| hyprutils `FileDescriptor.cpp`, libei `libeis-device.c` | descriptor ownership | `b21c2084222cc6d5` `f3aefb40b97e4f44` |
| [XNU `posix_shm.c`](https://raw.githubusercontent.com/apple-oss-distributions/xnu/main/bsd/kern/posix_shm.c) | macOS comparison | `68556983aade7abb` |
