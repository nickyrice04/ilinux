# J716c Neural Engine opt-in qualification (owner-run only)

Never run by the tooling author. Each stage runs only on the owner's word, one
stage per sitting, on AC power, and outside any power-measurement window. The
first failure stops everything. Never retry; reboot instead.

| Stage | Command | Touches the device | Firmware | Pass means |
|---|---|---|---|---|
| Q0 | `ane_qualify.py --stage q0 [--package DIR]` | no (read-only preflight) | untouched | preflight exit 0; package valid offline |
| Q1 | `... --stage q1 --owner-opt-in --report q1.json` | open, DRM_IOCTL_VERSION, GET_CAPS, close | not started (build-58 source) | `ane` 3.2.0, ABI 3, chip 17, section/exec sizes 16; stage, jobs and log unchanged |
| Q2 | `... --stage q2 --owner-opt-in --allow-first-bringup --package DIR --report q2.json` | one LOAD and one EXECUTE via the kernel's `ane-run.py` | **first bring-up** | exact output; `firmware_stage` = program; jobs +1; clean log |
| Q3 | `... --stage q3 --owner-opt-in --allow-first-bringup --package DIR --report q3.json` | 20 EXECUTEs | already up | first and last outputs exact; jobs +20; runtime-suspended within 30 s; clean log |

## Abort criteria (any stage)

- A step exits non-zero or times out (20 s for Q1, 180 s for Q2, 300 s for Q3).
- Any new ANE kernel line contains warn, error, fail, timeout, hung, refused,
  quarantine, wedge, BUG or call trace. This is deliberately conservative.
- `wedged` != 0, `firmware_stage` is quarantined or unexpected, the job count
  did not rise, or an output mismatches (`--max-ulp 0`).
- Another visible process holds `/dev/accel/accel0` (the node is 0666).

## Rollback

Reboot. The driver re-probes cold and stops at `probe`. Q2 and Q3 leave
firmware-visible memory mapped until reboot (upstream design). The driver
writes nothing persistent, and the kit writes only its new report file. Never
write `firmware_stage` in sysfs: its `store()` drives the bring-up.

## Program package (supplied by the coordinator; ML is out of scope here)

    DIR/manifest.json  {"hwx": "program.hwx", "hwx_sha256": "...",
                        "cases": [{"inputs": ["in0.bin"], "expected": "expected.bin"}],
                        "provenance": "...", "license": "..."}
    DIR/program.hwx, in*.bin, expected.bin   (regular files, not group/world writable)

Offline checks, before any device step: the sha256 pin, H17 magic and subtype
9, size at most 257 MiB, and the kernel's own `h16-sections.py` building four
sections within the build-58 limits (0x28 to 64 KiB, 4-byte aligned).
A small exact test such as `binary_add` (as run on the J704) is the
recommended first package.

## Pinned code

- `ane-run.py` sha256 `1ac2ab9b…a933` and `h16-sections.py` sha256
  `2728ecb5…06e7`, from aurora-silicon/linux 84734bd09c79,
  `tools/testing/selftests/drivers/ane`, GPL-2.0-only. They are run
  unmodified, and the kit refuses any other copy.
- `q1_probe.py` (MIT) holds the only device code written here: about ten lines,
  build-58 ioctl numbers measured with gcc.

## Offline self-test (no device)

    tools/sandbox.sh python3 -I -B "$PWD/qualify/ane_qualify.py" --offline-selftest "$PWD/work/qualify-selftest"

Result: 20/20 pass (`evidence/qualify-selftest.log`). It covers the pins,
package validation and refusals, the log classifier, opt-in gating, and live
stages stopping at preflight when the board is absent.
