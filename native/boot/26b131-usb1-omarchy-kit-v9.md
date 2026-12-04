# USB1 Omarchy kit v9: power, fans, notch, audio, speakers, camera, keyboard light and HDMI, December 2–3, 2026

Offline work only. Kit v9 keeps v8's kernel and Stage 2. It has its own base root (job 104),
which is v8's root plus:
- the speaker protection engine, with every one of its units masked;
- Aurora's PipeWire 1.6.11;
- the audio profiles.

It also changes the device tree and the add-on archive. The M1 needs the new base root and the
two new kits. The Lab's Stage 1, its boot policy and the firmware are unchanged.

**Status, December 3:** this is the final v9 build, with HDMI and, by the owner's decision, the
speaker kit. The first v9 kits (without either) were set aside as `*-superseded` and must not be
used.

## Why

The [v8 session](26b131-usb1-omarchy-v8-m1-2026-12-02-result.md) put the GPU at full clock:
ALU 118% of macOS, fill 104%, readback 158%. Draw calls (41%) and uploads (46%) stay behind.
One-thread FMA reached 100.3% of macOS. These gaps remained:

- **Power.** Total system power at idle was about 30 W, against 6.8 W in kit v7 and 8.7 W on
  macOS. It was about 22 W above macOS in every phase of the thermal qualification.
- **Fans.** Under 18 threads the fans reached 3,454 RPM, against 5,657 on macOS. The hotspot
  hit the thermal manager's 110 °C limit four times (peak 111.2 °C), the manager lowered the
  clocks, and 18-thread FMA held 88.6% of macOS.
- **Desktop.** Wired headphones stayed silent. There was no keyboard-light device. Fullscreen
  video ran under the camera housing, and the bar ended a few pixels short of it. The camera
  picture showed heavy speckle and a warm cast. HDMI stayed blank.

## What v9 changes

### SMC power readings and `ilinux-power-check`

**Measured on macOS:** this Mac's SMC lists 81 power keys of type `flt` (read with
`smcread -L P`, a new read-only listing mode). The community tree reads three of them. v9's
device tree adds the other 76 as hwmon power channels, so Linux reads all 79 keys that are
readings. `PHPB` and `PZT0` are left out: at rest they read 200 and 343, so they are limits.
**Confirmed in source:** the kernel's SMC hwmon driver takes any `power-<key>` child of its
node and skips keys it cannot read.

A 30-second macOS reference of all 79 keys is in
[`benchmarks/results/macos-2026-12-02-smc-power`](../../benchmarks/results/macos-2026-12-02-smc-power/README.md)
(9.6 W total, desktop in use, 50% brightness). `ilinux-power-check` (about three minutes) reads
every channel once a second. It compares a 45-second baseline with that reference, then measures
what changes when one thing is changed:

- panel backlight at 100%, 50% and 10%;
- keyboard light off, then full;
- CPU clusters at their lowest step;
- with `--autosuspend` only, runtime power management allowed on PCI and USB devices for
  15 s. Network and wireless devices (Ethernet, Wi-Fi, Bluetooth) are skipped, so an SSH
  session over Ethernet and Bluetooth headphones stay connected.

It also records the busiest processes, interrupt rates, CPU idle-state use, the GPU driver's
statistics, the power domains that are on (`pm_genpd`) and each device's runtime power state.
Everything it changes is put back, also after a stop signal.

### Fan assist

**Measured on macOS** (the [thermal reference](../../benchmarks/results/macos-2026-12-02-thermal/README.md)),
under sustained 18-thread load:

- the first fan target, each fan's minimum, came at about 92 °C;
- the target then climbed about 47 RPM a second while the hotspot was above 102 °C;
- it settled near 4,000 RPM at 102 °C;
- the second fan always ran at the same share of its maximum (5,777 against 5,349 RPM).

`ilinux-thermald` now sets the fans' target itself from 92 °C. Each second the target moves
40 RPM per degree above or below 100 °C. It rises at most 300 RPM a second and falls at most 50.
It never goes below each fan's minimum, or below the speed the firmware had when the assist took
over. At 110 °C it goes straight to maximum. The fans go back to the firmware after 30 s below
85 °C, when the sensor stops answering, and whenever the daemon stops. The thermal manager now
raises the clock ceiling again at 102 °C (was 100 °C), so the ceiling can recover while the fans
hold 100 °C.

- **Model, not a measurement:** in a two-node thermal model fitted to the macOS run, macOS's
  pace reproduces its peak (about 110 °C) and keeps the hotspot above 106 °C for about 28 s.
  v9's settings keep it at or below 105.8 °C, settling at 100 °C with the fans about 9% faster
  than macOS's at 102 °C.
- **Confirmed in source:** the kernel accepts a fan target from root only when the device tree
  allows it (`apple,fan-manual-control`; the J716c tree has it), and writing 0 returns the fan to
  automatic. It hands every fan back at shutdown, suspend and unbind.
- **Not verified on this Mac:** whether this SMC accepts manual mode. The driver needs the
  `Ftst` unlock key only when a fan reports the firmware's system mode. macOS lists no `Ftst`
  on this Mac, and its fan-mode keys read 0 (automatic) at rest. If the SMC refuses, the
  assist turns itself off for the session and the hardware report says so.

All fan settings are in `/etc/ilinux/thermal.json`, which the daemon reads again every second.
`"fan_assist": false` returns to the firmware's own curve.

### Notch

**Measured on macOS:** the safe area's top inset is 32 points (64 pixels at 2×). The areas
beside the housing are 32 points tall, and the menu bar is 33 points, including its edge.

- **The bar.** Omarchy's bar takes its notch height from
  `/usr/share/omarchy-platform/display-cutouts.json`, which the image did not have. v9 adds it
  with a 64-row cutout for this panel. At scale 2 the bar's height becomes 32 pixels, level with
  the housing.
- **Fullscreen.** **Confirmed in source:** Aura passes the panel's notch rows to the kernel (74
  on this panel, leaving a 16:10 area) and keeps them on by default. The kernel offers both
  geometries and switches between them without a panel mode set, through
  `/sys/class/drm/card*-eDP-1/notch`. `ilinux-notch hidden|shown` switches it. `ilinux-notch
  follow` hides the rows while the built-in panel shows a fullscreen window, as macOS does, and
  shows them again otherwise. Maximised windows keep the bar. **Not verified:** that Hyprland
  takes the new mode by itself. If it has not within two seconds, the tool reloads Hyprland's
  configuration.

`follow` is opt-in in v9. If it works in the session, a later kit can start it with the desktop.

### Keyboard light

**Confirmed on macOS:** this Mac's I/O registry has `kbd-backlight@0` under `pwm0@5040000`, the
PWM controller at 0x505040000, at 25 kHz. **Confirmed in the package:** every other MacBook tree
in the same kernel package drives its keyboard light from channel 0 of that controller at a
40,000 ns period, the 14-inch M5 Max (J714c) included. The J716c tree leaves the controller off
and has no LED node. v9 turns it on and adds the same `pwm-leds` node as J714c and J716s. Its
power domain is already on in the J716c tree. Omarchy's own `omarchy-brightness-keyboard` finds
any `kbd_backlight` light, so it should work unchanged. This keyboard has no
keyboard-brightness keys.

### Audio profiles

v8's kernel created both sound cards, but the image had no audio profiles (ALSA UCM) for them.
**Likely:** without them PipeWire falls back to generic routing, which would explain the silent
jack. v8 did not confirm the cause. v9's base root installs Aurora's signed
`alsa-ucm-conf-aurora` package (74 profiles, pinned by SHA-256), which the speaker engine's
packages depend on. It includes profiles for
"MacBook Pro J716" (headphone codec `cs42l84`) and for its High-Power Audio Interface (the
three-microphone array).

The speakers have a section of their own, next.

### Speakers

v9 carries a speaker protection engine, locked. A boot never plays through the speakers. Only
`ilinux-speaker-test` unlocks them, one stage at a time.

**Confirmed in source** (the pinned kernel's `macaudio` and `tas2764` drivers):

- The six amplifiers stay muted, and the kernel refuses to start speaker playback, until a
  protection engine owns the sound card's "Speaker Protection" control and renews a lease of 10
  to 100 ms on it. This model has no other speaker interface.
- While the lease holds, the amplifiers run at a fixed gain and all limiting is the engine's.
  When the lease lapses or its owner dies, a kernel timer mutes the amplifiers again.
- Each amplifier reports faults ("Amp Fault Status") and its own temperature. Over-temperature
  or over-current switches its group off.

**The engine** is the community's
[speakerguardd 2](https://github.com/aurora-silicon/speakerguardd) (MIT), packaged as
`speakerguardd-v2` 1.0.0alpha.2-20. Its own status line reads "1.0.0-alpha. Not for use yet".
It reimplements the protection unit macOS runs on this model and takes its parameters from
Apple's tuning for the model and from this Mac's factory calibration. A second package,
`aurora-speaker-upgrade`, fetches that tuning from Apple's restore image (about 26 MB of it,
by HTTPS ranges) and reads the calibration from the Mac's own device tree. Nothing of Apple's is
in the kit or in this repository: the fetch happens in the session, on the Mac.

**Measured on macOS:** this Mac has acoustic ID 41, speaker ID 0 and a 138-byte calibration
record. Its installed speaker tuning hashes to the digest the engine records as its reference
for this speaker, so the engine's comparison with macOS was made on these exact files. Apple's
limits in that tuning: voice-coil limit 140 °C, long-term limit 100 °C, accepted coil
resistance 3.1 to 5.5 Ω, 11.89 V peak at digital full scale.

**Reported by the community, not verified here:** rendered on that tuning, the engine's sound
shaping stayed within 0.14 dB of macOS's own audio units (0.05 dB at full volume).

**Reported by the community, not verified here:** on a J716c the engine played pink noise at
−6 dB below full scale for 60 s at 30% volume, 60 s at 60% and 300 s at 100%. Its coil model
peaked near 104 °C on the woofers, the measured coil temperature near 88 °C, no amplifier
reported a fault, and killing the engine muted the speakers at once.

**What v9 installs.** The engine needs packages, so v9 has a new base root
([job 104](../../virtualization/jobs/104-j716c-v9-speaker-root/README.md)): v8's root with
Aurora's PipeWire 1.6.11 in place of the stock 1.6.9, the audio profiles as a package, and the
engine with its plugins and collector. 21 signed packages go in by one package transaction;
`alsa-utils` is replaced by Aurora's build and nothing else is removed.

**Locked by default.** The engine's packages enable themselves, and this image applies presets
at every boot. So the root masks all ten of the engine's units, and the build checks that a
preset leaves them masked. The kit adds two small files that keep the desktop's sound service
off the amplifiers' raw device. Without them it would offer a "Speakers" output that the kernel
never starts and, by the engine's own notes, open that device at every login.

**The staged test.** Each stage checks the one before it and stops at the first thing that is
not as expected. A stage that stops masks every unit again.

| Stage | Sound | What it does |
| --- | --- | --- |
| `prepare` | none | Fetches the tuning from Apple (about 26 MB), reads this Mac's calibration, compiles both, and runs the engine's quick checks. |
| `switchtest` | none | The engine's wiring test: zero samples play for a few seconds while it checks that each amplifier's sense lines are where the tuning expects them. Audio restarts once. |
| `arm` | none | Starts the engine's supervisor with the speakers muted. The lease must stay ungranted. |
| `quiet` | barely audible | 20 s of pink noise at −40 dB with the volume at 30%. The lease must come with the sound and go after it. At this level a speaker gets about 5 mW, harmless even with no protection at all. |
| `kill` | barely audible | The same signal; the supervisor is killed half way. The kernel must withdraw the lease within 2 s. |
| `ladder` | audible | Volume at 100%: 20 s at −40 dB, 20 s at −30 dB, 30 s at −20 dB, 30 s at −12 dB. `ladder --full` adds 60 s at −6 dB, the community run's level. |
| `on` | as you play | Speakers on at 30% for normal use while the command stays open and watches. Ctrl-C locks them. |
| `off` | none | Stops the engine, removes its audio graph, masks every unit and checks that the kernel refuses playback. |

**The guard.** While a stage plays, the tool watches on its own and does not rely on the
engine's judgement. It stops the engine, which makes the kernel mute, on any of these:

- the engine's coil model above the stage's limit, or risen too far since the stage began;
- an amplifier's own temperature above the stage's limit;
- a measured coil resistance outside Apple's 3.1 to 5.5 Ω;
- any engine health flag (in the quietest stages, running without a usable measurement is
  allowed);
- engine telemetry older than half a second;
- an over-temperature or over-current report, an amplifier group switched off, or any new
  amplifier report since the stage began.

| Stages | Coil model limit | Rise limit | Amplifier limit |
| --- | --- | --- | --- |
| `quiet`, `kill`, ladder at −40 and −30 dB | 75 °C | 5 °C | 70 °C |
| ladder at −20 dB | 90 °C | 25 °C | 80 °C |
| ladder at −12 and −6 dB, `on` | 115 °C | 70 °C | 90 °C |

The coil model starts at Apple's assumed 50 °C, not at room temperature. Every limit sits
inside Apple's own.

**Confirmed in the VM** (the job's preflight, on the root and the kit's device tree, with a
made-up serial number):

- the collector fetched 26 MB from Apple's restore image for build 26B131 and wrote a verified
  bundle for this board and speaker;
- the tuning compiles to a 130,448-byte parameter set (six channels, twelve sense channels,
  48 kHz) with this Mac's calibration in use;
- the engine's render checks pass on it (finite output, silence when idle, the limiter's
  ceiling, the same result on every run), and its comparison record with macOS applies to this
  bundle: the restore image's speaker files are byte-identical to the ones installed here;
- the engine's gate admits the board, its wiring derivation gives six amplifiers in the order
  the kernel names them, and its provisioning stops only where a VM must: no sound card;
- the kit's two files match what the engine writes for this card, and the staged test sees ten
  masked units.

**Not verified:** everything that needs the sound card. That is the engine's wiring test, the
lease, and any sound. Also open: whether this boot chain hands Linux the speaker ID and the
Mac's own device tree (`prepare` says so if not), and how the desktop's audio takes its restart.

**Risk.** The engine is alpha, and a voice coil that overheats is damaged for good. The stages
bound that risk: the first sound cannot harm a speaker, each louder step runs only after the
one before it passed, and the guard stops well short of Apple's limits. The −6 dB minute is
optional.

### Camera tuning

**Confirmed in source:** the kernel's camera driver loads a per-sensor tuning file ("setfile")
when a stream starts. For the IMX958 it loads `apple/isp_2224_01XX.dat`, after checking its
first word (0x22240106) and its length (0x6ff4). Without the file it streams untuned. The
community takes these files from macOS. `firmware.py` (schema v2) copies this one out of
`/usr/sbin/appleh16camerad`. That binary holds one copy per architecture. The two copies match,
each starts on a 4 KiB boundary, and each is followed only by padding up to the next sensor's
block. The file is Apple data: it stays in the private firmware folder and goes only into the
kit. **Not verified:** that this Mac's sensor is the IMX958. The driver accepts only five
sensors and v8's camera streamed. The 16-inch M4 Pro (J616s) uses the IMX958. The hardware
report's new *Camera tuning* row shows the kernel's own line naming the sensor and its file.

### Hardware report

New rows: *Notch*, *HDMI*, *Power readings* and *Camera tuning*. *Thermal manager* now also
shows the fan assist's state.

### HDMI

**Confirmed on macOS:** this Mac drives its HDMI port from the fourth Type-C PHY block (ATC3, at
0x38b000000), which the 16-inch's three USB-C ports leave free. It runs as a DisplayPort
transmitter into an on-board DP-to-HDMI converter. Its `atc3-dpphy` node names the converter's
GPIO node (`dp2hdmi-gpio0`) and sits at output 3 of the display crossbar. That GPIO node takes the
converter's hotplug from the AOP GPIO controller, pin 14, and its two power enables
(`hdmi_pwr_en`, `dp2hdmi_pwr_en`) from SMC output commands.

**Confirmed in the trees and source:** the pinned kernel drives exactly this design
(`dcp-hdmi.c`). Every M1–M4 MacBook Pro tree in the same package wires it the same way. The
external display engine that carries the USB-C routes also takes:
- the HDMI port's DP PHY (`dp-phy`) and its crossbar (`dp-xbar`);
- connector type `HDMI-A`;
- `apple,dptx-phy` 3.

That engine lends its pipeline to a USB-C display while HDMI is idle. The T6050 K-series trees
describe that DP PHY for this SoC. The J716c tree already carries the two SMC commands macOS
writes, as entries 1 and 0 of its SMC GPIO table, but connects nothing to them. v8's DRM listed no
HDMI connector.

v9 wires it the way those trees do, with this Mac's values:
- the first external display engine (dcpext0) takes the HDMI port first and keeps its three USB-C
  routes;
- ATC3 becomes a DisplayPort-only PHY, with its six DP register banks and three power domains;
- ATC3's crossbar is turned on;
- the other engine with USB-C routes is unchanged.

**Confirmed in source:** Aura b19 copies ATC3's DisplayPort tunables from the ADT at boot for such
a PHY. Its route code keeps a fixed HDMI output first and a tree's own USB-C routes after it.

- **Risk:** low for the hardware. The power commands are the ones macOS writes, to the converter
  macOS powers, and hotplug is an input. The kernel powers the converter when the engine starts,
  so idle power may rise slightly; `ilinux-power-check` shows it. If that engine fails to start,
  its USB-C display path fails with it, and the other engine still serves USB-C displays.
- **Not verified:** a picture. The VM has no display hardware. The hardware report's *HDMI* row
  shows whether the connector came up.

## Offline results

- **Firmware folder v2:** the Wi-Fi/Bluetooth and trackpad files are byte-identical to v1. The
  camera tuning is 28,660 bytes, from macOS 26.6.2 (25G83).
- **Device tree:** v8's tree plus 78 nodes (76 power channels, the LED controller and its LED).
  Four nodes changed: the PWM controller, ATC3's PHY and crossbar, and the first external
  display engine. 218,239 bytes. The speaker preflight ran its wiring check against this exact
  tree.
- **Base root (job 104, run 4):** 2,870,527,497 bytes, `a4aeeb4c…2a1f`, built from v8's root.
  - One signed transaction installed 21 packages and removed one: `alsa-utils`, which
    `alsa-utils-aurora` replaces.
  - The cryptography wheel, pinned to PyPI's digest, replaced the files of `python-cryptography`.
  - Every speaker unit is masked: 8 system units and 2 user units.
  - The job's 16-check VM preflight passed. It covered the tuning collector, the engine's gate
    and wiring, and PipeWire with the kit's rules.
- **Kits:** both are 50,993,389 bytes with the same 17,734,532-byte head. They differ only in
  Stage 2, which is v8's (accelerated: with this board's display row; framebuffer: without).
  Both add-ons were checked against the v9 base root's listing.
- **VM:** both final kits passed on the v9 base. Each booted the kernel to Omarchy's default target
  with no failed unit, and every earlier check still passed. Speaker checks:
  - all ten engine units are masked (`systemctl is-enabled` and the `/dev/null` links), with no
    engine process and no engine state;
  - the tmpfiles marker and the WirePlumber rules are in place;
  - `ilinux-speaker-test status` reports 10 of 10 masked, and `prepare` refuses without the sound
    card and writes nothing;
  - PipeWire is 1.6.11, the engine, collector and spandsp have the pinned versions, the collector's
    crypto and lzfse load, and the engine's LV2 plugin loads.
- **Tests:**
  - 89 image-tool tests and 22 sender tests pass, and the staged speaker test's own 37.
  - New since the first v9 build: HDMI's wiring and its refusals, the speaker lock (the add-on
    starts nothing), and the add-on against the v9 base listing.

## M1 handoff

**Update, December 4:** v9's HDMI wiring kept the display driver from starting, and likely USB.
The installed system gets [v9.1](26b131-v9.1-update.md): the tree without that wiring, the speaker
guard fix and keyboard-light keys, by one pasted line. The kits below stay v9.

**Update, December 3:** the next sitting boots the SSD install kit, which carries every v9
test below plus the SSD install. Its handoff is [26b131-v9-ssd-m1-handoff.md](26b131-v9-ssd-m1-handoff.md).

v9 runs on its own base root. Add the three files to `build/usb1-omarchy-m1/`, delivered as
the folder `usb1-omarchy-m1-v9` with a `SHA256SUMS`:

| Profile | File | Bytes | SHA-256 |
| --- | --- | --- | --- |
| (base) | `omarchy-base-v9.cpio.zst` | 2,870,527,497 | `a4aeeb4c7a732c1c5b1d36d2d867e7f4558fc01ef8619886aa03d4f90b952a1f` |
| `desktop-v9` | `omarchy-kit-v9.bin` | 50,993,389 | `d5f570973de1edc344d244e65c46883817d7556eeb6894b5f40e4ca85dc9c599` |
| `framebuffer-v9` | `omarchy-kit-v9-framebuffer.bin` | 50,993,389 | `45fdf0b0709fae8ed17355cade7b496b81e0001098bff51edbfa5c991d1b04b3` |

Keep the v8 files: `desktop-v8` is the fallback. The sender's code is unchanged and its rendered
digest stays `852f08bc…37aa`. Its profile table gains a v9 base entry. **New for review:**

- the two v9 profiles and the v9 base entry;
- job 104 (the v9 base root) and its masks;
- the v9 device tree (`transform_v9`), HDMI included;
- the fan assist, which writes SMC fan targets;
- the notch tool, which writes the kernel's notch attribute;
- the power check, which briefly changes the backlight, keyboard light, CPU ceiling and, with
  `--autosuspend`, runtime power management;
- the camera tuning and the speaker lock in the add-on (`ilinux-speaker-test`, the tmpfiles
  marker and the WirePlumber rules).

**Order proposed for review:**

1. Boot `desktop-v9`.
2. If neither a desktop nor useful text appears within two minutes after vector
   acknowledgement, power off and boot `framebuffer-v9`.
3. If that also fails, boot `desktop-v8`.

## What to do in the session

About an hour and a quarter in all. On AC, lid open; join Wi-Fi.

1. Run `ilinux-hw-report`. Note *Notch*, *Power readings*, *Keyboard light*, *Sound*,
   *Camera* and *Thermal manager* (fan assist).
2. Leave the Mac alone and run `ilinux-power-check` (about three minutes). The panel dims and
   brightens and the keyboard light turns off and on for about half a minute; both are put back.
   If its summary points at devices rather than the CPU or the display, run
   `ilinux-power-check --autosuspend`.
3. Headphones in the jack: play audio, check `wpctl status`, and try the volume keys. With
   nothing plugged in, the output list should show no "Speakers".
4. Open the camera app for a minute. For the comparison the owner offered, take the same shot
   on macOS in the same room and light. Then run `ilinux-hw-report` again for *Camera tuning*.
5. Keyboard light: `omarchy-brightness-keyboard up` a few times, then `down`.
6. Notch: `ilinux-notch hidden`, then `ilinux-notch shown`. Then run `ilinux-notch follow`,
   make a browser video fullscreen, leave fullscreen, and stop it with Ctrl-C.
7. HDMI: plug a display into the HDMI port and run `ilinux-hw-report`. The *HDMI* row should
   say connected. Check the picture, then unplug it.
8. Run `ilinux-gpu-report`. It measures at both the safe and the full CPU ceiling.
9. With Ethernet unplugged, M1 repeats its bounded Wi-Fi throughput test from the v6 network
   run.
10. Speakers, about ten minutes, while the Mac is still cool. Close anything that plays sound.
    Any stage that stops says why and locks the speakers again; `ilinux-speaker-test status`
    shows the state at any time.

    The silent stages. `prepare` downloads about 26 MB from Apple over the session's Wi-Fi:

    ```sh
    ilinux-speaker-test prepare && ilinux-speaker-test switchtest && ilinux-speaker-test arm
    ```

    The first sound, which you will hardly hear, and the kill test:

    ```sh
    ilinux-speaker-test quiet && ilinux-speaker-test kill
    ```

    The audible steps. Each should be a clean hiss from both sides, louder than the one before.
    Press Ctrl-C at any rattle, buzz, pop or smell, or if one side stays silent:

    ```sh
    ilinux-speaker-test ladder
    ```

    If all of that passed, try normal use with `ilinux-speaker-test on` (Ctrl-C ends it), then
    lock up:

    ```sh
    ilinux-speaker-test off
    ```

    The results are in `~/ilinux-speaker-<date>/`. They carry no serial number and no hash of
    one.
11. Run `ilinux-thermal-qual` (about 25 minutes), now with the fan assist, and compare it with
    v8. If the fans ever behave badly, `sudo systemctl stop ilinux-thermald` hands them back to
    the firmware at once (and puts the CPU at the safe ceiling).
12. Copy the result folders off, then shut down normally.
