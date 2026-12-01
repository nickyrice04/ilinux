# Matched J716c inline parser control

Run from the repository root with the retained ARM64 build VM and build inputs.

```sh
/usr/bin/python3 -I -B kernel/experiments/j716c-inline-offline/run.py j716c-inline-offline-review1
```

Choose an unused output name under `build/`. The runner pins and copies only the
Aura `9da61857` source archive, the `a59e709c` ARM64 Image and the retained
diagnostic initramfs into the VM's read-only input share. The VM runs without a
network adapter. The receipt is `job/out/result.json` in the chosen directory.

The runner reuses the 31AI harness on the current public source. Its local pin
overlay records three context files that changed (`main.c`, `kboot.c` and the
raw linker script). The compiled payload parser and profile, libfdt, gzip/CRC
code and pure Stage1 proxy-selection logic match the previous source pins.
The device tree is a synthetic 18-CPU parser fixture with no peripheral nodes.
Eight cases exercise acceptance of the propertyless board profile in both
profile branches, parser CRC and board refusals, preparation and entry errors,
a mitigations timeout and rejection of an initrd retained in inline input.
Success requires byte-exact copies of the actual Image and initramfs in the
mock heap and selection of the prepared payload with neither CDC nor KIS.

The C mock uses the ordinary inline parser branch. Firmware, CPU setup, NVMe,
runtime DT updates and kernel entry are mocked. The runner produces
no Mach-O, firmware installer or native boot package. It does not execute the
production Stage1 binary or exercise hardware transport, CPU startup or boot
admission.
