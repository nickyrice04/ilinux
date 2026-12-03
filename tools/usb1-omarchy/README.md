# Omarchy boot kit for the J716c USB1 Lab

Offline tools that assemble the desktop image described in the
[plan and handoff](../../native/boot/26b131-usb1-omarchy-desktop.md). Nothing here
touches USB, the Lab or any macOS setting. Outputs are private and stay under `build/`.

A boot is one large fixed file and one small file that changes:

- the **base root**, the 2.8 GB Omarchy file system: from
  [job 098](../../virtualization/jobs/098-j716c-omarchy-root/README.md) for kits v4–v7, from
  [job 103](../../virtualization/jobs/103-j716c-v8-root/README.md) for kit v8, from
  [job 104](../../virtualization/jobs/104-j716c-v9-speaker-root/) for kit v9 (v8's root plus the
  speaker protection engine with every unit masked, Aurora's PipeWire and the audio profiles);
- a **boot kit** of about 50 MB: Aura Stage 2, the device tree, the kernel, an add-on
  archive and the kernel command line.

## Stacks

| | v7 (`--stack v7`, kits v4–v7) | v8 (`--stack v8`) | v9 (`--stack v9`, the default) |
| --- | --- | --- | --- |
| Kernel | `cameroncooper/linux` `a59e709c`, built by job 096 | `aurora-silicon/linux` `9177b2d474f8`, the signed `linux-aurora 7.3.0.aurora1-51` package | as v8 |
| Stage 2 | the exact-board fork `cameroncooper/aura` `9da61857`, quiet build | Aura 1.0.0b19 (`b226aae1`) with this board's 26B131 display image added to its T6050 table (`--graphics framebuffer`: without it), built by [`usb1-v8.sh`](../../kernel/experiments/j716c-inline-candidate/usb1-v8.sh) | as v8 |
| Mesa | `26.3.0_devel.202611101320` | `26.3.0_devel.202612020256` (`d1c183b2`) | as v8 |
| Device tree | `desktop_dt.transform` | `desktop_dt.transform_v8`: the SSD controller and the SMC clock disabled, foreign Thunderbolt DROMs removed, nothing else changed | `desktop_dt.transform_v9`: v8's, plus the 76 other SMC power keys macOS reads, the keyboard light (PWM controller and `pwm-leds` node) and HDMI (the first external display engine takes the HDMI port through ATC3 as a DP PHY, keeping its USB-C routes) |
| Idle | WFI only with `j716c.wfi=probe` | WFI by default | as v8 |
| Wi-Fi module | replaced by job 101's rebuild | the kernel's own (it carries those fixes) | as v8 |
| Firewall | masked (no nftables) | left as the image has it | as v8 |
| Base root | job 098 | job 103 | job 104: job 103's root plus the speaker engine (masked), Aurora's PipeWire 1.6.11 and the audio profiles |
| Add-on extras | | | the camera's IMX958 tuning (firmware folder v2), the staged speaker test and the speaker lock (tmpfiles marker, WirePlumber rules) |

The kernel unpacks the add-on archive after the base root, so firmware and fixes go in
without rebuilding the root. The archive can add files and replace plain files. It
cannot delete anything.

## Build

Run from the repository root on the M5. Each output directory must be new.

```sh
python3 -I -B tools/usb1-omarchy/firmware.py build/<firmware>
python3 -I -B tools/usb1-omarchy/build_kit.py build/<kit> --firmware build/<firmware> \
    --base-listing build/usb1-omarchy-v9-base-listing.txt
# kit v8: add --stack v8 and use build/usb1-omarchy-v8-base-listing.txt
# kits v4-v7: add --stack v7 and use build/usb1-omarchy-base-listing.txt
python3 -I -B tools/usb1-omarchy/vm_check.py build/<kit> --firmware build/<firmware>
python3 -I -B tools/usb1-omarchy/test_usb1_omarchy.py
# the SSD install kit: add --ssd to build_kit.py, then test it on a replica of the SSD
python3 -I -B tools/usb1-omarchy/ssd/vm_install_check.py build/<kit> <new-run-name>
python3 -I -B -m unittest discover -s tools/usb1-omarchy/ssd
```

- `firmware.py` reads this Mac's own 26B131 restore bundle, read-only, and writes the
  Wi-Fi/Bluetooth and trackpad firmware files the kernel drivers ask for. Since schema v2 it
  also copies the camera's IMX958 tuning out of macOS's `/usr/sbin/appleh16camerad`, which
  stack v9 needs.
- `build_kit.py` pins Stage 2, the kernel and the base root by SHA-256, projects the
  device tree with `desktop_dt.py` and checks every add-on entry against a listing of the
  base root (`tar -tvf` of the archive).
- `vm_check.py` boots the exact kernel with the exact initramfs to the image's default
  target in the project VM, with no disk, network or display hardware. It also loads the
  rebuilt Wi-Fi module into the pinned kernel.

The Wi-Fi module comes from [job 101](../../virtualization/jobs/101-centauri-wifi-fix/README.md).
Its size and digest are pinned in `build_kit.py` (`WIFI_MODULE_*`).

After a rebuild, copy the kit's size, digest and `head_bytes` from its `manifest.json`
into the matching profile in
[`usb1_ramroot_supervisor.py`](../m1n1-client/usb1_ramroot_supervisor.py).

## Variants

| Option | Effect |
| --- | --- |
| `--graphics accelerated` (default) | Asks Stage 2 to hand the GPU and the internal panel to Linux. |
| `--graphics framebuffer` | Asks for neither. Stage 2 only validates the display state and records the verdict in `/chosen/j716c,dcp-handoff-status`. Linux draws in software on the firmware's picture. |
| `--extra-bootargs j716c.wfi=probe` | v7 only. The exact-board owner's opt-in for shallow idle: the kernel saves the registers WFI clears on these cores and idles in WFI. Without it idle cores spin. Kit v7 ships one kit with it (`desktop-wfi`). The v8 kernel does this by default and has no such switch. |
| `--extra-bootargs ilinux.cpu=full` | Skip the 2 GHz start-up ceiling. |
| `--extra-bootargs ilinux.battery=off` | Do not load the battery driver. |
| `--extra-bootargs nomodeset` | Keep the kernel's display drivers from binding. |
| `--extra-bootargs loglevel=7` | More kernel messages on the panel. |
| `--ssd` | v9 only. The SSD install kit: the SSD controller on, its driver allowed, macOS's partitions hidden from the desktop, plus `ilinux-ssd-install` with the files it writes to the EFI partition (this kit's Stage 2, kernel and tree) and `ilinux-ssd-bench` (storbench from job 105 and the macOS storage reference). See [the install plan](../../native/storage/j716c-ssd-install-plan.md); the Stage 1 for the Recovery visit is in `tools/ssd-stage1`. |

Only the listed words are accepted. None of them names a storage device.

## What the add-on changes in the base root

| Entry | Reason |
| --- | --- |
| `usr/lib/firmware/apple/…` | Wi-Fi/Bluetooth and trackpad firmware; with v9 also the camera's tuning (`isp_2224_01XX.dat`). |
| `ilinux-speaker-test`, `etc/tmpfiles.d/ilinux-speakers-locked.conf`, `etc/wireplumber/wireplumber.conf.d/59-ilinux-speakers-locked.conf` | v9: the speakers stay locked (the base root masks every engine unit) until the staged test unlocks them stage by stage, watched by its own guard. The marker and the rules keep the raw speaker output and devices out of the desktop meanwhile. |
| `…/centauri/t6050/apple_centauri_t6050.ko` (replaced) | The Wi-Fi driver rebuilt with eight upstream NetworkManager fixes by [job 101](../../virtualization/jobs/101-centauri-wifi-fix/README.md). The kernel and every other module are unchanged. |
| `ilinux-baseline`, `usr/local/lib/ilinux/bench/` | The matched performance baseline: the same CPU, memory, OpenGL and power tests as the macOS run, as booted and at full frequency, compared with the macOS reference on the spot. The two programs come from [job 102](../../virtualization/jobs/102-native-bench-build/run.sh); the other files from `benchmarks/`. |
| `ilinux-wifi-report`, `usr/share/ilinux/wifi-module.sha256` | One-command Wi-Fi diagnosis: driver identity, capabilities, profile security, the saved network's security in the scan cache and the relevant log lines, with network names and addresses replaced. `ilinux-wifi-report retry` retries with debug logging. |
| `etc/environment` (replaced) | Removes the proxy settings of the USB-tethered sessions. |
| `etc/systemd/system/omarchy-provision-hardware.service` (replaced) | The image's first-boot hardware setup would run before the login screen with no time limit. It now needs `ilinux.omarchy_provision=1`. Its queue is untouched. |
| `ilinux-session.service`, `usr/share/ilinux/session-account` | The image's desktop account has a locked password, so the lock screen could never be opened. The session gets the throwaway password in that file. |
| `etc/sudoers.d/90-ilinux-ram-session` | Passwordless sudo for the RAM session. |
| `sleep.conf.d/omarchy-sleep-disabled.conf`, `logind.conf.d/90-ilinux-no-suspend.conf` | Suspend is not qualified on this board. Closing the lid only locks the screen. |
| `ilinux-cpu-ceiling.service`, `ilinux-cpu` | Starts each session capped near 2 GHz. Raising the cap needs a temperature sensor that answers. While the thermal manager runs, `ilinux-cpu` asks it for the new ceiling. |
| `ilinux-thermald.service`, `usr/local/lib/ilinux/thermald`, `etc/ilinux/thermal.json` | CPU thermal manager and fan assist. Nothing else slows the CPU when it is hot: the hotspot zone has no trip points and no power-management-processor driver runs. Once a second it reads the SoC hotspot (`TCMb`): one step down from 106 °C, two from 108 °C, the safe ceiling at 110 °C, back up at or below 102 °C, never above the requested ceiling. From 92 °C it also sets the fans' target, moving it 40 RPM a second per degree from 100 °C (at most +300/−50 RPM a second, full speed at 110 °C), and hands the fans back to the firmware when it is cool again or stops. It restores the safe ceiling when it stops. The limits and the fan behaviour come from the [macOS thermal reference](../../benchmarks/results/macos-2026-12-02-thermal/README.md). |
| `ilinux-thermal-qual` | Full-speed thermal qualification (about 23 minutes): stepped 18-thread loads, then the macOS reference phases with the same binary and labels. Logs hotspot, fans, power, clocks and ceiling, and each load's FMA rate every second (`cpubench -p 1`), so a slowdown shows when it starts. Compares each phase with macOS. Results are written as they arrive and summarised after every phase; a stop signal ends the run in order, restores the safe ceiling and marks the summary "interrupted". |
| `ilinux-gpu-report` | The matched OpenGL tests at the safe and the full CPU ceiling, with the GPU driver's utilisation and performance state sampled during each, to tell CPU-side limits from GPU-side ones. |
| `ilinux-power-check`, `bench/macos-smc-power-reference.json` | Where idle power goes (about three minutes): every SMC power channel against [macOS on this Mac](../../benchmarks/results/macos-2026-12-02-smc-power/README.md), then the backlight, keyboard light and CPU floor one at a time (`--autosuspend`: runtime power management on PCI and USB devices too), with busy processes, interrupts, idle states, power domains and runtime power states. Puts everything back. |
| `ilinux-notch`, `usr/share/omarchy-platform/display-cutouts.json` | The cutout file gives Omarchy's bar the camera housing's height (64 rows, macOS's safe area). `ilinux-notch hidden\|shown` switches the kernel's notch rows; `ilinux-notch follow` hides them while the panel shows a fullscreen window, as macOS does. |
| `modprobe.d/ilinux-j716c.conf`, `ilinux-battery.service`, `ilinux-battery` | The battery driver loads 30 s after start-up instead of during early boot, and reports a stall instead of hanging silently. |
| `etc/systemd/system/ufw.service` → `/dev/null` | The firewall needs nftables, which this kernel lacks. The unit could only fail. |
| `usr/lib/clock-epoch` | The clock chip is off, so systemd starts the clock at the kit's build date until the network time arrives. |
| `bluetooth.target.wants/bluetooth.service` | Starts Bluetooth when the controller appears. |
| `usr/local/lib/ilinux/desktop-defaults` (run by `ilinux-session.service`) | This Mac's desktop defaults, applied only to Omarchy's untouched files: the bar stays at the top with its middle empty, clear of the camera housing, and the pointer runs slightly slower (sensitivity −0.15). |
| `ilinux-pacman-keyring.service` | Initializes pacman's keyring in the background at boot, so signed packages can be installed in the session. Signature checks stay on. |
| `install nvme_apple /bin/false` in `modprobe.d/ilinux-j716c.conf` | The internal SSD's driver is refused outright, on top of the device tree's disabled controller. |
| `ilinux-hw-report` | One screen of what works, including how idle cores wait (WFI or spinning), the thermal manager's state and fan assist, the panel backlight the brightness keys need, the notch switch, the keyboard light, the SMC power channels, the sound cards, the camera and its tuning. Prints no serial numbers or addresses. |

The session lives in RAM. Everything written in it is gone at power-off.
