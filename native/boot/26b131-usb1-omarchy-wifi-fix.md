# USB1 Omarchy: Wi-Fi fix for the second desktop boot, December 2, 2026

Offline work only. Nothing here has run on the Mac. Only the boot kit changes; the base
root, Stage 2, kernel and device tree stay as they booted. No Recovery visit, policy,
firmware or partition change is involved.

## What failed

The [first desktop boot](26b131-usb1-omarchy-native-m1-2026-12-02-result.md) showed
networks, but every NetworkManager activation ended after about 25 seconds with
`ssid-not-found`. It never reached IP configuration. NetworkManager uses that reason when
wpa_supplicant never starts associating with the network.

## Cause

**Likely**, from the pinned source and the community's reports. Not yet confirmed on this
Mac: the boot captured no supplicant log.

The pinned kernel's T6050 Wi-Fi driver (`apple_centauri_t6050`) predates several fixes
the aurora-silicon community made for NetworkManager. Our driver file is byte-identical
to the version just before them. Two of those fixes alone each stop a NetworkManager
connection:

1. **Scans refused.** The driver leaves `max_scan_ie_len` at 0. cfg80211 then refuses with
   `-EINVAL` any scan that carries IEs, and wpa_supplicant 2.11 adds Extended Capabilities
   to every scan it starts itself. On an M5 Pro with Fedora's NetworkManager, every such
   scan failed and the Mac never connected
   ([aurora-silicon/linux#2421](https://github.com/aurora-silicon/linux/pull/2421)).
   Why networks were still listed is not established. One likely explanation: the
   scans NetworkManager requests over D-Bus carry no extra elements and succeed, while a
   connection waits for wpa_supplicant's own scan, which is refused. The supplicant then
   never gets to associate, which matches what we saw.
2. **Connect refused.** NetworkManager's default WPA-Personal profile offers PSK,
   PSK-SHA256 and SAE. The old driver picked an AKM the station's RSN element did not name,
   or lost the PSK when more than two AKMs were offered, and refused with `-EOPNOTSUPP`
   ([aurora-silicon/linux#1725](https://github.com/aurora-silicon/linux/pull/1725), tested
   on a 16-inch M5 Pro with NetworkManager 1.58). A refusal that fast leaves no
   associating state for NetworkManager to see, so it too ends as `ssid-not-found`.

## Fix

[Job 101](../../virtualization/jobs/101-centauri-wifi-fix/README.md) rebuilds the pinned
kernel in the VM with eight upstream commits and keeps only the Wi-Fi module:

- the two fixes above;
- the AP's status code on a failed join;
- fallback from a failing 6 GHz band;
- beacon-length listening on active channels;
- 6 GHz scanned after the other bands;
- from an open pull request tested on a J716s, joins to WPA/WPA2 mixed-mode routers.

The rebuild's Image and every other module came out byte-identical to the booted ones, so
the new module is built for exactly this kernel. The kit's add-on archive replaces the
module file in the root. Nothing else in the boot path changes.

## Also in the new kit

- `ilinux-wifi-report` collects in one command what is needed if Wi-Fi still fails:
  - the driver identity (is the fixed module in use);
  - its scan and security capabilities and the regulatory domain;
  - NetworkManager's state and the saved profile's security settings;
  - the saved network's band, security and PMF flags as the scan cache lists them;
  - counts and lines of refused scans, refused connects, rejected joins and status codes.

  Network names, hardware addresses and IP addresses are replaced before anything is shown.
  `ilinux-wifi-report retry` turns on NetworkManager and supplicant debug logging, retries
  the saved network for up to a minute and then reports.
- The driver's connect-refusal messages are compiled in, so the report names the reason.
- `ilinux-hw-report` marks Wi-Fi OK only when connected, says what the GPU and Bluetooth
  rows do and do not show, and prints the compositor's renderer line correctly.

## Offline results

- **Rebuild:** with the fixes applied, the kernel Image came out byte-identical to the one
  that booted, and so did all 1,762 other module files. Only the Wi-Fi module differs:
  75,520 bytes, SHA-256 `ba96f7629ff8cba93c3c71f42fcaac8007aacb947d067bb7ba66ed89a1d8b01f`.
  It keeps the old module's name, version magic, dependency (`cfg80211`), license, aliases
  and exports. The symbols it newly needs come from the kernel or `cfg80211`. This kernel
  has no module signing, symbol versioning or structure randomization, so the module loads
  into the running kernel.
- **Kit v5:** the add-on archive grows from 27 to 30 entries (the module, its digest and
  `ilinux-wifi-report`). Stage 2, kernel, device tree and command line are unchanged. The
  RAM image is 88 KB larger than the one that booted.
- **VM:** the exact kernel booted the exact v5 initramfs to the image's default target. The
  fixed module matched its digest, loaded into the pinned kernel and unloaded. The Wi-Fi
  report ran to the end without a Wi-Fi device and said so. No unit failed. The VM has no
  Wi-Fi hardware, so association itself is untested.
- **Tests:** 29 image-tool tests pass, including the module pin, the report's redaction
  and its scan parser. Seven new mutations of those checks are caught. The 21 sender tests
  pass. The rendered sender is unchanged, `13efc7dd…19e8`.

Not established until the next boot: association with the owner's network, its band and
security, and whether a 6 GHz attempt delays the first join.


## M1 handoff

Only the boot kit changed. Keep the base root `omarchy-base.cpio.zst` (7ae349d3…4ba0)
where it is. Add two private files to `build/usb1-omarchy-m1/` (delivered as the folder
`usb1-omarchy-m1-v5`, with a `SHA256SUMS`):

| File | Bytes | SHA-256 |
| --- | --- | --- |
| `omarchy-kit-v5.bin` | 52,341,401 | `b912dbae3b9f005643a0ee2099fe0e395cee1d38de8f6fde4f96aaa3d00679c0` |
| `omarchy-kit-v5-framebuffer.bin` | 52,341,367 | `cdfb1c51a4947769627b974ffefdab98ee9c8a7934df8d36099d3bfdf7affabf` |

The supervisor's `desktop` and `framebuffer` profiles now name these files. Run the
sender tests and both offline preflights as before:

```sh
python3 -I -B tools/m1n1-client/test_usb1_ramroot.py
python3 -I -B tools/m1n1-client/usb1_ramroot_supervisor.py --host-tools-root <host tools>
python3 -I -B tools/m1n1-client/usb1_ramroot_supervisor.py --host-tools-root <host tools> --profile framebuffer
```

Points worth an independent look:

- the kit difference: only the add-on archive differs from the v4 kit that booted;
- [job 101](../../virtualization/jobs/101-centauri-wifi-fix/README.md)'s pins and its
  comparison;
- two commits from an open upstream pull request (TKIP group).

The first desktop run's timing rules still fit: the transfer took 380 s against a 30-minute
sender cap. A physical run needs the owner's go-ahead and a fresh cue.

## What to do in the session

1. Join Wi-Fi as before: Omarchy's menu or `nmtui`. The password from the last boot is
   gone with the RAM session.
2. Wait up to a minute. A first scan now takes about 5 seconds.
3. Run `ilinux-hw-report`. If Wi-Fi is not OK, run `ilinux-wifi-report retry`, then
   photograph the summary or open `~/ilinux-wifi-report.txt`.
4. Shut down normally.

If the router offers 6 GHz, the driver may try it first; after a failed 6 GHz join it hides
that band for two minutes and the next attempt uses 5 GHz. A phone hotspot set to
WPA2-Personal is a simple second network to compare against.

## Not changed

Trackpad scrolling, the CPU ceiling, idle power, audio and USB-C are as in the first boot.
The [plan and pitfalls](26b131-usb1-omarchy-desktop.md) still apply.
