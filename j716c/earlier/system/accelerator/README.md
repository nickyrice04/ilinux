# Neural Engine kernel interface on the J716c, builds 58 to main

**Build 58 already has everything one addition program needs. No upgrade is required for that test.**
A newer kernel is needed only for buffers shared between programs, more than four buffers or one output,
extra buffer banks and timeline fences. No packaged build yet fixes the H17 fault described below.

Nothing here opened a device or changed the system. The engine has never run a program on this J716c
in any evidence I found. Results come from saved source, packaged module files, earlier saved logs and public reports.
This page recommends no install.

## Limits

`anelimits.py` reads these from the source each build was made from. The full table
gives file and line for every value. Files are under `sources/builds/BUILD/drivers/accel/ane/`.

| | 58 (running) | 79 (signed, tried once) | 84 (held) | main `cc3900747a65` |
|---|---|---|---|---|
| Driver version | 3.2 | 3.4 | 3.4 | 3.4 |
| Buffers per program, of which outputs | 4, exactly 1 | 16, up to 15 | 16, up to 15 | 16, up to 15 |
| Loaded programs, whole device | 160 | 160 | 160 | 160 |
| Device address space, shared by all | 4 GiB | 4 GiB | 4 GiB | 4 GiB |
| Program file, mapped memory per program | 257 MiB, 512 MiB | same | same | same |
| Requests in flight | 2, from different programs | same | same | same |
| Buffer banks per program | 1 | 8 | 8 | 8 |
| CPU mapping while the engine is off | waits for it to start | `-EAGAIN`, retry | `-EAGAIN`, retry | `-EAGAIN`, retry |
| Share the driver's buffers as dma-bufs | export only | export only | export, allocate and bind | export, allocate and bind |
| Bind a dma-buf from the GPU or another driver | no | no | refused, `-EINVAL` | refused, `-EINVAL` |
| Fences | sync_file in and out | plus timeline, ordered per bank | same as 79 | same as 79 |
| Capability flags | none | none | external buffers, no replay copy | same as 84 |
| T6050 firmware accepted | 27.0, 27.2 | plus 27.3 beta `26C5035r` | same as 79 | same as 79 |
| Reuses freed memory for different code | yes | yes | yes | yes |

The twelve driver files behind this table are identical in builds 71 to 79, and again in 80, 82 to 90, 7.4.0-1 and main.
I did not find build 88. The ioctl numbers, version and queue depth in the packaged 58, 71, 79 and 84 modules
match their source. The packaged 58 files have the hashes recorded in the
J716c preflight.

### How build 58 behaves

- **Handoff:** LOAD starts the firmware *before* it checks the program file (`ane_h16_accel.c`, `ane_h16_load_admit()`).
  Even a bad file boots the engine, so check it offline first. Each open file holds one program. A second LOAD there gets `-EBUSY`.
- **Residency:** a program stays loaded until its file closes. After 2 s idle the engine powers off, and the next request
  reloads open programs. Buffers that are mapped or exported keep their contents. Others are reset.
- **Concurrency:** one program never overlaps itself. Fenced jobs run one at a time across the whole device. A later job can
  overtake one that is still waiting for its input fence, so chain the fences.
- **Mapped buffers:** inputs are read-write and outputs read-only, in 16 KiB pages. T6050 is marked `dma-coherent`, so the CPU
  needs no cache flushes. No build attaches fences to its dma-bufs, so another device must be given the sync_file explicitly.
- **Cleanup:** closing unloads the program, and mapped pages survive until they are unmapped. A firmware reply that takes more than 3 s
  restarts the engine. After five restarts in 60 s it stays off until the next system sleep. Sleep is on hold here, so that means a reboot.

## Do the UAPI comments match?

The structure layouts and ioctl numbers match. Several comments do not, and none of these was corrected in main:

| `ane_accel.h` says | Line in 58 | What the driver does |
|---|---|---|
| The node exists only after a staged opt-in | 25 | It appears at probe, and firmware starts on the first request. The saved J716c log shows this. |
| On H16, a second program gets `-EBUSY` | 321 | H15 and later switch programs within one firmware boot |
| Any number of programs | 321 | 160, or fewer if the 4 GiB fills |
| H16 is T6041 and H17 is T8140 | 24 | T6050 and others are supported too |
| In-place outputs are "not poisoned first" | 359 | Copied outputs are not poisoned either. A stale result looks valid, so change the inputs every run. |
| A fenced submit returns immediately | 431 | A blocking submit first waits for a powered-off engine to start |

The 79, 84 and main comment that mapping never waits is correct. Build 58 says nothing about it and does wait.

## What one addition program can test on 58

It must be an H17 program (subtype 9) with two inputs and one output. Use the existing [owner-run kit](../../ane/qualify/README.md)
for the first two rows. The kernel's own test scripts cover only copied buffers, so the other rows need a small client that does not exist yet.

| Step, in this order | Shows | Pass |
|---|---|---|
| Load, run once with copied buffers | First firmware start, handoff | Exact sum, job count +1, clean log |
| 20 runs with different inputs each time | Repeatability, stale output | Every sum exact |
| Map the buffers, run in place | CPU sharing without copies | Exact sums. Writing to the output mapping is refused. |
| Export a buffer and map the dma-buf | Export and access rights | Same bytes. A writable output export gets `-EACCES`. |
| Fenced runs, each waiting on the last | Fence in, out and errors | Results in order, no fence left pending |
| Load the same program in a second file | Two requests in flight | Both sets of sums exact |
| Leave idle until the log says `parked`, run again | Power-off and reload | Exact sum, mapped input unchanged |
| Close while still mapped, then unmap | Memory lifetime | Mapping stays readable, clean log |

Keep the file open through the whole session. If it must be closed, wait for the `parked` line before loading again.

One addition cannot test more than four buffers, several outputs, banks, timelines, buffers shared between programs or switching between
different programs. It also says nothing about speed on real workloads.

## The H17 fault when programs change

[Linux PR 7437](https://github.com/aurora-silicon/linux/pull/7437) is open and unmerged. On a J714c with the same chip, 8 to 10 of every 57 loads
timed out when different programs were loaded in turn. Its author traced this to new code landing at an address the firmware had already read.
Builds 58 through main contain the same reuse code. I have not seen it happen on a J716c.

I compared ways to avoid it with `reuse_model.py`. These are **modelled counts, not hardware measurements**. "Exposed" means
code moved onto such an address. Real failures were much rarer than exposed loads.

| Method | 57 programs, twice: exposed loads | Added wait |
|---|---|---|
| Load for each use, build 58 | 91 of 114 | none |
| Candidate: wait 2.6 s for power-off before each load | 0 of 114 | 294 s |
| **Better: load once and keep the file open** | 0 of 57 | none |
| PR 7437 driver | 0 of 114 | none |

Keeping programs loaded works on 58 with no kernel change, up to 160 programs or 4 GiB. It is undone by closing the file.
The PR's author measured about 18 ms to load, run and close a small program on Fedora 7.3.0-80, so staying loaded should also save most of that.
It does not protect against another program: any local user can open this device.

**Possible new case, from the model only:** mapped buffers return to the free pool later than the rest. If an addition program's
code and inputs are both 16 KiB, closing and reloading that *same* program can also move its code: 19 of 20 loads were exposed.
At the kernel addition fixture's sizes there were none, though 2 of 20 put code where an input had been. This is why the test above keeps the file open.

## Which builds could provide more

| Build | Adds | What stands in the way |
|---|---|---|
| 58 | Nothing further | None for the addition test |
| 71, 79 | More buffers, banks, timelines | No shared buffers. 79 booted here once under supervision, but its engine was not tested. |
| 80 | Shared buffers | Inside the unresolved range for [resets on another T6050](https://github.com/aurora-silicon/linux/issues/7199): 23 commits after the last good one, 321 before the first bad. Not tried here. |
| 82, 83 | Same as 80 | The first commit reported bad |
| 84 | Same as 80 | On hold for that issue, still open on December 22 |
| 85 to 90, 7.4.0-1 | Same as 80 | No confirmed fix for the issue. Not assessed for this laptop. |
| PR 7437 | Fixes program switching | Unmerged, and in no package I found |

- **A newer driver cannot be added to 58.** Each module is tied to its exact kernel, and forced loading is disabled.
- **The signed packages carry signed modules.** I confirmed that a signature is attached, but did not verify it.
- **Fedora uses different numbers.** Fedora 7.3.0-78 is Arch 82/83, not Arch 78. Fedora 7.3.0-79 is Arch 84.

## Public reports

| Report | Board and kernel | What it changes |
|---|---|---|
| [vane 215](https://github.com/aurora-silicon/vane/pull/215) | J714c, T6050, Fedora 7.3.0-78 (`9e644d8c8d06`) | Shared buffers are reported on another M5 Max |
| [vane 216](https://github.com/aurora-silicon/vane/pull/216) | J775c Mac Studio, 7.3.0 built from `924a852b9434` | Same interface. The program and buffer code is identical to 84. |

Neither used a J716c. They do replace the older note in `summit/ane/README.md` that no T6050 had public engine results.

## Compared with macOS

- **Same firmware:** the 27.2 firmware on this laptop matches the [macOS 27.2 reference](../../mac-reference/README.md) and build 58's accepted version.
  A macOS update that installs 27.3 firmware would leave the engine off on 58. Builds from 71 accept one 27.3 beta version.
- **Different sharing:** Apple documents a [Core ML buffer that shares a pixel buffer's surface](https://developer.apple.com/documentation/coreml/mlmultiarray/init(pixelbuffer:shape:))
  to avoid copies. Linux can share only buffers this driver allocated.
- **No timing comparison:** I have no matched macOS measurement.

## Confidence

The percentages are my judgement, not a statistic.

| Claim | Confidence | Why |
|---|---|---|
| Version, ioctl numbers and depth of 58, 71, 79 and 84 | 99% | Source and packaged modules agree |
| Other limits in the table | 97% | Read from source. Key rules were tested on edited copies. |
| UAPI comment mismatches | 95% | Comment and code compared. One is also in the saved log. |
| 58 can run a correct addition here | 85% | [A J704 did, from the same source and firmware](../../ane/README.md). Never tried on this board. |
| Shared buffers work on a J716c with 80 or later | 75% | Two other T6050 boards report support and ran programs |
| 58 has the program-switching fault | 85% | Same code and chip, not reproduced |
| Reloading one mapped 16 KiB program can trigger it | 30% | Model only |

## What worked, failed and remains

**Worked:** 22 of 22 offline tests pass. They include edited sources, a fake module and refusal of device files.
Ioctl numbers also match an earlier gcc measurement.

**Failed or corrected:** the first module reader missed strings stored in `.rodata`. One model test failed because its workload never
overflowed the memory pool, so I replaced the workload with one shaped like the PR's test. Both now pass. My two source download scripts ran at low priority but without the
CPU pinning and memory limits. All tests and final reports used the full limits, and a few short file inspections did not.

**Needs a person at the laptop:** every row of the addition table, starting with the first firmware start. After that, GPU use of an exported buffer,
recovery after a hang, and program switching if PR 7437 lands. None of these engine steps has been run on this board.

## Run it

```sh
cd summit/system/accelerator
W="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$W python3 -I -B anelimits.py table --labels 58,79,84,main
$W python3 -I -B anelimits.py modules 58=/usr/lib/modules/7.3.0-1-58-ARCH/kernel/drivers/accel/ane
$W python3 -I -B reuse_model.py
$W python3 -I -B test_accelerator.py
```

Commits, sources and hashes are in `sources/builds/manifest.json`. `evidence/limits.json` holds every result with its line.
To undo this work, delete this directory. Nothing outside it depends on it.
