# Keymap SIGBUS robustness fix · experimental · 21 December 2026

**Dec 22 follow-up.** The compiled keyboard checks exercised the revised functions on private sockets. The combined seven-patch candidate corrected the modifier order in 48 switches. Full compositor and desktop testing remain on hold. The earlier findings below describe their original stage.

**This is an experimental fix for a future supervised integration. It is offline only.** It has not been compiled, run in a compositor, applied to the installed system or submitted upstream. Everything below was checked with small text files and synthetic Python fixtures, run as one `nice -n 19` process at a time. No application, device, compositor, real shared memory or out-of-space test was used.

## The fault

At 14:21:18 the Hyprland session (v0.56.2) took SIGBUS (BUS_ADRERR) in `memcpy` in `CInputMethodKeyboardGrabV2::sendKeyboardData`. The fault was at the first byte of a 49,152-byte mapping of an unlinked `/dev/shm` file. The full incident is in the [incident README](../README.md).

- `allocateSHMFile` and `allocateSHMFilePair` only call `shm_open`, `shm_unlink` and `ftruncate`, so the keymap file is sparse.
- tmpfs allocates a page on the first store. When the shared tmpfs is full, a store through the `MAP_SHARED` mapping raises SIGBUS.
- `pwrite` to the same file reports `ENOSPC` instead, or a short count and then `ENOSPC`.
- In the baseline, the keymap's trailing NUL is not copied. It comes from the zero-filled hole at offset `length()`, and the advertised size is `length() + 1`.

## The patches

| Patch | Files | sha256 (16) |
|---|---|---|
| [0001](patches/0001-helpers-inputmethodv2-write-the-grab-keymap-with-a-checked-write.patch) helpers, inputmethodv2: write the grab keymap with a checked write | `src/helpers/MiscFunctions.{hpp,cpp}`, `src/protocols/InputMethodV2.cpp` | `5db20d60d0536b1b` |
| [0002](patches/0002-keyboard-seat-checked-keymap-writes-and-no-invalid-fd-delivery.patch) keyboard, seat: checked keymap writes, no invalid keymap fd delivery | `src/devices/IKeyboard.cpp`, `src/protocols/core/Seat.cpp` | `d9aeb2aeeb0f15f8` |

`tools/make_patches.py` regenerates both patches from the read-only lab sources. It makes exact, unique string edits in memory and refuses any base other than v0.56.2. `make_patches.py check` compares the result with the committed files.

### `writeSHMFile(int fd, const char* data, size_t len)`

This is a new helper next to `allocateSHMFilePair`. It is a bounded `pwrite` loop:

- `EINTR` is retried.
- A short write continues from where it stopped, at offset `done`. The file offset is never moved.
- Any other error returns `false`, with `errno` left as the kernel set it (for example `ENOSPC`).
- A return of 0, or a count larger than what was asked for, is treated as no progress: it returns `false` with `errno = EIO`. It never writes or reads past `len`.

Callers write `length() + 1` bytes from `c_str()`, so the NUL is written explicitly instead of relying on the hole.

### Behaviour

- **Grab (`sendKeyboardData`).** On a failed write, the error is logged with the saved `errno` and nothing is sent: no keymap, modifiers or repeat info. The descriptor is closed on return and the unlinked file is freed. `m_lastKeyboard` is now set only after a successful write, so a later call for the same keyboard retries. In the baseline it was set first, so after any failure that keyboard's keymap was never sent to that grab.
- **Keyboard (`updateKeymapFD`).** Both keymaps are written through the read-write descriptors before those are closed. If either write fails, no keymap descriptor is kept, the same as the existing allocation-failure path. This also removes a baseline leak: when only one of the two `mmap` calls failed, the other mapping was never unmapped.
- **Seat (`CWLKeyboardResource::sendKeymap`).** If there is no valid keymap descriptor, it logs and returns without recording the keymap as sent. Before, it sent fd −1. libwayland cannot dup that fd (`wl_closure_marshal` → `wl_os_dupfd_cloexec` fails), so the event fails to marshal, `client->error` is set and the client is disconnected. The next keymap update is now delivered normally.
- **Success.** Events, file contents, size, descriptor numbers, read-only and `FD_CLOEXEC` flags, and log lines are identical; the tests compare the baseline and patched runs directly. The one difference is not visible to clients: when the keymap length is a multiple of 4096 (including 0), writing the NUL allocates one more tmpfs page.
- **Includes.** `<unistd.h>` is added to MiscFunctions.cpp. `<cerrno>` is added to InputMethodV2.cpp and IKeyboard.cpp, because they now read `errno` directly. `<sys/mman.h>` is left in place, although the patched keyboard paths no longer need it.

### Alternative considered

Weston reserves the space with `posix_fallocate` in an `EINTR` loop when it creates the file (`os_create_anonymous_file`), and its comment names this SIGBUS. That would keep the mappings. I chose the write path instead because it removes the shared-mapping store entirely, reports short writes and errors directly, and leaves the shared helpers unchanged. Reserving space in `allocateSHMFile` would also affect the other users of the helpers, such as the DMA-BUF format table. That is a reasonable follow-up, but a broader change.

## Analogous paths reviewed (v0.56.2)

| Path | Status |
|---|---|
| `CInputMethodKeyboardGrabV2::sendKeyboardData` (InputMethodV2.cpp) | The crash site. Fixed by 0001. |
| `IKeyboard::updateKeymapFD` (IKeyboard.cpp) | Same mmap + memcpy pattern for both keymaps, plus the leak described above. Fixed by 0002. |
| `CWLKeyboardResource::sendKeymap` (Seat.cpp) | Sent fd −1 after a keymap failure, which disconnects the client. Guarded by 0002. |
| `CEis::getKeymap` and its caller (managers/input/Eis.cpp) | Already skips fd −1 (`if (_keymap.m_fd != -1)`). No change needed. |
| `CVirtualKeyboardV1Resource` `setKeymap` (VirtualKeyboard.cpp) | Read side, a different class of risk and not patched. It maps a client fd with `MAP_PRIVATE` for the client-supplied `len` and calls `xkb_keymap_new_from_string`. A client file shorter than `len` can raise SIGBUS in the compositor, and a missing NUL lets the parser read past the mapping. It deserves its own review, for example reading with a bounded `pread` or using `xkb_keymap_new_from_buffer` with the length. |
| `LinuxDMABUF` format table (LinuxDMABUF.cpp) | Not keyboard. Same pattern (`allocateSHMFilePair`, whose result is not checked, then `MAP_SHARED` and `std::ranges::copy`), so it has the same SIGBUS exposure on a full tmpfs. `writeSHMFile` could be reused there later. Out of scope here. |

## Upstream status (public source, fetched 21 December 2026)

- **No upstream fix found.** Hyprland `main` still has the same mmap + memcpy in both keyboard paths and the same `sendKeymap`.
- **The patches do not apply exactly to `main`.** `main` logs with `LOG(...)` instead of `LOGM(...)` and `Log::logger->log(...)`, and its SHM helpers start near line 274 of MiscFunctions.cpp. Rebasing means renaming those calls and re-anchoring the hunks; the logic carries over unchanged.
- **wlroots `master`** uses the same unguarded pattern in `wlr_keyboard.c`, and its `util/shm.c` only uses `ftruncate`.
- **Weston** uses `posix_fallocate` (see the alternative above).
- **libwayland** behaves as described: `connection.c` dups each fd argument with `wl_os_dupfd_cloexec`, and a marshalling failure sets `resource->client->error = true` in `wayland-server.c`.
- All six lab files the patches touch or the review cites are byte-identical to the `v0.56.2` tag. The fetched copies were compared, hashed and then deleted; nothing was submitted anywhere.

| Source | sha256 (16) |
|---|---|
| `https://raw.githubusercontent.com/hyprwm/Hyprland/v0.56.2/src/protocols/InputMethodV2.cpp` | `a1f5f7827fa44cff` |
| `…/v0.56.2/src/devices/IKeyboard.cpp` | `8a800efe9baa7f37` |
| `…/v0.56.2/src/helpers/MiscFunctions.cpp` | `065418241a3b40e2` |
| `…/v0.56.2/src/helpers/MiscFunctions.hpp` | `084844f04b5be8ca` |
| `…/v0.56.2/src/protocols/core/Seat.cpp` | `cc23bb8b4f1e44cd` |
| `…/v0.56.2/src/managers/input/Eis.cpp` | `44e0b31adeb223c0` |
| `https://raw.githubusercontent.com/hyprwm/Hyprland/main/src/protocols/InputMethodV2.cpp` | `d5b8235475215b8d` |
| `…/main/src/devices/IKeyboard.cpp` | `a19d7fd5b9fc3c01` |
| `…/main/src/helpers/MiscFunctions.cpp` | `44236f4771ec0ae5` |
| `…/main/src/protocols/core/Seat.cpp` | `1fae560e9071bf08` |
| `https://gitlab.freedesktop.org/wayland/weston/-/raw/main/shared/os-compatibility.c` | `a8ff60996d3d8efb` |
| `https://gitlab.freedesktop.org/wlroots/wlroots/-/raw/master/types/wlr_keyboard.c` | `3d131a6258c5fedd` |
| `https://gitlab.freedesktop.org/wlroots/wlroots/-/raw/master/util/shm.c` | `c244d3a2c999b312` |
| `https://gitlab.freedesktop.org/wayland/wayland/-/raw/main/src/connection.c` | `a6f8bf44091122ae` |
| `https://gitlab.freedesktop.org/wayland/wayland/-/raw/main/src/wayland-server.c` | `77bfc0fdf911cf82` |

## Tests

```sh
nice -n 19 python3 -IB summit/resilience/keymap/tests/test_keymap.py
nice -n 19 python3 -IB summit/resilience/keymap/tools/make_patches.py check
```

**Result on 21 December 2026:** 82 tests ran in about 10 s, with 12 expected baseline failures and no failures, errors or unexpected successes. GNU `patch -p1 -F0` on a temporary copy gave byte-identical results to the in-memory applier; the copy was then removed.

### How the tests work

- **Real code, fake syscalls.** `tests/cxxsub.py` is a strict interpreter for the small C++ subset these functions use. It runs the actual function bodies, cut from the baseline sources and from the patched sources, with RAII destructors at scope exit and `std::move`. Any construct it does not know raises an error instead of being guessed. A step budget turns an endless loop into a failure.
- **Fakes.** `tests/fakes.py` models:
  - a page-granular tmpfs that can be filled, with lazy allocation, SIGBUS on a store into an unbacked page, freeing of unlinked files, and fd and mapping accounting;
  - `pwrite` with `EINTR`, short-write, zero-return, over-report and errno injection;
  - the unchanged SHM helpers as sparse files;
  - a libwayland-like client that is disconnected by an fd argument it cannot dup.
- **Patch handling.** `tests/udiff.py` applies the committed patches strictly: exact lines and context, no fuzz, no offset. It also checks the reverse round trip.

### What the tests cover

- **Contract tests.** The same tests run on both variants, for the grab, the keyboard, the seat, and keyboard-then-seat end to end.
  - Expected baseline failures are marked and only count when the baseline fails in the expected way (SIGBUS or a failed assertion). Any other baseline error fails the run; this was checked by breaking the baseline on purpose.
  - Unmarked tests must pass on both variants. These include success paths at keymap lengths 0, 1, 4095, 4096, 4097 and 49151, deduplication, allocation failure, and `EINTR` plus short writes.
- **The 12 expected baseline failures:**
  - Grab: full tmpfs, partly full tmpfs, retry after space is freed, retry after a transient failure.
  - Keyboard: full tmpfs, space for the first keymap only, works again after space is freed, mapping leak after a one-sided failure.
  - Seat: client disconnected by fd −1, keymap delivered once the fd exists.
  - End to end: full tmpfs, then a write-path failure.
- **Incident repro.** The baseline faults at offset 0 of a 49,152-byte mapping in `memcpy`. The patched code returns after one `pwrite` of 49,152 bytes and sends nothing.
- **`writeSHMFile` unit tests:**
  - a single write and zero length;
  - `EINTR`, including a 1000-signal storm;
  - short writes capped at 1, 7, 4095, 4096 and 4097 bytes, with exact offsets;
  - mixed `EINTR` and short writes;
  - zero return, and over-reporting (both give `EIO` without over-reading);
  - immediate `ENOSPC`, and a partial write followed by `ENOSPC`;
  - other errno values, a bad fd and a read-only fd;
  - `errno` left alone on success.
- **Source and patch checks:**
  - the base hashes;
  - the generator matches the committed patches;
  - strict apply and reverse, and only the intended files are touched;
  - the headers are marked EXPERIMENTAL and carry no personal data;
  - no shared-mapping store remains in the patched keyboard paths;
  - the helpers are unchanged and sparse;
  - positional writes only;
  - `errno` is saved before logging, and `<cerrno>` is included;
  - the order of the retry and the seat guard.
- **Mutation check.** 13 deliberate breakages of the patched sources are each caught by at least one behaviour test. Removing the explicit `ro.reset(); roV1.reset();` in the keyboard failure branch is an equivalent change, since the local descriptors are closed on return anyway, so it is noted rather than counted.

### Model limits

- The interpreter does not model the `LOGM` macro's evaluation order. Saving `errno` before logging is checked in the source text instead.
- `allocateSHMFile` and `allocateSHMFilePair` use structured bindings, so they are modelled rather than interpreted. A source check confirms they only `ftruncate`.
- An `EINTR` storm that never ends would loop forever, as the existing `ftruncate` loop does.

## Before any integration (needs a fresh supervised slot)

1. Build the patched v0.56.2 tree, run `clang-format` and run Hyprland's own tests. None of this has been compiled yet.
2. Exercise the fixed paths with someone present. Use a nested or test compositor with a small private tmpfs, never the desktop's shared `/dev/shm`: one normal keymap delivery to an input-method grab and to a `wl_keyboard`, then a full-filesystem case to confirm the logged error, that no events are sent, that the client stays connected, and that delivery works after space is freed.
3. Decide whether to rebase onto Hyprland `main` and whether to add space reservation (the Weston approach) for the DMA-BUF table. Upstream submission is out of scope for this task.

## Files

- `patches/`: the two experimental patches.
- `tools/make_patches.py`: regenerates and checks the patches.
- `tests/test_keymap.py`: the test runner.
- `tests/cxxsub.py`, `tests/fakes.py`, `tests/udiff.py`: the interpreter, the fakes and the strict diff applier.
