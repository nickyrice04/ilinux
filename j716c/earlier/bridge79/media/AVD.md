# AVD (hardware video decode) on the J716c: the gap and the options

Status on both 58 and 79: **the AVD platform device exists but no driver is bound, so there is no
decoder node.** Every boot logs `Direct firmware load for apple/avd-fw-v5-t2.bin failed`. All video
decode currently runs on the CPU. AVD decode on this machine is **untested hardware**.

## Why it is unbound

| Fact | Source |
|---|---|
| The J716c device tree lists `apple,t6050-avd` and then `apple,t8142-avd`. The driver has no t6050 entry, so it binds through the t8142 variant | pinned 58/79 DTBs (`parity.py dt`); `summit/dart/lab/linux/drivers/media/platform/apple/avd/avd-drv.c` lines 809-829 and 896-899 (7.3.0 source snapshot) |
| The t8142 variant requests `apple/avd-fw-v5-t2.bin`. Unlike the T6040/T6041/T8132 variants, it has no `fw_name_fallback` | same file, lines 729-791 and 822 |
| The 58 and 79 `apple-avd.ko` modules declare the same firmware names and compatibles, and both are signed | `evidence/parity-all-*.json` (modules → apple-avd) |
| The file comes from the open-source (MIT) Cortex-M3 firmware `avd-fw`, packaged by alarm-aurora as `avd-fw`. `linux-aurora` depends on `avd-fw>=0.1.aurora4`. The kernels on this machine were unpacked from their packages rather than installed with pacman, so the dependency was never pulled in | `.PKGINFO` of linux-aurora 79; pacman local DB (`probe.py` reports `package avd-fw not installed`) |
| While unbound, AVD still holds power: its DART `2309020000.iommu` is the only bound DART with an active link to a single unbound consumer, and genpd shows `avd_sys` on | `summit/dart/README.md` (audit of 58) |
| On 79 only, `genpd_provider pmc-soc-vmax: sync_state() pending due to 2309080000.avd`. The new floor-soc-max "perf" domain (aurora-silicon/linux#5659) waits for AVD to bind | 79 trial journal (`parity.py journal`, known item) |

## The verified image (public, signed, not installed)

`evidence/avd-fw-provenance.json` holds the full record. Summary:

- Package `avd-fw-0.1.aurora4-3-aarch64.pkg.tar.xz`, sha256 `bb72a7f8…afcb9`. `gpgv` reports a Good
  signature from EDDSA key `A33623FB30665BEFAA0FFB6DE35EC749219B20F7` ("Aurora Silicon ALARM
  packages"), checked against the trial keyring in `summit/logs/trial79-HdlAwfhy/key.gpg`.
- Built 2026-12-13 from avd-fw commit `23240ad07345073ae6e12a0323a23418e0664fe2` with clang22/lld22
  22.1.8. The PKGBUILD's sha256 equals the `pkgbuild_sha256sum` in `.BUILDINFO`, and the source
  tarball matches the PKGBUILD's pin.
- `usr/lib/firmware/apple/avd-fw-v5-t2.bin`: 73,728 bytes, sha256
  `585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f`. All 8 images match the
  PKGBUILD's `check()` hash list. The bridge pins this digest (`bridge/expect.py`,
  `bridge/admission.py`), so admission refuses any other image.
- The package members were only hashed in memory. Nothing was extracted, installed or loaded.

## What upstream says about T6050

- avd-fw `docs/queue.md` at 23240ad, lines 52-66: v5-t2 is documented for **T6040/T6041** (code
  window 0x14000, SRAM at +0x94000). T6050 is not listed. Line 384: the T6040 VP pool row is
  "inferred from the T8132 pool, not measured on silicon".
  <https://github.com/aurora-silicon/avd-fw/blob/23240ad07345073ae6e12a0323a23418e0664fe2/docs/queue.md>
- The J716c AVD `reg` layout (code window 0x14000, SRAM at code+0x14000) is consistent with the
  tier 2 window. The driver's t8142 comment says the v5 tier 2 build reports 15 FIFOs and a
  4/4/1/3 VP pool. Capabilities: HEVC, H.264, VP9, AV1.
- aurora-silicon/linux#1322 (J714c, M5 Max): with avd-fw v5-t2 at 6062e851 the firmware boots
  (hw version 40020, queue ABI 2), and H.264 through libva-v4l2-request decodes bit-exact, about
  50 fps on 4K YouTube. That report is from a **different board** using the same compatible pair.
  <https://github.com/aurora-silicon/linux/issues/1322>
- aurora-silicon/linux#5659 (merged 2026-12-13): SoC rail floor for media engines on T6050. Reported
  8K AV1 at 84 fps on J714s, with framemd5 matching dav1d. This is the source of 79's `perf` domain.
  <https://github.com/aurora-silicon/linux/pull/5659>
- aurora-silicon/linux#3618 (closed): a J716c boot hang involving ave0 and pmgr4. It shows this
  board has had power-domain trouble in media bring-up, so the first AVD bind needs a slot with an
  owner present. <https://github.com/aurora-silicon/linux/issues/3618>
- avd-fw main is `47902511aa2f`; the only change after 23240ad is CODEOWNERS.
  <https://github.com/aurora-silicon/avd-fw>

## Options

| # | Option | Effort and risk | Reversible | Who |
|---|---|---|---|---|
| 1 | **Install the signed `avd-fw 0.1.aurora4-3`**, the package linux-aurora already depends on. AVD binds at the next boot on 58 or 79. Then run `live/run.py --slot T avd` | Needs sudo, which is the owner's call. First AVD bind on J716c (untested). Binding also lets 79's pmc-soc-vmax `sync_state` finish, which changes power-domain state; measure it with the root genpd summary from `summit/dart` | `pacman -R avd-fw` and reboot. If a boot hangs, add `module_blacklist=apple_avd` on the boot entry (a boot change, owner only) | owner + slot |
| 2 | Build avd-fw from source (23240ad) | The bytes reproduce only with LLVM 22. The local private toolchain is clang 23, which per the PKGBUILD changes image bytes, so the result would not match the pin. Needs a build slot | n/a | not recommended |
| 3 | Apple firmware backend (`avd-backend-apple.c`, Borage protocol) | Needs Apple's private AVD firmware from a macOS volume. **Excluded by policy** | n/a | excluded |
| 4 | Keep CPU decode: FFmpeg native/dav1d for H.264/HEVC/VP9/AV1 (today's state) | None. Costs CPU time and battery on 4K/8K material | n/a | default |
| 5 | ProRes material: the ProRes engine (qualified on 58; live suites `prores` and `prores-play` for 79) | Covered by this bridge | yes | slot |
| 6 | GPU Vulkan video | Belongs to the graphics worker, not assessed here | — | other worker |

Userspace after option 1:
- GStreamer `v4l2slh264dec`/`v4l2slh265dec`/`v4l2slvp9dec` (gst-plugins-bad-libs, installed) is what
  the live `avd` suite uses.
- VA-API needs `libva-v4l2-request-avd` (latest 1.3.r11-13, not installed).
- AV1 stays untested because the system FFmpeg has no AV1 encoder to make test streams.

## How the bridge treats AVD

- `probe.py` exits 0 with a `known` item while AVD is unbound and the firmware is absent. It treats
  these as **regressions**: firmware present but still unbound, AVD node missing, or compatible
  changed. A bound AVD is flagged as untested.
- `gate.py` admits `avd-decode` only when the file in /usr/lib/firmware has the pinned digest, the
  engine is registered, and a record from a 79 slot run (H.264/HEVC/VP9 bit-exact against FFmpeg,
  with completion interrupts observed) matches the module and firmware digests.
- `live/run.py --plan avd` shows the jobs and refuses while AVD is unbound.
