# Power use with an unbound video decoder

This is an offline kernel experiment for the 16-inch J716c. The working 7.3.0-1-58-ARCH kernel and its modules are unchanged. **No hardware power reduction has been demonstrated.** A DART is an Apple I/O memory management unit. Keeping it active can keep the surrounding hardware power domain on.

## The observation

The decoder at `2309080000.avd` had no bound driver. The optional AVD firmware was absent from the normal search path. Of 36 bound DARTs, only `2309020000.iommu` met the combination of a single unbound consumer with an active managed runtime link, automatic power control and an active supplier. The actual genpd snapshots put `avd_sys` in the on state. Other active suppliers serve devices with bound drivers. The two scaler domains in particular have separate constraints.

| Build 58 sample | Uptime in seconds | Supplier active in ms | Suspended in ms |
| --- | ---: | ---: | ---: |
| A | 37,680.717 | 37,680,598 | 0 |
| B | 37,911.585 | 37,911,474 | 0 |
| C | 46,078.217 | 46,078,105 | 0 |

Over 8,397.5 seconds from A to C the active counter advanced by 8,397,507 ms. The suspended counter did not move. The few milliseconds of skew are consistent with the files being read in sequence. There is no inference about the domain's electrical cost from the counter.

## How the candidate changes it

The [local patch](patches/0001-j716c-avd-runtime-link.patch) limits the change to a J716c board, the exact decoder and supplier compatible pairs and a non-ISP DART. It omits the initial `DL_FLAG_RPM_ACTIVE` vote. The managed link, runtime power management, probe ordering and supplier-unbind policy stay in place. The normal device core holds the supplier while it probes the decoder. The decoder gets runtime power before starting firmware. The optional ISP path is unchanged.

This follows [Aurora's existing ProRes handling](https://github.com/aurora-silicon/linux/commit/aaf52b9d101b7260916cfd6c71e892d7103d83c7) and [Linux device-link semantics](https://docs.kernel.org/driver-api/device_link.html). It is specific to the [build 58 source](https://github.com/aurora-silicon/linux/commit/84734bd09c79f298a478c7483a1ba611621d6964). Recheck the consumer and supplier before using it with a different source. The kernel tag `7.3.0-1-58-dart1-ARCH` isolates the module tree. The config delta is limited to the compiler patch release and local version. The experimental suspend watchdog is separate.

## Reproduce the checks

From `summit/dart`, use the ordinary account.

```sh
python3 -IB src/test_residency.py
python3 -IB src/residency.py evidence/stock-a.json evidence/stock-c.json
python3 -IB src/prepare.py
python3 -IB ../toolchain/driver.py verify
```

The test harness in [src/qpm](src/qpm) uses the actual extracted flag function, the Linux device core and synthetic devices in an arm64 QEMU guest. It reproduces the original active vote on missing firmware, tests failed and successful binding, exercises 32 cycles under load and checks removal. Run record and guest log contain 646 checks and zero errors. Use `python3 -IB src/qemu.py` on a cool machine with the private lab trees present to repeat this test. The guest does not emulate the physical DART, decoder firmware, PMGR or Apple reset behavior.

## What would qualify the change

After a separately supervised, recoverable trial, take two fresh readings on that boot at least five seconds apart, with no AVD driver bound. Keep the normal firmware path unchanged. Use different file names for each attempt. `--genpd` reads the debug power summary using a single noninteractive privileged cat. Omitting that option on both reads permits counter analysis only.

```sh
python3 -IB src/audit.py --genpd --out before.json
# After an idle interval on the same boot
python3 -IB src/audit.py --genpd --out after.json
python3 -IB src/residency.py --require-dart1 before.json after.json
```

The last command demands continuous supplier suspension in the sampled interval and two off-state samples of `avd_sys`. A successful result would still require a functional video test with legitimate matching firmware and a separate comparison of total power. Check logs for translation faults or timeouts. Repeated matched brightness, refresh rate, workload, initial temperature and recovery windows are required for a wattage comparison. See the [kernel recovery workflow](../ktrial/README.md) before considering a trial.

## Local build and recovery checks

A full Clang and Rust build completed in 845.7 seconds with eight build jobs, a recorded peak of 71.9 °C and no host module loads. This timing includes a change to build-process affinity and should not be used to compare schedulers. The build log and local provenance identify the toolchain, patch, base and config. The key in the private build tree is local. Keep that entire tree private. No private key is part of the install bundle.

The pinned source produces the exact same raw J716c DT as installed build 58. That raw tree lacks the second PCI port used for SD. For that exact upstream hash the packager runs v10's pinned transformation and checks the output against the existing v10 measurement. It rejects unknown trees missing the port and checks resolved references on both paths. [Regression cases](../ktrial/tests/test_board58.py) cover an unrecognized source, a changed reference, a short map and a modified reset pin.

The local package is `../kernel/bundles/eye58d`. [The read-only audit](../bootlab/linkproof.py) cross-checks all 2,005 signed module digests and the kernel image against the package. [Virtual boot results](../bootlab/README.md) include signature enforcement, fallback and a missing-root control. A virtual machine cannot confirm Apple DART behavior. Keep this build offline until physical recovery and storage safety have been established.

