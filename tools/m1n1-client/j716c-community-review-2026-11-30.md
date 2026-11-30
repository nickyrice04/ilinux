# M1 offline review of J716c community updates

November 30, 2026. Start with the iLinux 31AY build at `5f416a0` and its
[offline review instructions](attempt31ay-instructions.md). GitHub `main` had
no M1 31AY review at intake. If a local review already exists, reuse its
results. Otherwise check the 63 source hashes, the retained AX pins and the
99 lightweight tests in the original handoff. Check artifact bytes when the
matching files are already available. Keep native checks marked **NOT RUN**.

Review public source, release metadata and already-held project files on M1.
This handoff is an offline review. Keep both Macs in their current boot sessions
and leave firmware, boot policy, Startup Disk, storage and installed images intact.
The review requires neither new image downloads nor a full VM rebuild.

## Changes relevant to our board

- **Omarchy M5 Release 11** ships the J714s 14-inch M5 Pro image. The maintainers
  corrected the earlier desktop acceleration report: release 10 used software
  rendering. Mesa `e705eca833f` produced hardware rendering in their J714s
  tests, and a separate J714c 14-inch Max owner demonstrated G17C with it.
  Reuse the package integration and require actual EGL, Vulkan and compositor
  renderer checks. J716c is the 16-inch Max and needs its own profile.
  [Release 11](https://github.com/betizzel/omarchy-m5/releases/tag/omarchy-j714s-11),
  [renderer correction](https://github.com/betizzel/omarchy-m5/blob/581094621dff10d467f5bb9f6f4423c38cba6e6d/docs/work/release-11.md),
  [J714c hardware report](https://github.com/betizzel/omarchy-m5/issues/36).
- **Aurora's separate installer** admits `apple,j716c` experimentally with the
  27.2 / `26B123` stub. Alpha 27 is published and the Arch Minimal Testing
  catalog includes this board. The Arch delivery record lists physical
  qualification as pending. Source admission and image publication provide an
  installer reference for our review. Cameron's 31AY baseline uses 27.2.1 /
  `26B131` and its own GPU/DCP identity checks. Track those two firmware builds
  separately, including the system firmware and paired Recovery requirements.
  [Model admission](https://github.com/aurora-silicon/aurora-installer/pull/147),
  [Alpha 27](https://github.com/aurora-silicon/aurora-installer/releases/tag/v0.1.0-alpha.27),
  [Arch catalog](https://github.com/aurora-silicon/aurora-distributions/blob/29356ccc0c188a31f688ceed8e27b5f430ebb4b5/site/installer/Profiles/arch-minimal/catalog.json),
  [delivery record](https://github.com/aurora-silicon/aurora-distributions/blob/29356ccc0c188a31f688ceed8e27b5f430ebb4b5/site/installer/Profiles/arch-minimal/delivery.json).
  The merged N1 provisioning work also gives us a recipe to review for sourcing
  matching radio firmware from the selected restore image. [N1 firmware PR](https://github.com/aurora-silicon/aurora-installer/pull/261).
- **Kernel boot regression fixed on J716c.** Linux #3662 restores the second
  die-0 device-tree MMIO window used by enabled media devices. The author
  reproduced a logo stall on the newer affected tree and a desktop boot with
  the fix. The fix is merged and its mapping appears in Erik's `ewb417` DT.
  If evaluating a newer kernel, check the equivalent mapping on its actual
  built DTB. Apply this diagnosis only to trees with the affected media nodes.
  [Kernel fix and hardware evidence](https://github.com/aurora-silicon/linux/pull/3662),
  [ewb417 J716c DT](https://github.com/aurora-silicon/linux/blob/2c314954d20ff579be8b952ed9a3a7b522f31c5b/arch/arm64/boot/dts/apple/t6050-j716c.dts#L63).
- **Loader choice can affect memory performance.** Merged Aura #549 restores
  the T6050 memory-controller handoff in ESP Stage2 builds. On the newer
  stock DTB with a disabled MCC node, a direct Stage1 path leaves the system
  level cache disabled. Check the resulting MCC state for the proposed boot
  route and treat it as a variable in the memory performance comparison.
  [Aura #549](https://github.com/aurora-silicon/aura/pull/549).
- **Suspend and GPU follow-ups have board-specific evidence.** Merged Aura
  #585 and open Linux #3663 address the same J716c deep-sleep reset at different
  points in the handoff. A controlled J716c run resumed the panel, Wi-Fi and
  desktop. Bluetooth still reported a resume error in the kernel trial.
  An earlier revision of the G17 submission change in Linux #3306 also has
  exact-board Vulkan, graphics and stress-test evidence in a combined tree.
  Keep these pins and test conditions separate from the first boot baseline.
  [Aura sleep fix](https://github.com/aurora-silicon/aura/pull/585),
  [kernel sleep follow-up](https://github.com/aurora-silicon/linux/pull/3663),
  [GPU report](https://github.com/aurora-silicon/linux/pull/3306).

## What to return

1. Make one compatibility table for **31AY**, **Erik's daily trees**, and the
   **Aurora Arch Testing installer reference**. The observed daily heads are
   [Linux `2c314954`](https://github.com/aurora-silicon/linux/commit/2c314954d20ff579be8b952ed9a3a7b522f31c5b),
   [Aura `93f959e4`](https://github.com/aurora-silicon/aura/commit/93f959e4d40197c6df208049a7dc5ef9d099ceef), and
   [Mesa `98cb6295`](https://github.com/aurora-silicon/mesa/commit/98cb62952c232615ca0ef1d8c4ccb6400497e012).
   Treat those as individually observed heads. Find a hardware report or
   build record that explicitly ties together the kernel, config and DTB,
   Stage1/Stage2, Mesa packages, and Apple firmware build and loader version.
   Mark any missing field unknown. Our existing pinned baseline remains
   Cameron's documented 27.2.1 stack while this comparison is open.
2. Check the Arch Testing catalog's J716c entry against release metadata and
   any published physical first-boot report. Identify which packaging and
   firmware provisioning can be reused for a RAM-root test in the current
   Lab, and which rely on a separate ESP or installed root. Track the #3662
   MMIO fix and #549 cache handoff for any proposed newer candidate. Compare
   the current builds and the community's tests before recommending new pins.
3. Give one recommendation for the next build and list its missing inputs.
   A credible recommendation identifies the firmware and boot transport,
   a fallback to Macintosh HD, and checks for 18 online cores, hardware
   rendering, keyboard and N1 Wi-Fi. Performance and battery comparisons come
   after that first acceptance run. Record the 31AY review results or missing
   inputs with the recommendation in iLinux. The user will forward this
   handoff to M1.
