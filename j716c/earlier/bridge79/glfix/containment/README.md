# Containment for the private GL build and tests · 21 December 2026

**Integrated in the project only.** All real windows remain suspended. No scope, GPU, toolchain or app was started during integration. The [staged delta](glfix-containment.patch) now records the changes to six tools and the project tests against the 14:42 files. It is already applied. [The session wrapper](contain.py) also includes the [CMake path correction](pathcheck/README.md).

The session refuses cleanup of its mount point. An outer lock serializes admission and a second lock in the worker serializes active jobs even if the outside caller disappears. The parent and all persistent evidence stay in the project. The worker refuses to start, continue or report completion if a [cgroup v2 counter](https://docs.kernel.org/admin-guide/cgroup-v2.html) shows that the fresh scope reached its memory or task limit. The foreground scope uses [systemd-run](https://man7.org/linux/man-pages/man1/systemd-run.1.html). The actual host behavior still needs a supervised trial.

## Failure modes reproduced with the previous guard

- Low memory, lost AC, an unreadable temperature or a closed window pauses a job with its memory held. One long pause lasts until the step timeout, which is up to 90 minutes for a build.
- Each resume adds the paused time back, so repeated pauses extend the timeout without limit. Only the slot end stops that job.
- A job is started before its first check. In shim mode, a guard stop does not end the campaign.
- Scratch is in the shared `/run/user` tmpfs and outlives the job. Nothing caps memory, tasks or logs.

## Session limits

| | light | build | shim |
| --- | --- | --- | --- |
| Steps | export, preflight | export, both drivers, inventory, piglit | routing, glmatrix, piglit on the shim |
| Memory, no swap | 4 GiB | 12 GiB | 4 GiB |
| Tasks | 128 | 256 | 256 |
| Scratch, inside the memory limit | 2 GiB | 6 GiB | 64 MiB |
| Time, never past the window | 7 min | 40 min | 15 min |

- **Ending.** Running out of memory kills the whole session. Its processes share a PID namespace, so none survive it, and the scratch disappears too. `MemoryHigh` is off because throttling without swap could stall a session instead of ending it.
- **Output.** Each guarded job keeps 16 MiB of log, then stops. Any single file is limited to 1 GiB. Only `evidence/` and `out/` are writable on disk.
- **Start.** A session needs a granted window with enough time left, AC, a die below 80 °C, its full memory limit plus 8 GiB available and 4 GiB of free disk. Only one can run.
- **Failure.** The first failed step ends the session. Low memory, lost AC, unreadable sensors or a closed window stop a job at once.
- **Heat.** Builds still pause at 80 °C until 70 °C, now for at most 120 seconds per step and inside its timeout. GPU temperature limits, slot checks and the shared lock are unchanged.

## Offline verification

Run from this folder with the project and pinned evidence available.

```sh
for file in replay.py pathcheck/test_paths.py test_completion.py test_records.py
do
  env MALLOC_ARENA_MAX=1 nice -n 19 prlimit --as=134217728 --cpu=12 --core=0 --fsize=1048576 -- python3 -IB "$file" || break
done
```

* [Project replay](replay.py) passed 39 tests on each version, including both file pins. Use `--original` to check the earlier version. Two intentional pin changes failed on each version. The simulated time, waits and signals run under an audit hook.
* [Path checks](pathcheck/test_paths.py) passed eight tests, including the previous hidden CMake path. The seven scope, window and admission checks are included in that count.
* [Completion checks](test_completion.py) passed 12 tests with simulated pressure, stopped jobs, a held worker lock and late completion. No job was started.
* [Evidence checks](test_records.py) passed ten tests. They replayed both archived 37-scene sets with their corrected rows. The tests supplied the private version tag in memory, then removed it in a negative case. They caught the earlier false pass on the buffer clear, missing scenes, duplicated results, timeouts and inconsistent exit codes. A complete driver failure remains valid evidence of a bug. A session completing all its tests does not qualify a driver.

`test_contain.py` additionally includes child process exercises. Twelve tests passed before integration. No process exercises ran during integration. Refer to the [updated checkpoint](../CHECKPOINT.md) for a future attended session.

## Not established

- **Real enforcement.** The scope, the kernel limits and the build sandbox nested inside this one have never run. Overlay mounts in a nested sandbox are the main risk. Make `light` the first supervised run, since its preflight uses that sandbox.
- **Sizes.** They come from the checkpoint's estimates. A limit that is too low ends the session and loses its scratch.
- **GPU and network.** There is no session for either, so GPU launches and `piglit.py fetch` refuse after the patch. Each needs its own review.
- **Disk.** Free space is checked once at the start. There is no quota on `evidence/` and `out/`.
- **Small helpers.** Tools such as `git`, `readelf` and the dependency probe do not use the job guard. Only the session limits cover them.
