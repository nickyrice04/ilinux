# M1 review: Omarchy v6 networking trial, December 2, 2026

**Confirmed offline:** source `8c9474cb079e3dcba14461afe6eec35f2f2aa86c`, both
delivered v6 kits and both supervisor preflights pass. The owner authorizes one
networking-only trial and explicitly declines video. The optional performance
baseline and full-frequency tools are outside this session's scope.

## Delivered artifact checks

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| Desktop kit | 54,099,717 | `1a80d27fccae258fa4098558dbb9024cffab5074961a25f275fadb5ae5554573` |
| Framebuffer kit | 54,099,683 | `9392f675822a8de3bd7b9250718e69094bc5ad268ba7c5e5ebd70f339d5975c5` |
| Unchanged base root | 2,819,350,337 | `7ae349d3597f19bae17638dcc0d6ddf32da843850f08c6e6b57d39fa95564ba0` |

The two delivered files were verified before intake, cloned read-only within the
workspace and rehashed. The frozen v4/base inventory was preserved separately.
Thirty current source/document pins were captured.

Read-only parsing of each actual kit confirms:

- Its complete Stage 2, device tree, compressed kernel and initramfs magic are
  byte-identical to the corresponding reviewed v4 kit. Only the following
  initramfs length field changes in the head.
- Boot arguments and trailing bytes are unchanged; the safe CPU default remains.
- Both add-ons are identical and contain exactly the current source's **38**
  entries, with safe paths, unique names, exact ownership, modes, alignment and
  archive terminator. Public overlay files match repository bytes; firmware and
  all other unchanged entries match v4.
- The 75,520-byte Wi-Fi module matches `ba96f762…1d8b01f`, is an AArch64 ELF file,
  and carries the exact kernel version magic. Its generated digest record matches.
- Optional benchmark binaries match their pins; remaining baseline inputs match
  repository bytes. They were inspected as data, never executed on M1. The boot
  service does not invoke the baseline tool.

**Nonblocking documentation finding:** the producer's v6 note says 37 add-on
entries; both actual kits and the exact source set contain 38. There is no extra
unlisted artifact member. Keep the frozen producer note/pins intact for this run;
correct its prose in subsequent producer work.

## Tests and upstream review

Sender tests: **21/21 PASS**. The exact delivered-kit method was initially skipped
before delivery, then run successfully once after intake. Image tools: **25 PASS,
7 skips** (five private reference-tree cases, private firmware output and private
standalone rebuilt-module input). Direct kit inspection verifies the delivered
module; it does not reproduce the original rebuild or eliminate those skips.
Both offline preflights pass with USB discovery and port opening false.

All eight upstream patch diff digests match the job's exact pins. They were
downloaded into an ignored directory and read as data; not applied, compiled or
executed on M1. Six commits come from merged upstream changes; two come from the
open mixed-mode-router PR. The scan-IE and NetworkManager AKM fixes are plausible
explanations for the earlier `ssid-not-found` result, not a confirmed diagnosis
on this Mac. Primary changes: [scan IEs](https://github.com/aurora-silicon/linux/pull/2421),
[AKM and join handling](https://github.com/aurora-silicon/linux/pull/1725),
[scan dwell/order](https://github.com/aurora-silicon/linux/pull/2674),
[mixed-mode routers](https://github.com/aurora-silicon/linux/pull/2872).

M5's byte-identical kernel/other-module rebuild and VM module-load/root-boot
results are reviewed producer evidence, not independently rerun on M1. No VM,
host installation, Recovery visit, enrollment, policy, volume or default change
was performed by M1.

## Authorized native scope

Use one fresh desktop sender receipt, 1,800-second sender deadline, no automatic
retry/reconnect or framebuffer fallback. The reviewed overall limit is 40 minutes
from the single Lab selection; the original selection timestamp and independent
timer were not supplied, so overall timing compliance cannot be established.

After desktop entry: one join through `nmtui`, wait up to a minute, then
`ilinux-hw-report`. If disconnected, one bounded `ilinux-wifi-report retry`
collects the patched-driver result. It redacts learned network names, MAC and IP
addresses, but does not cover every possible UUID or path identifier: inspect
and sanitize any report before copying it into this public workspace. Raw
journals and credentials are not requested or published.

No Ethernet/USB-network workaround is expected: USB-C data remains disabled in
this image. End with normal Linux poweroff and Macintosh HD desktop/default
return. Native transfer and networking outcome are recorded separately; artifact
acceptance alone does not prove association, DHCP, internet access or performance.
