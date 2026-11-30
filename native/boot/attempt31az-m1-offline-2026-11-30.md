# M1 offline review — 31AZ Omarchy root

November 30, 2026. Reviewed main `6ba415334734de0b619d8dd3e42fbbba595b3c9d`.
**SOURCE_BINDINGS_PASS_RECIPE_FINDING_NATIVE_HOLD.** No VM or native boot ran
on M1. The prior 31AY review and consumed transactions remain intact.

## Finding: fail closed on an unsuccessful optional desktop transaction

**[P2] `run.sh:85–89` treats every nonzero desktop upgrade exit as
`HELD_BY_DEPENDENCIES` and continues assembly.** It does not establish that the
failure occurred before commit, compare the before/after package versions or
verify that the retained compositor libraries are unchanged. An unexpected
package write failure or interruption therefore follows the same branch as the
expected dependency refusal. Later `ldd -r` and `pacman -Q` output do not prove
the original package set survived unchanged.

I exercised the exact unmodified conditional with a local shell-function stub,
without pacman or any image: exit 0 yields UPDATED; exits 1, 74 and 130 all yield
HELD_BY_DEPENDENCIES with branch exit 0. These are injected statuses, not real
ALPM transactions or evidence that M5's reported root is partially upgraded.
The reported actual dependency refusal remains producer evidence.

Before recipe reuse, either select the explicit retained compositor profile
without attempting its known-incompatible upgrade, or stop on unsuccessful
upgrade. Any optional clean-refusal continuation needs a qualified pre-commit
failure and unchanged complete package/version/file state. Preserve the current
artifact and logs; this finding does not authorize a rebuild or retry.
[Reviewed conditional](../../virtualization/jobs/098-j716c-omarchy-root/run.sh#L85).

## Fresh M1 checks

- Both Python files compile as source without running their modules; both shell
  files pass `bash -n`: **four syntax checks PASS**.
- The isolated original `write_probe_archive` function produced newc archives
  for **four starting alignments**. The independent system libarchive reader
  accepts all four, lists exactly the three intended files, reads the exact
  embedded smoke script, and confirms the unit's command-line gate and timeout.
  Prefix bytes are preserved. No real root or Linux unpacker was involved.
- All eleven input-manifest rows have valid, distinct SHA-256/path records.
  **Six bindings match earlier records exactly:** Attempt27 root, 31AY Image,
  matching modules, published Mesa, Vulkan and Vulkan loader. The two Aurora
  package hashes and loader hash are the same control as 31AY. Aura and the
  required 27.2.1/26B131/OS mBoot20457.41.3 tuple remain unchanged in the handoff;
  Aura is not an input executed by the VM smoke test.
- All **eight new source/document files** are recorded by digest. Retained
  **63 AY +22 AX pins** and **502 prior evidence/artifact/report/closed-receipt
  files** remain unchanged. The prior 99-method coverage is reused, not rerun.

Installed Python 3.9.6 and `caffeinate -i` were used. Only the archive writer and
the stubbed conditional executed; neither launcher, assembly script, smoke
script, package manager nor downloaded program executed on M1. Archive fixtures
were deleted. No server, staging, install, device/policy access or restart ran.

## Input, signature and VM evidence limits

The assembly source uses three read-only input shares, verifies their pinned
hashes before extraction, builds in guest tmpfs and keeps package operations in
the disposable root. It initializes a separate guest keyring, pins the Aurora
public key bytes/full signer fingerprint, populates ALARM trust there, checks
each package's detached signature/signer and requires ALPM signatures. Its
first package transaction requires stock Mesa as the sole removed package.
This is source review, not a fresh cryptographic verification on M1.

The root's key exclusions, blank machine-id, removal of old boot042 keyboard
blacklist/service and Qt frame-callback override, and masks for old keyboard,
USB gadget/TTY and SSH services are explicit. They remove old campaign entry
points; they do not establish a replacement control/transfer channel.

M5 reports retained Hyprland **0.56.2-7**. The assembly selects package files
for Aurora Mesa/Vulkan **1:26.3.0_devel.202611101320.10161a78e60-1**, loader
**1.4.363.0-1** and supplemental implicit layers **1:26.3.1-3**; the producer
reports the graphics transaction completed. The attempted Hyprland 0.57.2-2,
Aquamarine 0.16.0-1 and Hyprgraphics 0.7.0-1 transaction is reported refused.
Retained Hyprland 0.56.2 is an explicit deviation from the community's 0.57.2,
requiring its own session validation.

`pacman -Q` in both assembly and VM smoke names the four principal installed
packages; the source prints versions but does not compare them to an expected
version manifest. The actual installed-package/transaction/signature receipts,
2,819,350,209-byte root, matching kernel/modules and package inputs are absent
at their recorded paths in the examined M1 checkouts. Their bytes, actual ALPM
state, module count and VM console/package-version outputs were **NOT VERIFIED
on M1**. No archive transfer/download or VM rebuild was requested or performed.

The reported real ALPM test covers one signed Vulkan-loader reinstall refusal
with an unqualified/unreadable board identity and preservation of that library's
digest. It does not exercise the path hook, package removal, every protected
package family or a qualified J716c runtime. Those checks remain before deployment.

The VM smoke checks PID 1, release string, 16 KiB pages, eight virtual CPUs,
no network/disks, module dependency resolution, compositor executable, Lua syntax, library loads
and **software** EGL. Its success marker deliberately permits config-only errors:
full Omarchy and timer fixture exits 139 are reported, while a minimal fixture
exits 0. The scoped boot smoke can pass; compositor-session readiness cannot.
Neither library loading nor software EGL proves native G17C/Vulkan rendering.

## Narrowest remaining route and agreement with 31AY

Keep the exact-board 31AY control. The prior pinned community source/config
review is reused; generic sibling-board instructions are not substituted.
The current handoff advances root assembly but leaves these 31AY gates open:

1. Establish selected **Lab-local** OS firmware/GPU/DCP/N1 identities and paired
   Recovery. A version string or global system update alone is insufficient.
   Any required supported refresh needs its exact trusted installer, shared
   firmware effects, preservation/rescue plan and separate owner authorization.
2. Qualify **pre-kernel** boot021/Aura-to-Aura proxy upload and chainload: matching
   ABI/carrier, board/firmware guards, CTXR executable placement, bounded upload
   and readback. Bare Stage1 is proxy-only; Lab APFS Data is not a FAT ESP.
   A direct composite would instead need a new independently validated layout.
3. Separately qualify the **post-kernel** early-Linux/full-root transfer and
   authenticated collection channel. Aura CDC/KIS success does not prove a
   Linux USB gadget rebind or root switch. The old Attempt27 receiver/sender
   cannot simply be reused with the masked services/new kernel; SSH is masked
   in this derivative. A fresh early receipt, local keys/network provisioning
   and a bounded transfer/switch plan are missing. N1 is a separate possible
   control carrier, not evidence for Linux USB.
4. Bind the runtime DT and firmware to this unit. Foreign reference DROM/ADT
   stays private/nondeployable. Preserve the source's GPU/DCP gates and check
   actual MCC/SLC behavior for the chosen route. Validate retained compositor
   in a real desktop session, with explicit EGL/Vulkan/compositor renderer,
   panel readback and accurate/responsive input; config parsing is insufficient.
5. Retain the **physical watchdog/guardian**, finite pre-open feeding, sole
   authenticated renewal, actual expiry, manual Macintosh HD route and newly
   qualified boot021 functional fallback. These are not superseded by the
   shorter 31AZ next-steps list or VM poweroff. Bind a fresh AX kit to new
   artifacts/post-transition baseline; never reset/replay old consumed state.

Next is M5's offline recipe repair and missing-input/desktop/transport closure,
then a concrete owner-reviewed single acceptance/return proposal. That future
window should check 18 online CPUs and topology/concurrent work, actual native
renderer/panel, input, N1 connectivity, temperature and read-only NVMe identification.
Performance/battery measurements follow acceptance. **No physical cue now.**

Native Linux/SMP/GPU/NVMe/network/performance, selected-target firmware/live
version, enrollment, actual watchdog/reset/rescue and firmware/security/volume/
Startup Disk changes remain **NOT RUN on M1**. Original Full Security and prior
Macintosh HD/default confirmations stand without a repeat query.
