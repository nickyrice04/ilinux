# First supervised 79 trial

**Completed December 21, 2026. Build 58 is running and remains the default. The trial was consumed. No further restart is pending.** The 79 payload and its separate module tree remain staged for follow-up. The manual instructions below are historical.

## Evidence from the physical laptop

- Signed 79 booted on the J716c. At 37 seconds the early check had only the expected uptime warning. At 205 seconds the second sample and all 24 boot checks passed. The watchdog driver logged adoption of WD2. A deliberate watchdog reset was never tested.
- The GPU module, panel, backlight reading and counts for the camera, Wi-Fi, Bluetooth, two sound cards and four Type-C class entries matched before, during and after. These were detection checks. They do not establish working audio, rendering, external hotplug, sleep or battery gains.
- The kernel log comparison covers 58, 79 and 58 again, indexed relative to the return boot. No matching panic, DART fault, GPU fault or storage error was found. All three boots showed the same missing optional AVD firmware and two DCP LAS timing messages. See [AVD](../dart/README.md).
- After the normal return, the raw FAT check passed and status showed the marker spent. Nine protected default and fallback files matched their original hashes. The full 58 health check passed 62 checks with 10 of 10 tracked app launchers present, before adding the separate Writer launcher.

A December 22 review identified a [microphone setup failure](../system/micpath/README.md) in the first trial. The card count did not detect the rename. The four Type-C class entries include [three USB-C ports and MagSafe](../system/docks/README.md). No dock data or video path was exercised.

## Next persistent session

Keep 58 as the working default. Do not rearm, change the default, reboot or suspend unattended. The owner's permission covered the completed trial. Prepare the next supervised comparison offline. Keep the root recovery copy and record any changes that affect the plan digest or service checks.

1. Use the current worker settings for new Claude Code work. Keep 84 on hold. Retain thermal, speaker and watchdog protections. Start with offline fixtures for CPU, graphics, media, I/O and power. Review the [memory incident and holds](../resilience/README.md) before even a reference run.
2. Codex owns the integration, recovery checks, Qwen4 and other ML work. Audit 58-only guards and use measured compatibility checks before broadening any allowlist. Keep the stock SEP protection and Touch ID masks for guarded boots until separately qualified.
3. Plan a supervised 79 session for actual accelerated rendering, storage, network, hotplug and audio checks. Compare matched temperatures and workloads. Address suspend and battery trials separately with the owner present. A normal startup and return alone do not establish daily-driver readiness.

## Original procedure

At 12:33:58 EST on December 21 the running system was build 58. With the owner's explicit approval, I staged the separate signed Linux 79 payload and armed the guarded trial. No reboot command was sent. The owner was asked to restart normally, sign in by password and run `check79`, then restart normally when asked. If already on 58, stay there.

Keep AC connected and the lid open. Avoid SD cards, docks, sleep, kernel updates, normal work, watchdog tools and further boot changes during the test. The kernel can stop feeding the hardware watchdog after about 15 minutes on 79, even with a working desktop. Do not rely on that reset. Use a normal restart early. If the desktop will not start, try Ctrl+Alt+F3 for a console login. A dark screen may be a boot hang. Allow up to 20 minutes for the guard before intervening.

## On the trial

Run `~/.local/bin/check79` as the desktop user. This link points to `~/Projects/eyelinux/summit/trial79/check`. It checks kernel identity and services, samples device readiness, and on a healthy 79 repeats at 205 seconds of uptime. It never reboots, writes to boot files, opens the watchdog or enables services. A 58 start does not prove the request is spent. Return here on 58 and check the marker before another restart. Touch ID and the adaptive CPU requester are intentionally disabled on 79. Some GPU and Qwen launchers are pinned to 58.

## Operator handoff after a restart

Use `uname -r` first. On 58 start with these read-only checks. The root-only copy of the reviewed tool and recovery data is persistent and its status command matched the initial tool after arming.

```bash
B=/var/lib/eyelinux-trial79-recovery
sudo -n /usr/bin/python3 -IB "$B/ktrial.py" raw-esp "$B/plan.json" --live --confirm adcef525220a
sudo -n /usr/bin/python3 -IB "$B/ktrial.py" status "$B/plan.json" --live --confirm adcef525220a
```

On a failed check avoid all EFI writes. Refer to the [FAT recovery section](../ktrial/README.md). Armed means a trial is still pending. Do not repeat a boot until reviewed. Consumed means the request was spent. Review the host report under logs in boot79-* and kernel evidence in verify-boot-c82817b6f0e1-*. Compare default devices with boot79-dbjskiw0 and inspect the trial journal for errors. The post-trial decision on retaining the separate files or rolling them back is separate from promoting a build. Leave the default on 58. Do not rearm or promote without approval.

The preflight record contains plan.txt, original SHA-256 hashes, signature key, fresh dry run, gates, staging and arming results. All nine post-arm raw checks passed. The nine default and v9 files matched their original hashes. The prior spent marker is saved alongside those copies in the recovery directory under before/. Never manually copy them into the EFI partition to clean up a trial. Use the verified tool and its journal. The temporary check79 link may be removed after the trial if still pointing here.

## Work to resume on 58

Qwen's desktop writing request hit the 4096-token cap during a tool call. The [Writing preset](https://github.com/nickyrice04/eyelinux/blob/main/ai/dshlatency/README.md) and [Qwen4 Writer](https://github.com/nickyrice04/eyelinux/blob/main/ai/longwriting/README.md) are optional. The two-part live test saved 1,236 words. For general responsiveness use the [latency work](https://github.com/nickyrice04/eyelinux/blob/main/ai/latency/README.md). Compare a short chat, code, tools, a large prompt and multi-turn desktop use. Measure queueing, load, prompt processing, first visible output, cancellation, and sustained speed separately. Keep ML work with Codex.
