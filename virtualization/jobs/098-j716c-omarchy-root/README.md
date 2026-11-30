# Job 098 — J716c Omarchy RAM root

Use the J716c kernel, module archive and release-matched Aurora graphics
packages with the project's existing Attempt 27 Omarchy userspace. The
assembly VM has no network, mounts all three input shares read-only, and unpacks
the root in tmpfs. The boot test uses the exact assembled archive plus a test
unit and the exact matched kernel. Virtualization.framework supplies the guest
device tree. The smoke VM has no disks, host shares or network.

## Inputs

The SHA-256 manifest uses the paths as presented inside the assembly VM.
`run-host.py` maps the private retained Attempt 27 archive and Job 096 kernel
outputs to those paths.

Put the separately downloaded package files and their detached signatures in
`build/j716c-31az-inputs/`:

- Exact Mesa and Vulkan packages from [Aurora ALARM testing-20261110.9](https://github.com/aurora-silicon/alarm-aurora/releases/tag/testing-20261110.9).
- Vulkan loader, Vulkan Mesa implicit layers, and Hyprland from the
  [Arch Linux ARM extra repository](https://ca.us.mirror.archlinuxarm.org/aarch64/extra/).
- Aquamarine and Hyprgraphics in the `desktop-deps/` subdirectory. The exact
  filenames and hashes are in `artifacts.sha256`. The package sources are the
  [Arch Linux ARM Aquamarine archive](https://pkgmirror.sametimetomorrow.net/aarch64/packages/a/aquamarine/)
  and the [Arch Linux ARM extra repository](https://ca.us.mirror.archlinuxarm.org/aarch64/extra/).
- [Aurora's public packaging key](https://github.com/aurora-silicon/alarm-aurora/blob/3a17298c9d6f49be16d8f492beb35eaeb4b06ad9/keys/aurora-alarm.asc).

The guest checks the pinned hashes, applicable signer fingerprints and ALPM
package signatures. The signed stock-Mesa replacement is limited to the root
being assembled. The first ALPM transaction must remove exactly one package,
stock Mesa. A separate transaction selects whether the compositor and its
dependencies can be upgraded together. Check its receipt for the actual
installed versions. The root retains its previous compositor when ALPM refuses
this transaction. The built-in package freeze is then tested by trying to
reinstall the Vulkan loader on the virtual board. The hook must refuse and the
installed loader hash must match the pre-transaction digest.

Run from the iLinux repository with the existing project VM and retained
input artifacts:

```sh
python3 -I -B virtualization/jobs/098-j716c-omarchy-root/run-host.py j716c-31az-local
python3 -I -B virtualization/jobs/098-j716c-omarchy-root/vm-test.py j716c-31az-local
```

The private archive, digest receipt and assembly logs land under
`build/j716c-31az-local/job/out/`. VM logs stay in their own `vm-smoke-*` subdirectory.
The archive is a test artifact. Hardware qualification, the device tree for this
unit, the transfer path and rollback are covered by the native boot plan. Keep
built images and raw logs in the ignored workspace. The smoke return code covers
the base VM boot, module resolution, compositor executable and Lua syntax,
and graphics library initialization. The three compositor config-only exit
codes appear in the console log. A normal on-screen session needs its own test.
