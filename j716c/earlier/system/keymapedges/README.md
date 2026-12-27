# Keymap follow-up 0003–0005: remaining mistakes · 22 December 2026

**Dec 22 follow-up.** The compiled keyboard checks exercised the revised functions on private sockets. The combined seven-patch candidate corrected the modifier order in 48 switches. Full compositor and desktop testing remain on hold. The earlier findings below describe their original stage.

**One setting can turn 0004 + 0005 into a keyboard that types nothing in apps. Put 0006 into 0004 before using them.** With `vm.memfd_noexec=2`, the kernel refuses the keymap file, and 0005 then holds every press for good. The default is 0. I did not read this machine's value.

**The more common mistakes are older than the series.** Hyprland 0.56.2 often sends an app a new keymap, or switches keyboards, without sending the current modifiers and layout. Num Lock, Caps Lock or the second layout is then wrong until a modifier changes. 0007 fixes this for normal apps and input methods.

Everything here comes from reading source and replaying key sequences against mocks. Nothing was compiled or run in Hyprland, and no real keymap or XKB code was used.

## Findings

### From the series

| Finding | When | Proposal |
|---|---|---|
| Every press is held for good, including on a lock screen | `vm.memfd_noexec=2` | **0006** |
| The first key after a layout change in a text field uses the old layout number or locks | Second layout or Caps Lock on, `numlock_by_default` off. Before 0005, all keys there used the old keymap. | **0007** |
| A second, identical keyboard is held although apps already have its keymap | It is plugged in while no file can be made. 0001 + 0002 typed correctly here. | None: rare, and the first keyboard still works |
| The input method gets the release of a press that was held | Any held press in a text field | None: Hyprland drops the forwarded release, so the app never sees it |

### Older than the series, in normal use

| Finding | Proposal |
|---|---|
| After a layout change, apps lose Num Lock and the active layout | **0007** |
| Same after a program such as `wtype` types with its own keymap | **0007** |
| Same when switching between keyboards with different layouts. Shift held on the other keyboard is lost too. | **0007** |
| Switching between identical keyboards keeps the other keyboard's layout at first. A power button counts as a keyboard and can take over when a virtual keyboard closes. | **0007** |
| In a text field, Shift on one keyboard does not affect letters on another | **0007** |
| During input capture, a layout change stops all captured keys until capture starts again. So does a modifier on a keyboard that is not the seat's current one. | Separate fix, sketched below |

### Checked, no fault found

- **No keyboard present:** every caller checks for one before it reaches a grab. A text field opened with no keyboard gets its keymap on the first press. 0005 would now crash on a null keyboard where 0.56.2 returned, but no caller can pass one.
- **Replugging:** a new keyboard cannot be mistaken for the old one. hyprutils compares control blocks, which a weak pointer keeps alive.
- **Held, then released:** no key sticks in an app, also when the key is still down while the keymap comes back.

## Patches

Apply after 0005. They are independent of each other.

| Patch | Lines | Change |
|---|---|---|
| 0006 | +8 −1 | Ask for `MFD_NOEXEC_SEAL`; retry without it on kernels before 6.3. |
| 0007 | +26 −1 | Send the modifiers whenever the seat's keyboard or keymap changes. Drop old locks and layout when `setKeymap` resets them. Include modifiers held on other keyboards for input methods. |

**0007 changes one habit.** With two identical keyboards, each now types in its own layout from the first key. Today the other keyboard's layout lasts until you press a modifier. wlroots also sends modifiers on every keyboard switch.

**Cost:** one small extra event per keyboard switch, and none while typing on one keyboard. This is counted in the model, not timed.

## Replay

Each cell lists key presses in order, as the app reads them.

| Situation | 0.56.2 | After 0005 | After 0007 |
|---|---|---|---|
| Layout setting changes, 2nd layout and Num Lock on | 3 wrong | 3 wrong | 3 right |
| Same in a text field, `numlock_by_default` off | 3 old keymap | 1 wrong, 2 right | 3 right |
| Only the repeat rate changes, 2nd layout active | 1 wrong, 2 right | 1 wrong, 2 right | 3 right |
| Two keyboards with different layouts, Num Lock on | 4 wrong | 4 wrong | 4 right |
| Shift on A, 2 letters on B, input method | 2 wrong | 2 wrong | 2 right |
| Typing after `wtype` | 2 wrong | 2 wrong | 2 right |
| Leaving a text field and changing window, power button present | 3 wrong | 3 wrong | 3 right |
| Identical keyboard plugged in, A in 2nd layout (B B A A) | 2 wrong, 2 right | 2 wrong, 2 right | 4 right |
| Text field opened with no keyboard | 2 right | 2 right | 2 right |
| No memory, then freed | crash | 2 held, 2 right | 2 held, 2 right |
| No memory, identical keyboard plugged in (B B A) | crash | 2 held, 1 right | 2 held, 1 right |
| `vm.memfd_noexec=2` | 2 right | **2 held** | 2 right (0006) |
| Layout change during input capture | 2 sent, 2 lost | 2 sent, 2 lost | 2 sent, 2 lost |

- **300 random sequences with enough memory:** all presses are right after 0007. After 0005, 893 of 4,220 were wrong. The sequences are deliberately hostile, so this is not a rate for real use.
- **200 more where memory runs out and returns:** every press is right or held, and every keyboard works at the end. No stuck key, double press or leaked descriptor.

### Two candidates for 0007

| | First try: only with a keymap that is really sent | Chosen: on every keyboard or keymap change |
|---|---|---|
| Layout change, different layouts, `wtype` | right | right |
| Power button takes over | still wrong | right |
| Identical keyboard plugged in | still wrong | right |

## What failed along the way

- My first version of 0007 broke a case that works today: a keyboard plugged in during text field typing cleared Caps Lock. The random sequences found it. It is now a test.
- My replay showed Shift stuck on every keyboard. That was a model mistake: the interpreter shared a struct that C++ copies. `keymapreview/tests/model.py` has the same mistake. I did not re-run its results with the correction.

## Checks for the coordinator

1. **Compile 0006 and 0007**, then run `clang-format`.
2. **Real XKB:** parse a V1 keymap string, write it as V1 again and compare the bytes. If they differ, 0.56.2 loses Num Lock and the layout each time you leave a text field, because fcitx5's keyboard and yours would count as different keymaps.
3. **Real socket:** after a `keymap` event to a focused client, expect `modifiers` before the next `key`.
4. **`sysctl vm.memfd_noexec`** on this machine. Only the value 2 is a problem.
5. **Supervised, in a nested compositor:** the first eight table rows with foot, a Qt app, a GTK app and fcitx5. `hyprctl devices` shows which extra devices count as keyboards.

**Sketch for input capture, not modelled or written as a patch.** `CEis::resetKeyboard` makes a new device, but only `activate()` starts one, and libei drops keys from a device that was not started. Remember the sequence in `startEmulating`, clear it in `stopEmulating`, and call `eis_device_start_emulating` on the new keyboard when a sequence is set.

## macOS comparison

On macOS each key event carries its own modifier flags ([`NSEvent.modifierFlags`](https://developer.apple.com/documentation/appkit/nsevent/modifierflags-swift.property)), so an app does not depend on an earlier modifier message. Wayland sends modifiers as separate state, so the compositor must repeat it whenever a client starts again. `mac-reference` has no keyboard evidence, and nothing was tested on a Mac.

## Tests

```sh
W="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$W python3 -IB summit/system/keymapedges/tests/test_edges.py       # 17 tests, about 17 s
$W python3 -IB summit/system/keymapedges/tests/scenarios.py        # full table, all variants
$W python3 -IB summit/system/keymapedges/tools/make_edges.py check # patches match their generator
```

All 17 pass. They interpret the pinned function bodies and read only files in this project. Eight deliberate breakages of 0006 and 0007 are each noticed.

**Model limits:** XKB is reduced to modifiers, locks and a layout number. `setKeymap` runs its real Num Lock block and ending, but not its keymap compilation. The input method follows fcitx5 and passes every key on. Input capture is a small mock based on the source. Capability changes when the last keyboard disappears are not modelled.

## Sources

Hyprland is the pinned v0.56.2 copy, and 0001–0005 are checked by hash before use. These files were fetched on 22 December 2026, read and deleted. The library files are from their main branches, not the installed versions.

| Source | Used for | SHA-256, first 16 |
|---|---|---|
| [Linux v7.3 `mm/memfd.c`](https://raw.githubusercontent.com/torvalds/linux/v7.3/mm/memfd.c) | `memfd_noexec` rule | `11cdcb62b2ca5f2e` |
| [hyprutils `WeakPtr.hpp`](https://raw.githubusercontent.com/hyprwm/hyprutils/main/include/hyprutils/memory/WeakPtr.hpp) | pointer comparison | `7aea5a37b29aa0c3` |
| [libei `libeis-device.c`](https://gitlab.freedesktop.org/libinput/libei/-/raw/main/src/libeis-device.c) | keys dropped before start | `f3aefb40b97e4f44` |
| [fcitx5 `waylandimserverv2.cpp`](https://raw.githubusercontent.com/fcitx/fcitx5/master/src/frontend/waylandim/waylandimserverv2.cpp) | what an input method forwards | `4c6bb63dac958b1c` |
| [wlroots `wlr_seat_keyboard.c`](https://gitlab.freedesktop.org/wlroots/wlroots/-/raw/master/types/seat/wlr_seat_keyboard.c) | modifiers on keyboard switch | `a19a9af3686bff2c` |
