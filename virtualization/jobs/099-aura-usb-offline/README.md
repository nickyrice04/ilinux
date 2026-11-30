# Job 099 — Aura USB and RAM chainload offline tests

Run pinned Aura `9da61857f9d9` CDC, proxy, chainload and startup tests in
the existing ARM64 Linux build VM. The input manifest pins the retained source
archive, built Stage1 and Stage2 bytes, and pure Python test dependencies. Public
test wheels come from [PyPI](https://pypi.org/). The guest imports them from its
read-only input share without installing packages.

```sh
python3 -I -B virtualization/jobs/099-aura-usb-offline/run-host.py 1
```

Use a fresh run number. The runner expects Job 097's existing Aura source and
local build under the ignored `build/` directory. Place the exact wheel filenames
from `inputs.sha256` into `build/j716c-aura-transport-inputs/`. The guest records
hash verification, grouped tests, JUnit and exit status under
`build/j716c-aura-offline-vN/job/out/`.

The VM has no network or physical USB attached. Test fixtures exercise CDC
command encoding, bounded state transitions, carrier ownership, re-enumeration,
changed identity refusal, RAM image lifetime and relocation. The ARM64
relocation instruction test runs in Linux userspace. One chainload memory map
fixture models a T8140 observation. The two added cases use the real Stage1
and Stage2 version-marker bytes, backed by matching local ELF and raw files,
with mock carrier readback. A changed marker is refused.

These tests cover software components and file-backed identity. Physical J716c
USB enumeration from M1, actual RAM data transfer, EL2 entry, the runtime
device tree and Linux switching to its own control channel remain native tests.
