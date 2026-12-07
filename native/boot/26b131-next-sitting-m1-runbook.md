# The next sitting: M1's runbook, automated over SSH

December 6, 2026. For M1's agent. The owner's plan is
[the next sitting](26b131-next-sitting-plan.md). The owner asked on December 6 that M1 be told the
exact tests and automate them as much as possible, over SSH. This runbook gives the order, the
commands, what passes and when to stop. **Nothing in it has run yet.**

## Where things stand (December 6)

- **Backup (Touch ID's C1):**
  - Time Machine's Back Up Now finished on December 6 and the log records "Backup succeeded".
  - The backup disk now holds four backups: October 13, November 13, November 30 and December 6.
  - Before the backup the owner copied the whole EFI partition into the private `build/` folder,
    which the backup includes. Its device tree matches v9.1's pin and its `stage2.bin` matches the
    SSD image's pin.
  - Still open in C1: restoring one file, to prove the backup reads.
- **Still open for Touch ID:** C2 (the FileVault recovery key) and C3 (the DFU rehearsal with M1).
- **Pinned lines:**
  - v9.2 at `7793b3d`;
  - the Touch ID install at `fd2751a`;
  - the sleep check at `6163c12`;
  - this runbook's tool at the commit named in its `fetch-command.txt`.
- **Boot policy:** the Lab still has the USB1 boot object until the Recovery visit.

## Ground rules (unchanged)

- The owner approves each step that changes something. The steps that need approval are marked.
- The only boot policy change is the Recovery visit's enrolment line.
- Speakers run only through speakerguardd's guard and the staged tool, as on December 5.
- Logs and reports are private: summarize them, never commit them. Never put any of these in the
  repository:
  - IDs, MAC addresses or serial numbers;
  - host names or network names;
  - Bluetooth device names;
  - the owner's audio or pictures.
- **Automation:** M1 runs every check over SSH. The owner's hands do only what needs hands:
  - Recovery, the power button and the startup options;
  - cables, the lid and fingers;
  - judging what they see or hear.
- **Pacing:** M1 asks for one action at a time and confirms it from the events before asking for the
  next.

## SSH for this sitting

- Use M1's temporary SSH as before:
  - a key-only login with M1's own short-lived key;
  - a firewall rule that admits only M1's address;
  - a time limit, then the usual cleanup.
- The account is `omarchy`. `sudo -n` needs no password on the installed system.
- This sitting restarts Linux several times (v9.2, Touch ID). There are two ways to keep SSH across
  restarts; M1 chooses:
  1. **Re-arm after each start:** the owner pastes M1's setup line again, once per boot.
  2. **Preferred, if M1's tool can do it safely:** one arm for the whole sitting that survives
     restarts. That means an enabled unit plus the rule, removed by a deadline timer and by the
     cleanup. It must end by itself at the deadline even if M1 is gone, and the cleanup must
     remove it completely.
- **Use Wi-Fi for SSH.** v9's failure left Wi-Fi up, so the revert line can always run. The
  Ethernet adapter is a test device here, not the SSH path.

## Restarts

- A restart from Linux comes back in macOS, the default startup disk. To return to Linux:
  1. The owner shuts down, or M1 runs `sudo -n systemctl poweroff`.
  2. The owner holds the power button until the startup options appear, then picks
     **iLinux Boot Lab**. M1 can't do this step.
- After the Recovery visit, the Lab starts Linux from the SSD by itself. Before the visit, or if
  the standalone start fails, M1's `ssd-boot-v9` profile is the fallback.
- M1 waits for SSH in a bounded loop, for example a 5-second connect timeout every 10 seconds for
  5 minutes. After that, it asks the owner what the screen shows.

## The tool: `ilinux-sitting-check`

`tools/usb1-omarchy/ssd/sitting-check/ilinux-sitting-check` runs on the M5, with Python's standard
library only. It is read-only:
- it never writes under `/sys` or `/proc`;
- it loads nothing, starts no sleep and changes no setting.

Its reports go to `~/ilinux-logs-<UTC>-sitting-<name>/` and to
`/boot/efi/ilinux-logs/<UTC>-sitting-<name>/`.

**Fetch it once.** Paste the line in `fetch-command.txt` (same folder) over SSH. It downloads the
tool from its pinned commit (`15a750c`), checks the SHA-256 and puts it at `~/ilinux-sitting-check`,
where it stays across restarts. Fetch again only if the pinned line changes. Then run:

```bash
sudo -n python3 -I -B ~/ilinux-sitting-check <subcommand>
```

| Subcommand | What it does | Exit status |
| --- | --- | --- |
| `baseline` | One screen: tree, root, display driver and connectors, backlights, USB and Type-C ports, Ethernet, Wi-Fi, Bluetooth, sound and default output, camera, keyboard, trackpad, lid switch and state, battery and chargers, SD reader and HDMI (for v9.2 trees), failed units, waiting drivers, kernel warnings | 0 all pass, 2 a row failed |
| `watch --minutes N --label L` | Polls every 2 s and prints each change with its time. It sees: DRM connectors, Hyprland monitors (mode against the preferred mode), Type-C partners and alternate modes, USB devices, network links, disks, power supplies, the lid, both backlights, audio ports, volume and mute, Bluetooth connections (by kind, never by name), SD cards and Thunderbolt devices | 0 |
| `v92 sd\|hdmi\|all` | After a v9.2 restart: the tree, the display driver, brightness, USB, Type-C, Wi-Fi, the HDMI PHY and connector, the SD reader, waiting drivers, and the kernel lines that matter | 0 keep, 2 check, **3 revert now** |
| `mic --seconds N` | Records the default source with `pw-record` into `~/ilinux-mic-<UTC>.wav` (kept on the M5 for the owner to play back) and reports peak, RMS and clipping per channel | 0, or 2 for silence or clipping |
| `camera --seconds N` | Streams the first video device through `ffmpeg` at 160 × 90 and reports frames, frame rate, brightness, colour spread and frame-to-frame change. No picture is kept | 0, or 2 for no frames or under 20 fps |

**Run the watcher detached,** so a dropped SSH session doesn't stop it:

```bash
sudo -n systemd-run --unit=ilinux-watch --collect python3 -I -B /home/omarchy/ilinux-sitting-check watch --minutes 120 --label ports
```

- Follow it with `sudo -n journalctl -u ilinux-watch -f -o cat`, or read the `timeline.jsonl` it
  names.
- `sudo -n systemctl stop ilinux-watch` ends it cleanly: on TERM it writes its summary. It ignores
  HUP.
- Stop it before the idle power test, because polling costs power.

Event lines look like this:

```
14:02:11 +  85.0s  usb-c port1: modes None -> DisplayPort active; partner False -> True
14:02:12 +  86.1s  display card1-DP-1: status disconnected -> connected (mode 3840x2160, modes 24)
14:02:13 +  87.2s  monitor DP-1: added (mode 3840x2160@60.00Hz, maker ..., preferred 3840x2160@60.00Hz, scale 1.5)
```

Checked offline:
- 21 fixture tests (`test_sitting_check.py`), with plug-in events, the v9 failure leading to
  `REVERT`, and private data kept out;
- VM job 107: every subcommand in the kit v9 root against a real kernel's `/sys`.

## The sitting, step by step

### 0. Before Linux, on macOS (owner; M1 for C3; about 15 minutes)

These are only needed if Touch ID is planned for this sitting.

- **C1, last step:** connect the backup disk, restore one small file from the December 6 backup to the
  Desktop, then unplug the disk.
- **C2:** `sudo fdesetup haspersonalrecoverykey`, then `sudo fdesetup validaterecovery`. The owner
  types the key, and both should print `true`.
- **C3:** the DFU rehearsal in section 2 of the
  [Touch ID procedure](26b131-touchid-update.md#2-controls-before-the-sitting-on-macos), with M1 as
  the host. Finder shows "Mac DFU Mode": **click nothing**. Write down which M5 port worked.

### 1. The Recovery visit and the first boot without M1 (owner; about 40 minutes)

- **Steps:** as in steps 6 and 7 of the [SSD install plan](../storage/j716c-ssd-install-plan.md) and
  section 3.3 of the [M1 handoff](26b131-v9-ssd-m1-handoff.md). The line is
  `tools/ssd-stage1/recovery-command.txt`, pasted in the Lab's Recovery Terminal.
- **M1:** keep the cable connected, but don't arm the sender unless the standalone start fails
  twice.
- **Pass:** choosing the Lab reaches the Omarchy login with M1's sender disarmed.
- **On failure:** record what the screen shows, then start with `ssd-boot-v9`.

### 2. Arm SSH (owner pastes M1's setup line; about 2 minutes)

### 3. Baseline (automatic; about 3 minutes)

1. The fetch line.
2. `sudo -n python3 -I -B ~/ilinux-sitting-check baseline`. Expected, as on December 5 plus the
   standalone start:
   - exit 0;
   - Device tree `v9.1`, Root `btrfs` (subvolume `@`);
   - Display `apple…` with eDP-1 connected, both backlights;
   - USB, three Type-C ports, Wi-Fi connected, Bluetooth powered;
   - Sound, Camera, Keyboard, Trackpad;
   - Lid switch open, Battery;
   - no failed units, no waiting drivers.
3. `ilinux-hw-report` as `omarchy`. It should give the December 5 result. Its notch and HDMI rows
   are known to fail on v9.1.
4. The sleep check, from `tools/usb1-omarchy/ssd/sleep-check/command.txt`. It records this
   standalone boot. Compare its loader properties, and baseline's `Loader` row, with December 5's
   M1-sent boot.

### 4. Ports and devices (owner's hands, M1 checks; about an hour)

Start the watcher, then go row by row. For each row:
1. M1 asks for the action.
2. M1 waits up to 30 s for the expected events.
3. M1 asks the owner only what needs judging, and records pass or fail.

The physical port behind each `usb-c portN` is unknown. The first plug in each port shows it, so
record the mapping (left front, left rear, right).

| # | Test | The owner does | Expected events | M1 also runs | Pass |
| --- | --- | --- | --- | --- | --- |
| 4.1 | USB-C display | Plugs a USB-C monitor, or a DisplayPort Alt Mode adapter (not DisplayLink), into one port. Then the other orientation, the other two ports, and two displays at once if available | `usb-c portN: … partner False -> True`, `DisplayPort active`; `display cardX-DP-Y: … -> connected`; `monitor DP-Y: added`, with its mode equal to its preferred mode | `pactl list sinks short`, to record whether a display audio sink appears | Picture at the native mode on every port and orientation; unplugging reverses the events; the internal panel stays |
| 4.2 | Ethernet hotplug | Unplugs and replugs the adapter | `network <if>: removed`, then `added … carrier 1` (or carrier 1 -> 0 -> 1) | `ping -I <if> -c 10 <gateway>` | The link comes back with no loss |
| 4.3 | USB stick | Plugs a stick into each port | `usb …: added`; `disk sda: added`, `disk sda1: added` | Read only: `sudo -n dd if=/dev/sda of=/dev/null bs=4M count=64 iflag=direct status=progress` | It appears on every port and reads. **A write test needs the owner's OK:** `udisksctl mount -b /dev/sda1` as `omarchy`, then a 256 MiB file with `conv=fsync`, read back, compare the SHA-256, delete and unmount. Never a raw write |
| 4.4 | USB-C charging | Plugs a USB-C charger into each port | `power <supply>: online 0 -> 1`; battery `status … -> Charging` | `upower -d` as `omarchy` | Charging follows the cable on every port |
| 4.5 | Thunderbolt (optional) | Plugs in a Thunderbolt dock or drive | `thunderbolt …: added` | `boltctl list` | The device appears; authorization is recorded only |
| 4.6 | Bluetooth | Pairs headphones or a mouse from Omarchy's menu | `bluetooth audio-headphones 1: added (connected True)` (or the mouse's kind) | none | It pairs and plays or moves. Reconnecting by itself is checked after the next restart (step 5) |
| 4.7 | Headphone jack | Plugs in wired headphones and plays music quietly | `audio sink …: active_port … -> Headphones`, or the port's availability changing | none | The jack is detected and playback is clean. If the jack isn't detected, play nothing |
| 4.8 | Microphones | Speaks normally from about 50 cm | none | `mic --seconds 10`, then the owner plays it back with `pw-play ~/ilinux-mic-<UTC>.wav` on headphones | Signal OK, no clipping, and the playback is clear to the owner |
| 4.9 | Camera | Points it at a still scene, then looks at a preview (`mpv av://v4l2:/dev/video0`) | none | `camera --seconds 5` | Frames at 20 fps or more, and a picture. Note colour and noise. Later, the same scene in macOS (Photo Booth) |
| 4.10 | Trackpad | Clicks, force-clicks, scrolls with two fingers, swipes with three fingers, pinches | none | `sudo -n timeout 60 libinput debug-events --device /dev/input/eventN` on the trackpad's node only (from `/proc/bus/input/devices`). The keyboard is never recorded | Button, scroll, three-finger swipe and pinch events. Force click and haptics are the owner's judgment |
| 4.11 | F-row | Brightness down and up, the keyboard light keys, mute and volume, play and pause on a video | `light apple-panel-bl: brightness …`, `light kbd_backlight: brightness …`, `audio sink …: volume …` and `mute …` | none | Each key changes its value. Media keys are the owner's judgment |
| 4.12 | Lid | Closes it halfway, then fully for 5 s, then opens it | `lid lid: closed False -> True`, then back | none | The events appear, nothing sleeps (logind ignores the lid), and SSH stays up |
| 4.13 | Power sources | MagSafe, then a USB-C charger, then battery only | `power …` online and status changes | `upower -d` at each state | Online, status and capacity look right |
| 4.14 | Idle power | Leaves the Mac alone for about 4 minutes | Stop the watcher first | `ilinux-power-check` as `omarchy` (about 3 minutes; it changes the backlight, keyboard light and CPU floor briefly and puts them back); copy `~/ilinux-power-<time>/summary.txt` | Compare with the macOS reference (v8 was about 22 W above macOS) |

**4.15 The suspend self-test (owner approval; about 10 minutes).**
- **What:** step 2 of the [suspend plan](../power/j716c-suspend-plan.md): suspend-to-idle at test
  depths `freezer`, `devices` and `platform`. Each depth resumes by itself after about 5 s.
- **How:** as root, through a transient unit, so a dropped SSH session doesn't matter. Turn on
  `pm_print_times` and `pm_debug_messages` first, and set every knob back at the end.
- **After each depth:** `baseline` and the kernel log.
- **Pass:** each depth returns by itself and no driver names itself in a suspend error.
- **If it hangs:** the owner holds the power button, then boots the usual way.
- The speakers stay locked throughout.

### 5. v9.2 (owner approval; about 30 minutes)

Run `hdmi` first, then `all`, as the [v9.2 update](26b131-v9.2-update.md) says.

**5.1 hdmi**
1. Paste the line in `tools/usb1-omarchy/ssd/update-v9.2/update-hdmi-command.txt` over SSH. It
   saves this boot's logs first. It should end with `v9.2 (hdmi) is installed.`
2. Restart into the Lab and wait for SSH.
3. Run `v92 hdmi`:
   - **exit 0, PASS:** go on.
   - **exit 3, REVERT** (no display driver or no USB, as with v9):
     - the `v92` report is already saved, with the waiting drivers and the kernel lines;
     - paste `revert-command.txt` over SSH at once and tell the owner;
     - restart, check that `baseline` shows v9.1 as in step 3, and stop the HDMI work.
   - **exit 2, CHECK:** report to the owner, who decides whether to keep it or revert.
4. Start the watcher. The owner plugs in an HDMI display. Expected:
   `display cardX-HDMI-A-1: status disconnected -> connected` and `monitor HDMI-A-1: added`, at its
   preferred mode. Unplug and replug once.
5. Re-check:
   - the brightness keys (`light` events);
   - Ethernet;
   - whether the Bluetooth device from 4.6 reconnected by itself after the restart.
- **Pass:** the HDMI picture at the native mode, hotplug both ways, and brightness and USB as before.

**5.2 all** (only if 5.1 passed)
1. Paste the line in `update-all-command.txt`, restart, then `v92 all`. The verdicts are the same
   as in 5.1.
2. Plug the HDMI display in again for a short check.
3. **SD without a card:** `v92` shows the reader bound with no card. That is all a card-less test
   can show.
4. **SD with a card:**
   - the watcher shows `sd mmc0: card False -> True` and `disk mmcblk0: added`;
   - read it as for the USB stick;
   - write only with the owner's OK, on a card the owner offers.
5. Wi-Fi still carries SSH. The sleep check lists the reader among the PCI devices.

**5.3 If Linux doesn't start after a v9.2 restart:** in macOS Terminal, the owner runs the
fallback line in step 6 of the [v9.2 update](26b131-v9.2-update.md). It puts v9.1's tree back.

### 6. Speakers: A/B with macOS (owner listening; 30 to 45 minutes)

- Follow the [voicing test plan](../../research/j716c-speaker-voicing-test-plan.md).
- **Prerequisites:** the excerpt the owner chooses, as a 48 kHz local file, and the offline renders
  through Apple's chain, which the M5 agent makes from it.
- **If they aren't ready:** run only Part 2, which is silent, and leave the listening for later.
- **Part 2, over SSH:**
  - the vendor state, then stage A of `make_voicing_profile.py`, applied boot-local as on
    December 5;
  - the property, volume and ceiling checks;
  - the isolated parity render.
- **Part 3:** on the owner's cue, with M1's independent watcher, as on December 5. The plan's stop
  rules apply.

### 7. Touch ID (last; owner)

- **Only if:**
  - C1 to C3 passed;
  - the standalone start works;
  - there is time to finish checkpoint B in the same sitting.
- Follow section 3 of the [Touch ID procedure](26b131-touchid-update.md#3-the-stages-with-checkpoints-and-stop-rules).
- **M1 automates over SSH:**
  - stage A: the line in `tools/usb1-omarchy/ssd/touchid/install-command.txt`, in a terminal
    (`ssh -t`). At its warning M1 presses only Enter, which leaves Touch ID off;
  - `ilinux-touchid status`;
  - every `sudo ilinux-touchid evidence <name>` snapshot, copying the evidence folders.
- **Never automated:**
  - stage B's confirmation phrase. The owner types it, at the M5 or in M1's terminal; M1 never
    types it;
  - the finger steps (`fprintd-enroll`, `fprintd-verify`);
  - the macOS checkpoints B and D. M1 records the owner's answers.
- The procedure's stop rules apply as written.

### 8. Close (about 10 minutes)

1. Stop the watcher. Copy every report folder, from the home folder and the EFI partition, to M1's
   private folder.
2. Leave Linux on v9.2 `all` if it passed, otherwise on v9.1.
3. Close SSH with the usual cleanup and check that a fresh connection times out.
4. The owner shuts down. macOS stays the default.

## What M1 reports back

- **`native/boot/26b131-next-sitting-m1-<date>-result.md`:** for each step:
  - pass or fail, with the key evidence summarized;
  - the Type-C port mapping;
  - the HDMI and SD results;
  - idle power against macOS;
  - anything that needs a fix on the M5 side.
- **Status notes:** an M1 entry at the top of each status doc, as usual.
- **Private:** the report folders stay in M1's private build folder. The M5 agent will ask for
  particular lines when it needs them.
