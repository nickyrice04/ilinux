# Job 101 — T6050 Wi-Fi module with the upstream NetworkManager fixes

The first Omarchy desktop boot on the J716c saw networks but every NetworkManager
connection ended with `ssid-not-found`
([M1 result](../../../native/boot/26b131-usb1-omarchy-native-m1-2026-12-02-result.md)).
The pinned kernel's T6050 Wi-Fi driver predates fixes that the aurora-silicon
community made for exactly this. The most important one: the driver left
`max_scan_ie_len` at 0, so cfg80211 refused every scan wpa_supplicant sent with its
usual Extended Capabilities element, and NetworkManager never connected.

This job rebuilds the pinned kernel in the project VM with eight upstream commits
applied to `drivers/net/wireless/apple/centauri/t6050/centauri_wifi.c`, and keeps only the
Wi-Fi module. The pinned driver file is byte-identical to the parent of the first fix, so
all eight apply with full context.

| Commit | Upstream state | Effect |
| --- | --- | --- |
| `fb716f29c5b2` | merged, aurora-silicon/linux#1725 | NetworkManager's default WPA-Personal profile is no longer refused |
| `58901577888b` | merged, aurora-silicon/linux#1725 | a failed join reports the AP's status code |
| `c40b5ec3249d` | merged, aurora-silicon/linux#1725 | after a failed 6 GHz join, fall back to the network's other bands |
| `0bbd360698ce` | merged, aurora-silicon/linux#2421 | scans that carry IEs are accepted (the `ssid-not-found` cause) |
| `d9e916ccb972` | merged, aurora-silicon/linux#2674 | active channels listen long enough to hear beacon-only APs |
| `dce09c0f6d6a` | merged, aurora-silicon/linux#2674 | 6 GHz is scanned after the other bands, on its preferred channels |
| `88715772c909` | open, aurora-silicon/linux#2872 | WPA/WPA2 mixed-mode routers (TKIP group) can be joined |
| `a2cf8b937632` | open, aurora-silicon/linux#2872 | SAE is still refused with a TKIP group |

The driver's connect refusals are `dev_dbg()` messages and this kernel has no dynamic
debug, so the build adds `CFLAGS_centauri_wifi.o := -DDEBUG` to the driver's Makefile.
They then reach the kernel log, where `ilinux-wifi-report` collects them.

## Run

```sh
python3 -I -B virtualization/jobs/101-centauri-wifi-fix/fetch_fixes.py build/<fixes>
python3 -I -B virtualization/jobs/101-centauri-wifi-fix/run-host.py build/<run> --fixes build/<fixes>
```

`fetch_fixes.py` downloads the eight commits as patch text with the GitHub CLI and checks
each diff against `fixes.json`. The patches are GPL code and stay in the private build
directory. The VM has no network and mounts every input read-only:

- job 096's pinned kernel inputs;
- the fixes;
- the pinned build's `Image` and module archive.

## What the guest checks

- The source, toolchain and configuration are job 096's. The kernel inputs and the
  configuration comparison are the same checks, from the same `prepare.py`.
- The pinned driver file and Makefile have their expected digests before patching, and
  the patched driver has its expected digest after.
- The rebuilt `Image` is byte-identical to the pinned one, and so is every installed
  module except the Wi-Fi module. That shows the rebuild is the running kernel's build.
- The new Wi-Fi module keeps the old one's name, version magic, dependencies, license and
  aliases. Its exports are unchanged, and every symbol it needs comes from the kernel or
  from a module it already depends on.

The kernel has no module signing, no symbol versioning and no structure layout
randomization, so a module from the same build loads into the running kernel. The kit's
VM check then loads it into the pinned kernel.

Output: `build/<run>/job/out/apple_centauri_t6050.ko` and `comparison.json`. Nothing
here has run on the Mac.
