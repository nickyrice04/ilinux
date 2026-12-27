# Automatic CPU scaling on the 16-inch M5 Max

**Use the Mac normally.** The system service is enabled at boot. It raises the CPU ceiling in response to load on AC and gives it back automatically. No Terminal session or ten-minute timer is needed. The measured profile is `adaptive` with `short` timing, cool wakeups on and the 3,696 MHz single-thread option. [Performance and energy](RESULTS.md) covers the limits of the comparison.

```sh
eyelinux-cpu
eyelinux-cpu stock
eyelinux-cpu adaptive
```

The first command only reads status. The other two are alternative persistent choices, usable without sudo. The lower sustained setting is `eyelinux-cpu efficient`. Both automatic profiles support a 2,964 MHz request for brief or lightly threaded work. For sustained parallel load the requests are 2,652 MHz on adaptive and 2,304 MHz on efficient. Adaptive also supports an extra allowance for one busy core. The other profiles are for experiments.

The three displayed frequency groups begin at CPU 0, 6 and 12. Each contains six cores. The 2,100 MHz stock request permits maxima of 1,992 / 1,992 / 1,980 MHz. A limit is a ceiling. The kernel's schedutil governor can select lower frequencies. During some continuous GPU activity the minimum can rise to the ceiling. Check the minimums and actual frequencies separately. A single snapshot also includes the effects of the foreground app.

A [31-minute unattended test](RESULTS.md#idle-power-and-automatic-scaling-over-half-an-hour) covered 34 jobs, including repeats more than 30 minutes apart. All raised their limits and returned to stock. The median return took 0.287 seconds and neither service restarted. In a separate quiet desktop check, power stayed within 0.03 W of stock. The [heavier parallel jobs](RESULTS.md#time-and-whole-system-energy) used more energy over equal time even though they finished sooner.

## Conditions

- The service only raises a ceiling with external power, a lit internal panel, the Balanced power profile, and healthy temperature and fan data. The battery and blank-display paths retain the stock limits. No settings for sleep, lid, locking, Stay Awake or screen brightness were changed.
- It checks system CPU activity and the busiest core. It reads neither process arguments nor input events. In adaptive mode it samples about ten times a second. A large parallel burst takes one busy sample to qualify. A busy thread normally needs two. The [timing option](cadence/README.md) allows one smaller step after the first sample when the CPU is cool. After three samples at four or more busy cores the sustained tier applies. A lighter interval of about a second clears that tier. Two light samples end the request.
- The controller checks the direct and reported temperature. A new increase requires less than 66 °C. At 67 °C the normal maximum request falls to 2,652 MHz and at 72 °C to 2,304 MHz. At 76 °C it drops back to stock and waits for recovery. The iLinux thermal manager retains its own temperature, fan and recovery checks and is the only service that applies these requests to hardware.
- The response option shortens the normal wait for an owned request on a cool machine. Existing fan decisions and thermal step sizes are preserved. The original service files and programs are untouched. See the [thermal diff](response/response.diff) and [controller diff](response/cpu.diff). To turn early checks off or back on, use `eyelinux-cpu --wake off` or `eyelinux-cpu --wake on`.
- The manager recognizes direct administrator requests and yields. Stock-only clients take an inhibitor while they work. A short hold after an inhibitor or scheduling gap is normal. A controller failure triggers an independent cleanup of its own request. A four-second systemd watchdog backs that up. The service runs with no Linux capabilities. User controls accept a fixed set of single-byte choices.
- The scripts are scoped to the installed J716c board, kernel 7.3.0-1-58-ARCH and verified vendor files. After a kernel, manager or firmware change, check the service before relying on these results. Unrecognized builds can leave the system at stock. Review changes from the vendor before considering an update to the recorded file hashes.

The controller can pause at stock for about five seconds after the thermal manager withdraws permission for an extra burst. In the [mixed trials](RESULTS.md#why-the-extra-allowance-sometimes-pauses) this happened with elevated frequency minimums and also at the temperature cutoff. `telemetry unavailable` can also mean a real problem. If status stays there, leave it at stock and check the service logs and both temperature readings.

### Brief single-thread work

The [single-thread option](light/demand.py) is installed above the response option. It can raise all three cluster ceilings while a single thread is busy. The kernel still selects clocks independently. No program or thread is pinned to a specific core. On the current machine, the selected 3,696 MHz request permits 3,696 / 3,696 / 3,648 MHz. The check uses overall activity and the busiest core. Another active app, migration, video playback or a high CPU minimum can prevent that increase.

The extra allowance requires two busy samples, all three minima at 300 MHz, a temperature below 60 °C and reported system power below 24 W. The controller rechecks these conditions during the burst with limits of 66 °C and 31 W. The thermal manager checks for a fresh authorization less than 350 ms old. On the selected `short` timing a full extra burst lasts up to 2.1 seconds. The other timings permit up to seven seconds. Once the full burst expires there is a four-second rest from the extra tier. Readings can lag a burst. These thresholds govern requests and are not promises about peak temperature or power.

Use `eyelinux-cpu --single off` to disable only the extra allowance, or `eyelinux-cpu --single 3696` to restore the [selected setting](RESULTS.md#selecting-the-daily-single-thread-ceiling). Turning off early checks also disables the extra allowance. With `eyelinux-cpu stock`, neither boost applies, even if the selected allowance still appears in status. Scripts in [light](light) use an expiring test selection and check that the prior choice was restored.

The [interactive Qwen client](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/README.md) yields control of the CPU while waiting for typed input. It retakes the inhibitor and verifies the original limits before each answer. Piped documents, other stock-only clients and manual CPU trials retain their own guards. An open idle prompt still holds model memory.

### Response timing

The [timing option](cadence/README.md) is installed and set to `short`. It has a separate persistent selector for the adaptive profile. You can check the current timing with `eyelinux-cpu`. Use `eyelinux-cpu --timing standard` to return to the original timing while keeping automatic scaling enabled. The `early` and `short` choices let a qualifying thread request a first step of 2,304 MHz. A higher request still needs more evidence of work. Use `eyelinux-cpu --timing short` to restore the measured choice. The iLinux thermal service can decline or end a burst in any of these modes.

Changing the CPU profile or timing requires no sudo. The thermal service applies frequency limits in stages. Use the status command after a quiet second to see the returned limits. A running foreground job can make them rise again.

## Desktop power

The native reduced-motion preference is on for apps and websites that honor it. It can suppress decorative animation and smooth transitions. It does not change the 120 Hz panel mode, Hyprland animation setting, trackpad sensitivity or video playback settings. The previous preference was unset. The desktop trial measured visible desktop power and CPU minimums. Its results are specific to the two visible apps and their activity during this visit.

To restore the earlier motion preference independently of CPU scaling, run `gsettings reset org.gnome.desktop.interface enable-animations`. To request reduced motion again, run `gsettings set org.gnome.desktop.interface enable-animations false`.

## Optional application settings

The automatic CPU service applies to the regular programs you already run. For longer x264 exports while using other applications, [`eyelinux-ffmpeg --efficient`](../cpu/codec/README.md) leaves the six fastest cores available to other processes. The plain `eyelinux-ffmpeg` command is faster for a single export. The extra option applies to one invocation. Neither changes your system FFmpeg or the CPU profile.

For repeated dense FP32 matrix multiplication, [`MatmulPool(3, spread=True)`](../cpu/matrix/README.md#repeated-products) in the private Python module reuses a sleeping worker on each CPU cluster. The caller keeps its original CPU assignment. No changes to NumPy or system-wide math settings are needed.

For a six-worker job dominated by streaming large arrays, the [placement test](RESULTS.md#spreading-six-workers-across-the-chip) used `taskset -c 2,4,8,9,15,16` before the command on this Mac. This change lasts only for the child and its descendants. Use it only when all those CPUs are already available to the job. It sped up bulk array copies but slowed both integer calculations and CPU-only token generation. Normal commands keep the full CPU set.

For repeated copies, scaling or addition on large FP64 arrays, the optional [ArrayPool helper](arrays/README.md) can distribute the existing NumPy operations across three CPU clusters. Its six-worker mode improved both elapsed time and measured energy for large arrays. Call it inside a program that needs these operations. Existing programs continue to use their ordinary NumPy settings.

## Checks and removal

Run these read-only checks from `~/Projects/eyelinux`. Unit tests use temporary paths for control writes.

```sh
python3 -I -B adaptive/verify.py
python3 -I -B adaptive/regression.py
python3 -I -B overnight/installation.py
```

The [offline verification](RESULTS.md#rechecking-the-local-evidence) also covers the saved measurements. `eyelinux-cpu stock` keeps the original limits in place until you select `eyelinux-cpu adaptive` again. For complete removal, first close benchmark and local inference sessions. On AC in a normal Terminal, select stock and remove overlays in reverse order. The commands check for the timing and light options before removing them.

```sh
cd ~/Projects/eyelinux
eyelinux-cpu stock &&
if test -e /var/lib/eyelinux-cadence/active; then
  python3 -I -B adaptive/cadence/install.py remove
fi &&
if test -e /var/lib/eyelinux-light/level; then
  python3 -I -B adaptive/light/install.py remove
fi &&
python3 -I -B adaptive/response/install.py remove &&
python3 -I -B adaptive/install.py remove
```

Confirm with `ilinux-cpu status` and `systemctl status ilinux-thermald`. The setup tools use sudo in the owner's own Terminal, verify their inputs and do not add any sudo permissions. If the normal controller cannot be reached, the independent manual recovery in a Terminal is `sudo systemctl disable --now eyelinux-cpu` followed by `sudo ilinux-cpu safe`. This does not uninstall the drop-ins. Keep the project directory for the CLI, client launchers and full removal tools. All runtime service code is in root-owned system paths.

This work required no reboot or EFI write. The service restart and enablement checks establish the current state. The next ordinary boot is the independent test of startup.
