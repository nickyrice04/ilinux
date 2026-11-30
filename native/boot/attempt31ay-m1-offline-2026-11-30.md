# M1 independent 31AY and community compatibility review

November 30, 2026. Reviewed main `e5583b0`, including build publication
`5f416a0`. **OFFLINE_PASS_WITH_EVIDENCE_LIMITS_NATIVE_HOLD.** The new pure
tests pass. No actionable defect was found in those tested components. This
does not qualify a deployment, firmware transition or native boot.

## Independently reproduced on M1

| Check | Result |
| --- | --- |
| 31AY published source SHA-256 entries | 63/63 exact |
| Retained AX source SHA-256 entries | 22/22 exact; historical suites reused |
| Stack manifest validation | PASS; 15 artifact records; readiness and authorization false |
| Stack validator / package freeze / lease methods | 39 PASS, zero skips |
| Firmware reader fake-API and pure-byte methods | 19 PASS, zero skips; live reader not invoked |
| Kernel source/config/manifest/signature-decision methods | 30 PASS, zero skips |
| Graphics archive/provenance methods | 11 PASS, zero skips |
| Total fresh unittest methods | **99 PASS**, zero failures/errors/skips |
| Earlier evidence, artifacts and closed/consumed receipts | 478 files unchanged before and after tests |
| Previously reviewed complete J716c config | Reused exact 330,809 bytes, SHA-256 `3c11e751cb6d6e0358429230d28121c7f383aa5437a2e0b7d181b85f6dd7dbe8` |

The five commands in `tools/m1n1-client/attempt31ay-instructions.md` ran with
installed Python 3.9.6, `-I -B`, under `caffeinate -i`. Test fixtures used ignored
workspace scratch and were cleaned by their harnesses. No host install, VM,
third-party build execution, firmware reader, ALPM installation, device, policy
or boot controller was run. Earlier AX/AW/AV runtime suites were not repeated.
The primary dirty checkout and earlier review directories were preserved.

## Build evidence and its limits

The source/config/toolchain and build/result records are internally consistent
with a matched source reproduction, rather than publisher binary equality:

- Kernel job 096 reports a complete 548-second build, 1,749 same-release
  AArch64 modules, a 16 KiB Image and eighteen static CPU nodes. Only the two
  stated tool metadata differences (`CC_CAN_LINK`, unused `PAHOLE_VERSION`)
  are allowed by the full-config comparison. Different bindgen and Image
  hashes remain explicit. Static topology is not native SMP evidence.
- Graphics job 097 distinguishes full Aura Stage1/Stage2 and Mesa compilation
  from test success. Its untouched Mesa suite remains **175 PASS / 4 FAIL**,
  guest exit 1. The separately recorded test-only derivative is **179 PASS**.
  The driver retains the AGX3 CPU-transfer fallback; shim tests do not prove
  native BGRA/RGBA conversion. The derivative source and archive-preservation
  sequence were read, not compiled or executed on M1.
- The seven compiler-signature verifications and full source-tree proofs are
  **M5 producer evidence**, not fresh M1 GPG/archive/build verification.
  Signature decision tests use fake results. Repository digest or PGPSIG-byte
  comparison alone is not signature verification or key-trust qualification.
- **None of the 15 recorded 31AY build artifacts is held at its recorded path
  in the active or two retained M1 checkout roots. Artifact-byte verification,
  actual Mesa logs, six genuine-source transform tests and full VM rebuild are
  NOT RUN on M1.** No image or toolchain was downloaded to fill this gap.

Producer bindings require qualified wording. Twelve of fourteen historical
kernel v4 recipe hashes match current source directly; `build-host.py` and
`prepare.py` differ as the producer's documented later manifest-preflight
hardening. Their current admission is tested, but the exact old recipe was not
recovered here. Thirty-two of thirty-three graphics producer bindings match,
including the deterministically filtered support-package manifest; its copied
stack manifest differs from the final published build-populated manifest.
These are not evidence of compiler-output corruption. Preserve the exact
producer snapshots or a digest-verifiable delta before claiming independent
reproduction of *all* historical producer inputs. Current 63 source pins pass.

The validator safely keeps native/restart/update readiness false; package/path
hooks freeze the initial critical stack without an override. Actual ALPM
matching still needs a disposable Linux-root run. The pure lease decisions do
not arm a watchdog, supply authenticated transport or enforce physical expiry.
In particular the pinned kernel can feed a pre-open watchdog indefinitely, and
a reset does not select Macintosh HD. These remain deployment requirements.

## Compatibility comparison requested by M5

The following are three separate choices. An individual current repository head
or a sibling-board result does not qualify their combination.

| Field | 31AY control | Erik's observed daily trees | Aurora Arch Testing installer reference |
| --- | --- | --- | --- |
| Board and evidence | Exact J716c publication; bounded RAM Arch/Hyprland hardware report; our builds only | Exact J716c feature reports and daily source records; no complete matching-stack report located in the examined records | `apple,j716c` catalog admission; installer composition remains experimental |
| Kernel / config / DTB | `a59e709c`; complete config `3c11e751…d7dbe8`; same-build Image/modules/DT required | Linux `2c314954` / ewb417 observed; source includes second MMIO range; actual booted full config and DTB digest for this trio **UNKNOWN** | Build `46403311419` source/catalog identities published; exact installed kernel/config/DTB tuple and physical J716c first boot **UNKNOWN** |
| Stage1 / Stage2 | New blank/proxy generic Stage1 candidate; graphics Stage2 `9da61857`; installed publisher Stage1/configuration **UNKNOWN** | Aura `93f959e4` says daily Stage2 uses main `42243c6b`, including #549 and #585; installed Stage1 identity/configuration **UNKNOWN** | Separate installer provides Stage1/ESP deployment machinery; this is not the current Lab's RAM transport |
| Mesa / desktop | `10161a78`; publisher's exact package identities and Hyprland 0.57.2; own DESTDIR is research output | Mesa `98cb6295` independently observed; package hashes and compositor renderer tied to the above exact daily pair **UNKNOWN** | Arch Minimal payload is not an Omarchy/Hyprland acceptance report; exact tested graphics packages **UNKNOWN** |
| Apple firmware | OS 27.2.1 / **26B131**, publisher mBoot **20457.41.3** plus GPU/DCP loaded-image checks; separate global-system inventory **UNKNOWN** | Exact OS build, global system firmware and loaded GPU/DCP tuple for these three heads **UNKNOWN** | Experimental universal stub 27.2 / **26B123**; minimum system mBoot **20457.41.3**, macOS 27.2 and paired Recovery floor retained; not 26B131 equivalence |
| Our readiness | Offline review passes; firmware/root/transport/rescue/guardian gates open | Do not mix these heads into 31AY without new complete bindings and regression review | Catalog and release availability do not establish physical qualification or authorize installation |

31AY's control tuple is from the [pinned complete publication](https://github.com/cameroncooper/linux/blob/5e11068a1c6d8fccb155bc6e0159cc16107e53ec/Documentation/arch/arm64/apple-j716c-bringup/pins.json),
whose exact config and prior M1 source review are reused. The daily source
records are [Linux ewb417](https://github.com/aurora-silicon/linux/commit/2c314954d20ff579be8b952ed9a3a7b522f31c5b),
[Aura daily](https://github.com/aurora-silicon/aura/commit/93f959e4d40197c6df208049a7dc5ef9d099ceef)
and [Mesa daily](https://github.com/aurora-silicon/mesa/commit/98cb62952c232615ca0ef1d8c4ccb6400497e012).
They were read independently, not built. Searches and the cited PR reports did
not locate the missing all-component daily tuple; this is a bounded evidence
gap, not proof that no such report exists.

## November 30 findings

**Confirmed public source/report distinction:** Linux #3662 is merged. Its
author reports an exact-board desktop recovery after adding the second die-0
MMIO range to a newer media-enabled tree. The range is present in ewb417 source.
For a newer build, inspect the *compiled* DTB's range and enabled media DART
resources. This does not diagnose our earlier logo stalls or require blindly
patching the older control. [Fix and hardware conditions](https://github.com/aurora-silicon/linux/pull/3662),
[pinned daily DT source](https://github.com/aurora-silicon/linux/blob/2c314954d20ff579be8b952ed9a3a7b522f31c5b/arch/arm64/boot/dts/apple/t6050-j716c.dts#L63).

**Confirmed source behavior; performance effect on our M5 unmeasured:** Aura
#549 restores T6050 MCC handoff in **ESP Stage2 only**. With the newer disabled
MCC DT node, direct Stage1 omits that handoff and leaves SLC off. The reported
hardware checks there are J714s; they are not a J716c memory benchmark. Any new
RAM-composite route must explicitly retain/qualify the needed MCC handoff and
read the resulting MCC/SLC state before comparing memory speed. Retain this as
a boot-route variable, not an explanation of our old lag. [MCC change](https://github.com/aurora-silicon/aura/pull/549).

**Experimental installer admission is now real source metadata.** Alpha 27
publishes source `ea336231`; its firmware qualification file lists J716c as
experimental under 26B123. The pinned Arch Testing catalog enables J716c and
names payload `46403311419`; its payload and metadata digests agree with the
delivery record. The matching release page exists. The delivery record still
says physical qualification is pending; Alpha 27's notes say Arch retains its
earlier image while Fedora receives new images. No payload, signed catalog,
DMG notarization, image signature or physical first boot was verified here.
[Alpha 27](https://github.com/aurora-silicon/aurora-installer/releases/tag/v0.1.0-alpha.27),
[experimental firmware record](https://github.com/aurora-silicon/aurora-installer/blob/ea336231327014483b8b90268c1f28709daa1102/macOS/scripts/firmware-qualification.json),
[catalog](https://github.com/aurora-silicon/aurora-distributions/blob/29356ccc0c188a31f688ceed8e27b5f430ebb4b5/site/installer/Profiles/arch-minimal/catalog.json),
[delivery](https://github.com/aurora-silicon/aurora-distributions/blob/29356ccc0c188a31f688ceed8e27b5f430ebb4b5/site/installer/Profiles/arch-minimal/delivery.json),
[payload release](https://github.com/aurora-silicon/alarm-aurora/releases/tag/payload-arch-minimal-46403311419).

**Reuse recipes, retain destination boundaries.** N1 provisioning #261 is merged
and describes selecting image/ticket from the same restore identity as the stub,
with per-unit calibration staying local. That selection/filename/coverage logic,
package assembly and firmware checks can inform a privately provisioned RAM
root. The installer executor, new ESP/boot/root partition layout and ESP Stage2
path cannot be applied to the existing Lab APFS Data directory. 26B123 admission
does not qualify 26B131 GPU/DCP inputs. [N1 provisioning](https://github.com/aurora-silicon/aurora-installer/pull/261),
[pinned installer policy and partition contract](https://github.com/aurora-silicon/aurora-installer/blob/ea336231327014483b8b90268c1f28709daa1102/macOS/Sources/AuroraAppleInstaller/NativeInspectionPolicySource.swift).

**Rendering must be measured.** Omarchy release 11 is still J714s-only. Its
maintainer corrected an earlier software-rendered desktop claim and reported
hardware rendering with Mesa `e705eca833f`. A separate J714c owner reports G17C
on that Mesa with board-specific patches and different system firmware. Neither
is an exact J716c drop-in image. Require EGL, Vulkan and the active compositor's
renderer in our acceptance run. [Release scope](https://github.com/betizzel/omarchy-m5/releases/tag/omarchy-j714s-11),
[renderer correction](https://github.com/betizzel/omarchy-m5/blob/581094621dff10d467f5bb9f6f4423c38cba6e6d/docs/work/release-11.md),
[J714c report](https://github.com/betizzel/omarchy-m5/issues/36).

**Later feature evidence stays separate.** Aura #585 is merged; Linux #3663 was
open at review and reports J716c panel/Wi-Fi/desktop resume with a remaining
Bluetooth error. GPU #3306 has useful earlier-head J716c stress results, but its
November 30 integrated-head review explicitly requires fresh hardware rows.
Do not promote earlier trials to daily-head qualification or add suspend to the
first acceptance window. [Loader sleep fix](https://github.com/aurora-silicon/aura/pull/585),
[kernel sleep trial](https://github.com/aurora-silicon/linux/pull/3663),
[GPU revision limits](https://github.com/aurora-silicon/linux/pull/3306).

## Recommendation and missing inputs

**Next build: finish one J716c Omarchy RAM-root deployment from the coherent
31AY control, keeping its 27.2.1/26B131 contract.** Keep newer daily heads as a
separate research candidate until a full kernel/config/DTB/loader/Mesa/firmware
binding exists. Preserve the built control and producer results. This is an
engineering recommendation, not a restart or update cue.

Before proposing the single native test, M5 must supply:

1. An exact compatible Lab-refresh installer/trust/signing and paired-Recovery
   plan, shared-system firmware effects, space/backup requirements and manual
   rescue. Historical Apple advertisement is not current personalization proof.
   The old system mBoot observation is not an inventory of selected Lab firmware.
2. A bounded partition-free transport design: matching Aura proxy/RAM upload or
   a newly validated inline composite. Prove ABI, CTXR layout, DT/initrd placement,
   actual MCC/SLC behavior and private local GPU/DCP/N1 firmware provisioning.
   Blank Stage1 alone has no ESP binding and no Omarchy payload.
3. The new root/package closure: same-build modules, reviewed full desktop Mesa
   packaging, working loader/library paths, no forced software renderer, N1 and
   input tooling, plus disposable-root ALPM tests. Job097 DESTDIR is not that root.
4. Physical watchdog arming, finite pre-open feeding, exclusive authenticated
   renewal, proven expiry and an independent human stop/return path. Bind a new
   AX kit to the new artifacts and fresh post-transition baseline; preserve old
   consumed state. Requalify exact boot021 as a *functional* fallback on the new
   firmware and retain manual paired-Recovery → Macintosh HD independently.
5. A concrete reviewed acceptance/return proposal for separate owner approval.
   First prove **18 online cores**, three-cluster/cache/affinity/capacity topology,
   real concurrent work, temperature-qualified conservative clocks, accelerated
   EGL/Vulkan/compositor and panel correctness, accurate/responsive keyboard,
   and **N1 Wi-Fi/DHCP/SSH**. Keep firmware-owned fans and conservative idle/RTC/
   ATC2 limits. CPU/RAM/GPU performance and battery comparisons follow acceptance.

No server, staging, restart, live target-version/security query, reset/rescue,
installation, firmware/volume/Startup Disk change or native attempt occurred.
Original Full Security and prior Macintosh HD/default confirmations are retained
without a new query. **Native Linux/SMP/GPU/performance, firmware transition,
enrollment and physical guardian/live reset/rescue remain NOT RUN.**
