# The next sitting: the first boot without M1, then every port and device

Prepared December 6, 2026, offline. Nothing in this plan has run yet.

## For the owner

- The [December 5 sitting](26b131-v9.1-update.md#december-5-sitting-results) showed that the basics
  work on the installed system:
  - the display driver and the brightness keys;
  - the keyboard light;
  - USB and Ethernet;
  - Wi-Fi;
  - the sleep hardware;
  - the speakers, under protection.

  How well and how efficiently they work is still open.
- The next sitting starts with the Recovery visit, so the Mac can start Linux by itself. After that
  it checks every port and device we haven't tried yet, using what is already installed.
- Touch ID comes last, and only if its checklist passes.
- HDMI and the SD card reader come with a small update, [v9.2](26b131-v9.2-update.md), built and
  tested offline. The December 5 logs found the HDMI failure: one register size.
- **M1 runs the checks over SSH** ([M1's runbook](26b131-next-sitting-m1-runbook.md), December 6).
  Your hands do only what needs hands: Recovery, the power button, cables, the lid, listening,
  looking and fingers. M1 asks for one action at a time and confirms it from the Mac's own events.

## Why the Lab didn't start Linux without M1

- The Lab still has the USB1 boot object from December 1. That object waits for M1 to send Stage 2
  over the cable, so without M1 it stops at its USB wait. That's expected, and nothing is damaged.
- What you staged on December 5 is the standalone Stage 1. It becomes the Lab's boot object only
  at the Recovery visit, through the line in `tools/ssd-stage1/recovery-command.txt`, pasted in
  the Lab's Recovery.
- After the visit, choosing the Lab starts Linux from the SSD by itself. The new Stage 1 keeps the
  USB path for M1 as a fallback.

## Where things stand (December 5)

| Component | State | Evidence |
| --- | --- | --- |
| Internal display, driver and brightness keys | Works | `apple-drm` drives 3456 × 2234; F1/F2 |
| Keyboard light | Works | Control + F1/F2 |
| USB-C data and Ethernet | Works | 11 USB devices; adapter at 1 Gb/s; 347–681 Mb/s received |
| Wi-Fi | Works | 260–300 Mb/s each way on the LAN |
| Speakers | Play under protection; tone open | Quiet stage, cutout and ladder to −20 dBFS passed; rattle at higher gain |
| Sleep hardware | Ready to test | Deep-sleep mailbox, lid switch, PMU clock as a wake source; suspend off on purpose |
| Internal SSD | Works; synced writes slower | 2.05 drive flushes per synced write, FUA off |
| Headphone jack, camera | Worked December 3 | Quality not compared |
| External displays over USB-C | Wired in the tree, never tried | Two external display processors routed to all three ports |
| HDMI | Not wired | v9's attempt stopped the display driver |
| SD card reader | Not in the tree | Genesys GL9755 on internal PCIe |
| Touch ID | Kit built, not run | `native/boot/26b131-touchid-update.md` |
| Boot without M1 | Stage 1 staged | Recovery visit pending |

The [voicing study](../../research/j716c-speaker-voicing-study.md) finds the speaker rattle most
likely came from the lab profile's hard clamp, which clipped the woofer lanes on bass. Missing EQ
was not the cause. The fix is a capped voicing profile that limits loudness before macOS's
voicing chain rather than after it.

## The sitting, in order

### 1. The Recovery visit and the first boot without M1 (about 40 minutes)

As in the [SSD install plan](../storage/j716c-ssd-install-plan.md), steps 6 and 7, and section 3.3
of the [M1 handoff](26b131-v9-ssd-m1-handoff.md). Keep M1 connected only as a fallback.

Then, in Linux:
- `findmnt /`;
- `ilinux-hw-report`;
- the sleep check again, from `tools/usb1-omarchy/ssd/sleep-check/command.txt`. It now records a
  boot that M1 didn't send.

### 2. Ports and devices, with what is installed (about an hour)

| Test | How | Pass |
| --- | --- | --- |
| USB-C displays | A USB-C monitor, or a USB-C to HDMI or DisplayPort adapter that uses DisplayPort Alt Mode (not a DisplayLink adapter). Each of the three ports, both plug orientations, then two displays at once if you have them | Picture at the monitor's native mode; `hyprctl monitors` lists it; sound through the display if it has speakers |
| USB hotplug | Unplug and replug the Ethernet adapter; a USB stick in each port; a USB-C charger on each port | Ethernet comes back; the stick mounts, reads and writes; charging shows in `upower -d` |
| Thunderbolt | Optional, only if you have a Thunderbolt dock or drive | It appears in `boltctl` or `lspci` |
| Bluetooth | Pair headphones or a mouse from Omarchy's menu, then reboot | Pairs, plays and reconnects by itself |
| Headphone jack and microphones | Play music on wired headphones; record ten seconds and play it back | Clean playback; a clear recording |
| Camera | Stream in the browser, then in macOS in the same light | Picture; note any colour or noise difference |
| Trackpad and keys | Force click, haptic feedback, three-finger gestures, the F-row media keys | Each one works |
| Lid | `libinput debug-events`, then close and open the lid halfway | Lid switch events; nothing sleeps yet |
| Battery and charging | `upower -d` on MagSafe, USB-C and battery | Charge, rate and state look right |
| Idle power | `ilinux-power-check` at idle for 10 minutes | Compared with the macOS reference (v8 was about 22 W above macOS) |
| Sleep self-test | Step 2 of the [suspend plan](../power/j716c-suspend-plan.md), with your OK | Each test depth returns by itself |

The community tree already routes two external display processors to all three USB-C ports, and
the installed kernel has the DisplayPort Alt Mode, Type-C PHY and display drivers. Nobody has
plugged in a display yet, so this is the cheapest new feature to try.

### 3. Speakers: a matched comparison with macOS

Follow the [voicing test plan](../../research/j716c-speaker-voicing-test-plan.md):
- one excerpt, at matched levels on both systems, with the gain and filter state recorded;
- the capped voicing profile from the study (VM job 106 checked it; it isn't on the Mac yet).

### 4. Touch ID: last, and only if its checklist passes

The procedure is [Touch ID on the installed system](26b131-touchid-update.md). It recommends this
sitting, as the last item, only after the standalone boot works and its controls have passed.

- **Before the sitting, on macOS (its section 2):**
  - C1: a fresh Time Machine backup, with one file restored to prove it reads.
  - C2: the FileVault recovery key, checked with `fdesetup`.
  - C3: a rehearsal of M1 as the DFU host, to find which USB-C port is this Mac's DFU port. The
    port is uncertain on the 16-inch.
  - C4, optional: FileVault off for the trial only. That shrinks the worst case from a DFU restore
    to losing the keychain and Touch ID fingerprints.
  - The Recovery visit comes before Touch ID (step 1 above), as its C5 asks.
- **In the sitting (its section 3):**
  - Stage A installs with Touch ID off and doesn't touch the Secure Enclave.
  - Stage B turns it on. Then stop, start macOS and check Touch ID, the keychain and FileVault
    (checkpoint B) before any Linux fingerprint.
  - Stage C enrols one finger, matches a few times and restarts once. Checkpoint D checks macOS
    again.
  - Each step records a read-only evidence snapshot.
- **The risk that remains:** every Linux match rewrites two records in the Secure Enclave's
  anti-replay file that every system shares. The checkpoints catch a surprise after it happens;
  they can't prevent it. The backup is the real protection.
- If the sitting runs long, Touch ID moves to the next one. Stage A can run at any time.

### 5. What needs an update first (v9.2)

[v9.2](26b131-v9.2-update.md) is built, tested offline and pushed (its lines pin `7793b3d`). It has
three variants, one pasted line each: `hdmi`, `sd` and `all`. Run `hdmi` first, check, then `all`.

- **HDMI, second attempt.** The v9.1 update saved v9's boot logs on December 5, and they show why
  the display driver didn't start:
  - the HDMI port's PHY driver needs that PHY's core register bank to be at least 0x2c400 bytes, and
    v9 kept a USB-C PHY's 0x2c000;
  - the display waited for the PHY, and USB-C waited for the display.
  - The `hdmi` tree is kit v9's wiring with that one size fixed. It's revertible like v9.1, and the
    revert line works over Wi-Fi.
- **SD card reader.** macOS shows a Genesys GL9755 (`pci17a0,9755`) on internal PCIe port 1, and
  the installed kernel has its driver (`sdhci-pci`).
  - No community T6050 tree describes that port. It needs a port node of our own: the port's
    registers, interrupt and IOMMU, and its reset, clock-request and power lines, which macOS's
    device tree lists.
  - Without a card, the test only shows that the reader appears. Any SD card, or a microSD card
    with an adapter, makes it a real test.

## What to bring

- A USB-C monitor, or a DisplayPort Alt Mode adapter and a monitor;
- an HDMI display and cable (for v9.2);
- the Ethernet adapter, a USB stick, wired headphones, and Bluetooth headphones or a mouse;
- an SD card if you get one, and a Thunderbolt dock or drive if you have one;
- M1 and its cable, as a fallback.

## Before the sitting (offline)

1. ~~Copy the saved logs off the EFI partition~~: done December 6. The second HDMI attempt was
   designed from them.
2. ~~Push v9.2 and render its paste lines~~: done December 6 (`7793b3d`, `f4f4dbb`).
3. Run the Touch ID controls on macOS (C1 to C3), then decide on C4.
   - C1's backup is done: Time Machine finished on December 6, and the backup disk keeps the October 13,
     November 13 and November 30 backups too. Restoring one file from it is still to do.
   - C2 (the recovery key) and C3 (the DFU rehearsal with M1) are still to do.
4. The speaker profile: M1 applies stage A over SSH from `make_voicing_profile.py`, boot-local as on
   December 5, so nothing needs packaging. The excerpt (your choice) and its offline renders are
   still needed for the listening part.

### Copy the saved logs

Paste this in Terminal on this Mac, in macOS. It asks for your Mac password, mounts the EFI
partition read-only for a moment and copies only its `ilinux-logs` folder into the private `build/`
folder. Then it unmounts the partition. The logs carry blanked IDs, but they stay private anyway:
summarize them, never commit them.

```bash
(r="$HOME/Documents/iLinux/ilinux-publish"; o="$r/build/m5-efi-logs-$(date +%Y%m%d-%H%M%S)"; d=$(diskutil list internal | awk '$2=="EFI" && $3=="EFI" {print $NF}'); [ "$(diskutil info -plist "$d" 2>/dev/null | plutil -extract TotalSize raw -o - - 2>/dev/null)" = 2147483648 ] || { echo "The 2 GiB EFI partition was not found. Stop here."; exit 1; }; m=$(mktemp -d) && sudo diskutil mount readOnly -mountPoint "$m" "$d" >/dev/null || { echo "Could not mount the EFI partition. Stop here."; exit 1; }; [ -d "$m/ilinux-logs" ] && mkdir -p -m 700 "$o" && sudo cp -R "$m/ilinux-logs/." "$o/" && sudo chown -R "$(id -u):$(id -g)" "$o"; c=$?; sudo diskutil unmount "$d" >/dev/null; rmdir "$m" 2>/dev/null; [ "$c" = 0 ] || { echo "No logs copied. Stop here."; exit 1; }; chmod -R go-rwx "$o"; echo "Copied the Linux logs from the EFI partition to $o:"; ls "$o")
```

It was tested against a fake disk only: a run with logs, one without, and a wrong partition. Each
left the partition unmounted.

## Not covered yet (later)

- ProMotion (variable refresh), HDR/XDR brightness and True Tone;
- the ambient light sensor;
- the Neural Engine and the video decode and encode engines;
- the Thread radio;
- deep sleep;
- NVMe FUA for faster synced writes;
- memory-controller scaling;
- the matched benchmark comparison with macOS.
