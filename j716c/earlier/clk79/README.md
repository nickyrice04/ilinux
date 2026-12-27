# J716c PCIe idle experiment on Linux 79

**Offline candidate only.** The release string `7.3.0-1-79-clk1-ARCH` identifies a local build. No command here changes the installed kernel, device tree, power policy or firmware. There is no measured saving on this laptop yet.

## Why try these four commits together

The three [USB-C display pipelines](../sleep/external/EXTERNAL.md) already go dark when idle. The signed 79 tree already includes the upstream change allowing AUSS to turn off. One remaining expense has a stronger measurement on the same model. The [J716c wiring report](https://github.com/aurora-silicon/linux/pull/6512) reports around 0.82–0.89 W less idle draw under the tested conditions. This includes the behavior of the PCIe links to the SD reader and wireless controller. The panel setting, connected devices, network traffic and firmware all matter. These numbers belong to that upstream experiment.

| Part | Reason to include it |
| --- | --- |
| [PCIe host and policy tests](https://github.com/aurora-silicon/linux/pull/6510) | Recognize a sleeping link as live, permit the low-power states on wired ports and keep N1 out of L1 during firmware startup. |
| [Centauri T6050](https://github.com/aurora-silicon/linux/pull/6511) | Permit L1 and its substates after the wireless firmware starts. |
| [J716c device tree](https://github.com/aurora-silicon/linux/pull/6512) | Select the two CLKREQ pins and mark the wired ports. |

Changing the device tree alone leaves the old drivers. Forcing ASPM system-wide would affect unrelated hardware and bypass the startup sequencing. The [radio power-save policy](../sleep/wlan/WLAN.md) is a separate mechanism. Keep it unchanged during the PCIe comparison.

Build 84 includes these changes and a much wider set of changes. A [hard reset report on a different T6050 board](https://github.com/aurora-silicon/linux/issues/7199) is reason to separate experiments. It does not establish the cause or predict J716c behavior. The 79 port still needs its own validation. A signed 79 reference boot comes first.

## What is in the patch

[The 79 base](https://github.com/aurora-silicon/linux/commit/eaa4888ea110be7d054c0d8c04de44b90971fc0d) and the four changes are identified in [the patch](patches/0001-T6050-J716c-adopt-CLKREQ-on-79.patch) and the per-file record. [sources.py](sources.py) checks file content against Git objects and [series.py](series.py) reconstructs the port. Two concurrent KUnit insertions needed a merge in the PCIe test file. Both sites retain all three tests in their original groups. All added and removed lines agree with the upstream changes. Reversing the patch recovers all ten 79 files. The generic ASPM implementation and the internal and exported PCI headers were identical between this base and the parent of 520e173f3.

The scripts compare against the local signed-package evidence for `7.3.0-1-79-ARCH`. They require the exact distribution archive digest, the reviewed patch and record digests, the original board blob and config hashes. A local module certificate identifies a particular build. It does not confer an upstream signature on this kernel.

## Completed build and recovery test

The native compile took 832.9 seconds with eight jobs and a peak reading of 73.262 °C. The build log includes existing compiler diagnostics in Bluetooth, NVMe, Apple audio and Rust sources. The changed source files built successfully. There is no evidence from this compile about physical link reliability.

* The image and provenance and file hashes identify the result. The module check covered all 2,009 in-tree modules. A second independent pass checked the retained files using only the public certificate. The private build tree and signing key were removed from RAM.
* The second verifier matched the release and the complete in-tree module set. The J716c board and boot handoff differ from signed 79 only in the seven intended CLKREQ changes. The configuration changes only the release name. The installed trial code deliberately refuses this board delta. There is no live plan for it.
* The virtual machine log and four-boot record show a 16 KiB ARM64 guest booting the new image and reaching PID 1 on a synthetic Btrfs root, with all five signed early modules loaded. Stock 58 then recovered. A second trial deliberately requested a missing subvolume and failed at that point, followed by a second stock recovery. The kernel image and early filesystem were rebuilt from the retained files for verification.

The VM emulates a generic ARM machine with virtual storage. It cannot test Apple's PCIe controller, firmware, laptop displays, docks or radio, measure battery life, or validate Aura on the physical boot partition. The controller and radio change is still experimental.

To verify the saved result without building again, run these from this directory.

```sh
python3 -IB receipt.py --repeat-signatures
python3 -IB guest.py --verify ../logs/clkboot-sjnlcehl/guest.json
```

## Reproduction

From this directory, the first two commands only exercise fixtures and saved source comparisons.

```sh
python3 -IB test_port.py
python3 -IB test_idle.py
```

The following sequence records the original build on this machine with the pinned toolchain, enough RAM and AC connected. Staging refuses to overwrite the existing qualification. Use the private directory printed by the first command as `work`. An interrupted download can use `tree.py --work "$work"`. Keep the scratch tree in the original private tmpfs location.

```sh
nice -n 19 python3 -IB tree.py
nice -n 18 python3 -IB build.py "$work" prepare --jobs 2
nice -n 18 python3 -IB build.py "$work" objects --jobs 2
nice -n 18 python3 -IB build.py "$work" compile --jobs 8
nice -n 18 python3 -IB build.py "$work" stage --jobs 6
```

The source and toolchain are read-only inside a network-isolated build. The compiler may write only to its private working directories. The guard checks AC status, the thermal service, temperature, power, memory and disk space. A failure is a stop. There is no retry that weakens those checks.

[build.py](build.py) runs the three upstream host tests, checks the release and configuration, builds the changed objects and then the image, DTBs and modules. [evidence.py](evidence.py) stages the modules inside RAM, checks their dependency index, ELF architecture, vermagic, signatures, embedded kernel config, module set and public certificate, and only then copies the verified files to `qualified/`. It refuses to replace prior evidence. The optional out-of-tree APFS driver is excluded. The private module signing key stays in scratch. Only the public certificate is retained. No installer is invoked.

## What would count as a win

Use the [kernel recovery checklist](../ktrial/README.md) before any hardware trial. Keep the working default intact. Start undocked with the SD slot empty and an independent recovery route. Compare stock 79 with the local build. Check stable startup, Wi-Fi association and re-association, Bluetooth, the SD reader using a spare read-only card, transfers and idle transitions. A dropped link, recovery loop, reset, new PCIe error or failed wake disqualifies the candidate. A separate supervised sleep test requires the [sleep diagnostics](../sleep/README.md). Do not suspend with a card mounted.

After at least five minutes of settled idle, [idle.py](idle.py) takes 121 readings over ten minutes on battery. Hold the display, keyboard light, refresh rate, Wi-Fi conditions, power profile, running software and room temperature constant. No attached USB device or SD card. Use a new filename for each arm on its own boot. The sampler never adjusts the settings, disables a screen lock or arranges a reboot.

```sh
python3 -IB idle.py check
python3 -IB idle.py sample A1.json
# Repeat on the candidate to B.json and on stock 79 again to A2.json.
python3 -IB idle.py compare A1.json B.json A2.json
```

Exit 3 from the check means the sampling conditions are unsuitable. The installed 58 can exercise the sampler but cannot stand in for a 79 control. For the primary measurement each interval uses the signed change in [charge counter](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/power/supply/macsmc-power.c#L697-L722) times the mean voltage. One µAh at one volt is 0.0036 J, following the [Linux power supply units](https://docs.kernel.org/power/power_supply_class.html). The code integrates battery power and system power separately. It checks for charging, suspend gaps, unstable counter direction, device changes, CPU and network activity, drift, thermal mismatches and disagreement between meters. Both controls must support the same direction on both battery measures by at least 100 mW. Otherwise it withholds the estimate. A usable three-run comparison is a screening result. Repeat with the order reversed for a close call.

The sampler records the kernel's advertised clock and L1 enable bits for the bound Centauri Wi-Fi, Bluetooth and SD reader drivers. It reads the cached [PCIe policy attributes](https://github.com/aurora-silicon/linux/blob/eaa4888ea110be7d054c0d8c04de44b90971fc0d/drivers/pci/pcie/aspm.c) without requesting PCI configuration reads. An absent attribute is recorded as `null`, distinct from an exposed bit set to zero. An enabled policy by itself cannot establish hardware residency.

The repeated outer kernel must have the same link policy throughout both runs. At least one endpoint must newly report L1 enabled on the candidate before the comparison can attribute a saving. The same command accepts candidate, stock, candidate as the reverse order. Positive differences always mean that the candidate drew less. The data excludes endpoint addresses and identifiers. Measurements from protocol version 1 lack this check and are excluded.
