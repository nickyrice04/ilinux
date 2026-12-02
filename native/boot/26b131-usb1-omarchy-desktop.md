# USB1 Lab: Omarchy desktop image for the J716c, December 1, 2026

**Update, December 2:** the first boot reached the desktop; Wi-Fi did not connect. Kit v5
replaces the Wi-Fi driver module: [Wi-Fi fix](26b131-usb1-omarchy-wifi-fix.md).

Offline work only. Nothing described here has run on the Mac. It changes no boot policy,
firmware, partition or startup disk, and Linux cannot reach the internal SSD. A physical
boot needs the owner's go-ahead and M1's review of the sender.

## Summary

The [18-CPU result](26b131-usb1-ctrr-quiet-native-m1-2026-12-01-result.md) removed the
last known blocker for the matched community stack. This image takes that same boot and
adds what the exact-board owner reports working on this firmware build: the GPU, the
internal panel at 120 Hz, Wi-Fi, Bluetooth, the trackpad, sensors and CPU frequency
scaling, under the project's Omarchy desktop.

- The first-stage loader on the Lab and the Stage 2 bytes are the ones that booted 18 CPUs.
- No further Recovery visit or security setting is needed. The Lab is already Permissive
  with Kernel CTRR disabled, and nothing below depends on boot policy.
- The root file system is 2.8 GB, far more than the existing sender can stage. A new
  sender mode stages it above the first stage's heap and reads every byte back.
- Two boot kits are prepared. `desktop` hands the GPU and the panel to Linux.
  `framebuffer` is the fallback: the same system on the firmware's picture, drawn in
  software.

## What the image contains

| Part | Identity | Evidence |
| --- | --- | --- |
| Stage 2 | Aura `9da61857f9d9`, the quiet USB1 build, SHA-256 `9c29c777…4c1d` | Confirmed on this Mac: these bytes started 18 CPUs. The binary carries the J716c GPU and display hand-off code. |
| Kernel | `cameroncooper/linux` `a59e709c7377`, release `7.3.0-j716c-bringup-unified`, Image SHA-256 `623256d6…2eae` | Same source as the 18-CPU boot, in the owner's full configuration (10,123 options, no substantive difference). This configuration has not run on this Mac. |
| Device tree | The owner's `t6050-j716c`, projected by [`desktop_dt.py`](../../tools/usb1-omarchy/desktop_dt.py) | Enables nothing beyond the tree that booted here. The SSD controller, the clock chip and the right USB-C port group are disabled. |
| Base root | 31AZ v4, 2,819,350,337 bytes, SHA-256 `7ae349d3…4ba0` | Omarchy userspace, Hyprland 0.56.2, Aurora Mesa and Vulkan `10161a78e60`, 1,749 modules from the kernel build. Boots to the login manager in the VM. |
| Add-on archive | 27 entries, unpacked after the base root | This Mac's Wi-Fi/Bluetooth and trackpad firmware, and the [overlay](../../tools/usb1-omarchy/overlay-root). |
| Command line | `console=tty0 earlycon keep_bootcon rdinit=/init rw loglevel=4 panic=0 arm64.nomte` | The 18-CPU boot's words plus `arm64.nomte`. Stage 2 appends `idle=nop arm64.nowfxt`. |

The firmware files come from this Mac's own 26B131 restore bundle, the same build the
Lab loads. [`firmware.py`](../../tools/usb1-omarchy/firmware.py) checks the Wi-Fi image
against its manifest by SHA-384, refuses a per-unit ticket and converts the trackpad
image to the layout the kernel driver reads. Apple firmware and the device tree stay in
the ignored build directory.

## What to expect

| Feature | Expectation | Basis |
| --- | --- | --- |
| 18 CPUs | Confirmed here | December 1 result, diagnostic configuration of the same source |
| CPU frequency scaling | Likely | Owner's report. Each session starts capped near 2 GHz, as the owner's runtime does. `sudo ilinux-cpu full` lifts the cap once temperature sensors answer. |
| Internal panel, 3456×2234 at 120 Hz | Likely | Owner's report on 26B131. Only this Stage 2 lineage admits the 26B131 display firmware. |
| GPU (G17C) | Likely | Owner's report: GLES readback and native Vulkan. The Mesa in the root admits the T6050 G17C by itself (see pitfall 5). |
| Keyboard | Human-reported working here | Owner's report from the 18-CPU boot. The driver is built in. |
| Trackpad | Likely | Needs the firmware file, now present. Not yet loaded on this Mac. |
| Wi-Fi | Likely | Owner's report: DHCP and SSH from a RAM root. |
| Bluetooth | Partial | Owner's report: start-up and LE discovery. Pairing and audio are unqualified. |
| Sensors and fan speed | Likely | Owner's report: read-only. Firmware keeps fan control. |
| Battery and charger | Unknown on this board | Works on the 14-inch M5 Pro with this kernel family. Loaded 30 s after start-up, away from early boot. |
| Shutdown and restart | Likely | SMC reboot driver built in. |
| Idle power | Warm, drains faster | Stage 2 adds `idle=nop`: idle cores spin. The owner's `j716c.wfi=probe` opt-in is left for a later kit. |
| Sound, microphones, headphone jack | Not in this stack | No audio nodes in the owner's tree. |
| Camera, Touch ID, keyboard backlight, ambient light | Not in this stack | Not described in the owner's tree, or need per-unit calibration. |
| USB-C data, external displays | Off | The owner's runtime keeps the right port group disabled. The left ports are not described. |
| Internal SSD, clock chip | Off by design | Linux cannot touch macOS storage or the shared clock offset. Time comes from the network. |
| Suspend | Off | Not qualified. Closing the lid only locks the screen. |
| Firewall | Off | The image's firewall needs nftables, which this kernel is built without. |
| Brightness control, lid switch | Unknown | No report for this board. |

Newer community trees add audio, the camera and USB-C on this board, on a different
kernel, loader and firmware pairing. Moving to them on 26B131 would cost the internal
panel until their loader admits this firmware, so they are a later, separate step.

## Pitfalls checked

Each of these was a candidate for "one more setting". None needs a Recovery visit.

1. **Boot policy.** Confirmed done: Permissive with Kernel CTRR disabled. Wi-Fi, GPU and
   display support are data and drivers, not policy.
2. **Memory tagging.** This Stage 2 hands the tag store to Linux as ordinary RAM and this
   kernel enables tagging when the CPU offers it. `arm64.nomte` keeps it off, as every
   community M5 boot does. It uses the same override table as `arm64.nowfxt`, which
   Stage 2 already appends.
3. **Hand-off switches.** Stage 2 reads `j716c,gpu-handoff` and `j716c,dcp-handoff` as
   32-bit device-tree values under `/chosen`, never from the command line. The GPU and
   display nodes must be disabled in the tree that is sent. The projector enforces both.
4. **Matched pair.** The kernel refuses the G17C without four properties only this
   Stage 2 writes. The Stage 2 bytes contain that code and its opt-in names.
5. **Mesa gate.** Mesa `10161a78e60` admits the T6050 G17C outright
   (`agx_params_m5_supported`). Its `ASAHI_M5_BRINGUP` variable only matters for the
   M5 Pro, which is why the 14-inch reports mention it.
6. **Compositor pixel format.** The abort reported on a 14-inch came from another
   kernel's display patch. The pinned driver advertises XRGB8888 on the primary plane.
7. **Firmware pairing.** Both firmware files come from the 26B131 bundle. The Wi-Fi
   ticket is the board's global one. No firmware compression is used: the kernel has none.
8. **Leftovers in the base root**, found by booting its default target in the VM:
   - proxy variables from the USB-tethered sessions, which would break every download
     over Wi-Fi;
   - a first-boot hardware provisioning job armed to run before the login screen with no
     time limit;
   - a locked account password behind the lock screen;
   - suspend on lid close;
   - a firewall unit that can only fail on this kernel;
   - no clock chip, so the clock would start months behind.

   The add-on archive replaces, disarms or masks each one.
9. **Failed-boot counter.** iBoot counts boots that end without a clean shutdown and
   offers Recovery when the count is high. This Stage 2 does not clear it on this chip.
   Linux clears it when its SMC reboot driver starts, and macOS clears it too. End a
   session with a normal shutdown.
10. **Size limits.** Stage 2 reads the initramfs length as 32 bits and unpacks gzip only
    up to 1 GiB. The 2.85 GB initramfs is passed in place with a length record, and the
    kit builder checks the bound.
11. **Unused power domains.** `pd_ignore_unused` is not used. The pinned kernel powers
    unused domains off through a second path that ignores it, and that path already ran
    here without error.
12. **Watchdog.** This Stage 2 build leaves no watchdog armed for Linux. With `panic=0` a
    kernel failure stays on the screen.

## Transfer

The existing sender stages the image inside the first stage's 128 MiB heap, which limits
it to about 110 MB. [`usb1_ramroot.py`](../../tools/m1n1-client/usb1_ramroot.py) renders
the same pinned upstream sender with eight edits:

- The image is a small **boot kit** plus the unchanged **base root**:
  kit head (Stage 2, device tree, kernel, length record), base root, kit tail (add-on
  archive, command line, end marker).
- It is staged at a 32 MiB-aligned address above the sender's own 1 GiB client heap, with
  at least 8 GiB of RAM left above it.
- The head and tail are read back and compared. The base root is written in 1 MiB steps,
  each read back before the next.
- Board, chip and parked-secondary guards, the run-base patch and the single vector call
  are the upstream ones.

Expect the transfer to take several minutes. The 18 MB image took about 3 s including
readback. At that rate 2.87 GB takes about 8 minutes. The larger steps may be faster, and
an incompressible payload may be slower: allow for twice that. This is unmeasured.

## Offline results

- **Sender:** 21 unit tests pass. In the isolated VM the whole rendered sender ran
  against the real upstream transport code and a simulated peer:
  the good case staged a byte-exact image above the client heap and vectored once.
  Corrupt head, base and tail, wrong board, an unparked secondary, too little RAM, a
  changed base root and a client heap above RAM were each refused before the vector call
  for its own reason. A lost acknowledgement made exactly one attempt and exited non-zero.
- **Image tools:** 25 unit tests pass, and 11 of 12 mutations are caught. The survivor
  removes a check that a later check repeats.
- **Root:** the exact kernel booted the exact initramfs (base root, padding, add-on) to
  the image's default target in a VM with no disk, network or display hardware. Firmware
  hashes, sudo, the account password, the missing proxy, the disarmed provisioning job,
  suspend, the clock floor, the battery loader and module resolution all checked, with
  no failed unit. The VM cannot exercise the GPU, the panel, Wi-Fi or input.
- **Kits:** the two kits differ only in the device tree. Stage 2 and the tail are
  byte-identical.

Not established by any of this: the hand-offs on this unit, the compositor on the real
panel, Wi-Fi association, trackpad firmware load, battery driver start, transfer time,
and behaviour beyond the first minutes.

## M1 handoff

Private files, by the same delivery route as the USB1 bundle, into `build/usb1-omarchy-m1/`:

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `omarchy-kit.bin` | 52,253,425 | `4343b50628bb427ab36e533dd4ae898fa9a97dac6defab0f6204dc28d71dcc4f` |
| `omarchy-kit-framebuffer.bin` | 52,253,391 | `43bfae17fa21ba6c87987d4631fe7279124bd842d4d02e2e398bd03023328d43` |
| `omarchy-base.cpio.zst` | 2,819,350,337 | `7ae349d3597f19bae17638dcc0d6ddf32da843850f08c6e6b57d39fa95564ba0` |

Review and check, all offline:

```sh
python3 -I -B tools/m1n1-client/test_usb1_ramroot.py
python3 -I -B tools/m1n1-client/usb1_ramroot_supervisor.py --host-tools-root <host tools>
python3 -I -B tools/m1n1-client/usb1_ramroot_supervisor.py --host-tools-root <host tools> --profile framebuffer
```

The supervisor is new and separate: `usb1_supervisor.py` and its receipts are untouched.
It reuses the December 1 sender preparation, the pinned client library and toolchain. The
default mode opens no port. Points worth an independent look:

- the eight edit sites and the rendered digest `13efc7dd…19e8`;
- staging above `u.heap_top` instead of `p.memalign`, and the 8 GiB margin;
- the per-megabyte readback through `iface._readmem_one`;
- the 120 s timeout around the cache clean of a 2.9 GB span;
- the event filter: head, ten base steps, base digest, tail, then the vector line;
- the deadline, 1800 s by default and 300 to 3600 s by option. The 120-second rule of
  the diagnostic runs cannot hold for this transfer and needs M1's own replacement.

One armed run, after the owner selects the Lab and reports the USB controller ready:

```sh
python3 -I -B tools/m1n1-client/usb1_ramroot_supervisor.py --host-tools-root <host tools> \
    --arm --run-dir build/<fresh name>
```

`events.jsonl` in the run directory shows progress. Never resend after an uncertain
acknowledgement.

## The owner's part

1. Connect the charger and the same USB cable as before. Have a phone ready to film the
   screen.
2. Shut down. Hold the power button, pick the Lab once (not as the default), and wait for
   the USB controller message. Tell M1.
3. Wait through the transfer. Then Linux prints its start-up text, unpacks the root in
   under a minute, and the Omarchy desktop appears.
4. Open a terminal and run `ilinux-hw-report`. Join Wi-Fi with `nmtui`. Photograph the
   report.
5. Shut down from the Omarchy menu or with `systemctl poweroff`. The next start is
   Macintosh HD.

If the screen stays black or frozen for two minutes: try Control-Option-F3, with Fn held
too if that does nothing, for a text login (account `omarchy`, password in
[`session-account`](../../tools/usb1-omarchy/overlay-root/usr/share/ilinux/session-account))
and run `ilinux-hw-report` there. Otherwise hold the power button, start macOS and
report the last thing on screen.

## After the run

| Result | Next step |
| --- | --- |
| Desktop on the panel, report mostly OK | Record it. Work on idle power, the full frequency range and persistence from inside the session or with a new kit. |
| Linux text, then no desktop | Read the report on the text console. Likely the compositor or the GPU. Next run: `--profile framebuffer`. |
| Black screen after the transfer | The display hand-off or early kernel. Next run: `--profile framebuffer`, which keeps the firmware's picture and records whether the display checks pass. |
| Desktop works with `framebuffer` only | The base system is good. The report's "loader said" line and the kernel log narrow the hand-off fault. |
| Transfer refused or stopped | Nothing started on the Mac. Report the last event label. Do not resend in the same Lab selection. |
| Restart or hang within minutes | Hold the power button, start macOS, report the timing. macOS clears the failed-boot count. |

A later kit can change the command line without touching the base root. See the
[kit tools](../../tools/usb1-omarchy/README.md).
