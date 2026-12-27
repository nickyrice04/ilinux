# Checking the one-shot boot selection

This separate test covers the path from a synthetic EFI partition to bytes read by Aura. It needs neither a mounted ESP nor a firmware change. The hardware calls in the loader are connected to a read-only regular file and a volatile sector buffer inside a network-isolated sandbox. There is no hardware write path. The test never executes a Stage 2 image.

### What runs

The test compiles four complete, unmodified Rust modules from [Aura Stage 1 b19](https://github.com/aurora-silicon/aura/tree/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src). The same four source files and dependency lock match [Stage 2 b20](https://github.com/aurora-silicon/aura/tree/faaeed17ca249a81b1a377b64afef770c19c7b6b/rust/src). They implement GPT parsing, NVMe read windows, FAT file selection and [one-shot state handling](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/trial.rs). The [Aurora FatFS fork](https://github.com/aurora-silicon/fatfs/tree/7d505fbfa37a945af5549517f47c1d2e87a8333e) uses the same LFN, allocation and explicit FAT32 features. The harness uses an ordinary Linux process, Rust 1.100.1, the system allocator and a 4 KiB sector size. These checks establish behavioral compatibility with that source under those conditions. They do not reproduce a firmware binary or emulate hardware timing.

The [fixture](probe.py) builds a fresh FAT32 volume using the kernel lab's test writer, a backup GPT and a disposable partition in tmpfs. The partition ID in the image has to match the real loader config. It stays in the private fixture. The test checks every boot file against the plan, runs `fsck.fat -n`, and independently reads the written payload through the Python FAT reader. The host sees only the test image, the expected bytes and its private runtime. The [simulated NVMe boundary](host.rs) rejects a write to any other sector and rejects even a single extra byte changed within that sector.

The first stage calls upstream's [rust_load_image](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L211-L300). For the ordinary trial and its fallback, the test parses the returned Stage 2 configuration with ktrial and sends each referenced file through the Rust reader with trials disabled. The returned loader, compressed kernel, handoff tree and initramfs have to match byte for byte. A second and third simulated boot construct fresh filesystem state over the saved marker sector. Each report records the sequence, fault type, write and flush counts, and hashes of the exact inputs.

### Reproduction

Run as the local desktop account from the project directory. Use `prepare` to fetch the exact three dependency archives named by Aura's lock file. Only use `build` for a fresh workspace. An existing executable requires `verify`. The private tests share the project lock with benchmarks.

```sh
python3 -IB summit/bootlab/aura/test_probe.py
python3 -IB summit/bootlab/aura/build.py prepare
python3 -IB summit/bootlab/aura/build.py build
python3 -IB summit/bootlab/aura/build.py verify
nice -n 19 python3 -IB summit/bootlab/aura/probe.py eye58d --full
```

A read error can occur after a successful write and flush. Conversely a lost write can leave a trial armed even when the first selection returns to the default. Never infer a spent marker from which image booted. Read the actual state. The separate [VFAT rehearsal](../../ktrial/research/vfat-rehearsal.md) concerns how Linux prepares the marker before Aura sees it. The [virtual kernel boots](../README.md) exercise what happens after the handoff. The C boot flow, actual controller cache persistence, watchdog, GPIO, real device tree application, screen, secure boot and user session remain outside this harness.

### Results at 06:18 EST

**After any unexpected fallback, check the marker before restarting again.** A default boot can leave the trial armed. If so, follow the [kernel recovery guide](../../ktrial/README.md) to disarm it before trying a different boot. If the filesystem or either name may be cross-linked, preserve it for inspection before attempting a cleanup.

Each report contains 22 scenarios, three cold-controller selections per scenario and six payload reads through the compiled image loader. In the ordinary armed case the first selection returned the candidate, the durable marker changed to spent and the next two selections returned the default. All compares included exact bytes, sector destinations and the write, flush and verification counts. A valid write changed only the first six bytes of one sector.

| Plan at test time | Loader calls | Cases matching expectations |
|---|---:|---:|
| 58-dart1 guarded | 72 | 22/22 |
| 71 guarded | 72 | 22/22 |
| 71 plain | 72 | 22/22 |
| 79 guarded | 72 | 22/22 |
| 79 plain | 72 | 22/22 |

| Fault on first selection | First → second → third | Reason in the simulated controller |
|---|---|---|
| Write refused, write lost or flush failed | Default → trial → default | The durable sector still has the original bytes |
| Final read failed or returned the wrong bytes | Default → default → default | The simulated controller kept the spent bytes |
| A different marker value returned on recheck | Default → trial → default | The transient read prevented spending the still-armed marker |

Actual controller persistence after a failed operation is unknown. In particular, a failed flush could leave either version. This experiment verifies the branches for both outcomes. It cannot establish which one physical storage will preserve after a power cut.

The reports include a plan digest and file digests. Re-run after changing the planner, marker layout, payloads, stage selection, FAT layout or loader. The original five reports remain evidence for their original plans only.
## Markers on interrupted FAT32 writes

A marker that the recovery tool cannot read can still select a trial. [The loader](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/rust/src/chainload.rs#L121) reads the requested number of bytes. A one-cluster file can satisfy that read before the filesystem library ever needs the next FAT entry. A strict check walks the whole allocation chain and can reject that exact file.

I replayed the [VFAT lab](../../ktrial/research/vfat-rehearsal.md) traces on the original Aura modules. The first full run used 30 disks. It rebuilt 94 write prefixes, 111 marked boundaries and 679 reorder states, with identical block geometry in a synthetic GPT. The state count includes 532 cases for the flush probe with no marker. Each first start was followed by a second, with only the durable simulated sector retained.

| First marker | States | Including broken chains | First selection | Second selection |
|---|---:|---:|---|---|
| Absent | 609 | 0 | Configured | Configured |
| Empty | 4 | 0 | Configured | Configured |
| Spent | 174 | 8 | Configured | Configured |
| Armed | 97 | 25 | Trial | Configured |

The harness compared every loaded payload with independent expected bytes. All 1,768 calls passed. On **25 broken armed chains**, Stage 1 still read the marker, wrote the spent prefix, flushed it, checked it and loaded the trial. An unreadable marker in a strict filesystem check must never count as evidence of disarm. Check the entire chain and its ownership before an ESP write. A live writer reusing a free cluster could cause further damage. This experiment makes no assertion about controller behavior on real power loss or the reliability of booting an actual kernel on J716c.

Run `python3 -IB summit/bootlab/aura/test_cuts.py` for three small tests. The full replay is `python3 -IB summit/bootlab/aura/cuts.py`. Use `--scan` for marker classification without any loader calls. The suite runs at nice 19 with temporary sparse regular files in a private tmpfs directory, verifies pinned compressed source images, traces and selector, and records its own input versions. Existing evidence is retained.
