# Reset-surviving trace for J716c sleep tests

The December 16 device-stage failure left no evidence. The console was
suspended, `panic=0` was set, journald was frozen, and the forced restart
dropped everything that had not reached the disk. This is the approach
prepared for the next supervised attempt. Every part works on the unmodified
build 58, except the WD2 net (`WDNET.md`), which needs the opt-in patch.

## Layers

| layer | what it keeps | needs |
|---|---|---|
| `kmod/eyepmwd` flight recorder | one 128-byte checksummed entry per PM callback (device, driver, phase, verb, PID, CPU, start/end time), rewritten in place when the callback returns; phase markers; notes; watchdog reports | `reserve_mem=2M:16K:eyepmwd`, `insmod eyepmwd.ko region=eyepmwd` |
| persistent trace instance | `power:suspend_resume`, `power:device_pm_callback_start/end` and `printk:console`. The last keeps kernel messages even while consoles are suspended. | `reserve_mem=4M:16K:eyetrace trace_instance=eyepm^traceoff@eyetrace trace_instance=eyeprev=eyepm`; enable the four events in `instances/eyepm`, then `tracing_on` |
| ramoops (pstore) | oops/panic dumps (and console/pmsg with the `pm-diag.config` options) | `reserve_mem=1M:16K:eyeoops`, `insmod ramoops.ko mem_name=eyeoops ...` |
| eyepmwd watchdog | a report (stuck callback, its stack, blocked tasks) after `warn_ms`/`fatal_ms`, and a stall report when no PM event comes for `stall_ms`. Its timers are per CPU, so one CPU spinning with interrupts masked cannot silence it. | the module; `panic_on_fatal=1` only if a panic-reboot is wanted |
| opt-in WD2 net | a hardware cold reset N s after `.begin` if `.end` never comes | patched kernel, `apple_sleep.s2idle_wdt_secs=N` |

Every layer except the WD2 net needs DRAM to survive the reset. QEMU keeps RAM
across a warm reset and loses it across a cold restart, and the tests below
cover both. **On J716c, whether RAM survives a watchdog reboot is unknown.** So
the first supervised step is a retention check with no PM involved
(`tools/eyepm.py plan`, step 2). A power-button restart cuts power and is
expected to lose RAM.

## After the reset

```
sudo python3 -I tools/eyepm.py collect /root/pm-$(date +%s)   # copies, reads only
python3 -I tools/eyepm.py report /root/pm-...                 # decodes
python3 -I tools/pmrec.py  /root/pm-.../recorder.bin          # full recorder view
python3 -I tools/pmtrace.py /root/pm-.../trace.txt            # phases, open callbacks, console tail
python3 -I tools/pmtrace.py --sleepgraph sg.txt trace.txt     # for pm-graph's sleepgraph timeline
```

A callback with a start and no end is the hang candidate. A valid record with
nothing open, together with an open `dpm_*` phase, means a stall between
callbacks, for example a probe wait.

## Tests

* `results/qemu/run-0207`: 8/8 PASS on an arm64 QEMU TCG virt guest running
  the build 58 sources (`bench/qbench.py`). The scenarios:
  * **baseline**: no fault. The next boot's record is valid with nothing open.
  * **hang-suspend-panic**: D-state hang in `.suspend`. eyepmwd panics after
    6 s, and the recorder, ramoops dmesg and trace instance all name
    `pmhang.1`.
  * **hang-resume-warm**: hang in `.resume` and a warm reset. The open resume
    callback is recorded.
  * **hang-cold**: the same hang, then a cold restart. The next boot reports
    zero-filled memory and invents no record.
  * **spin-irqsoff-panic**: a CPU spins with interrupts masked. The other CPU
    still reports and panics.
  * **oops-async-panic**: an async `.suspend` oopses with `panic_on_oops=0`,
    as on J716c. The watchdog reports the dead worker.
  * **stall-probe**: a never-ending async probe blocks `dpm_prepare`. The
    stall check fires with no callback in flight.
  * **retention-reboot**: no PM at all; a note survives a reboot. This is the
    proposed J716c first step.
* `results/qemu/wdnet-0300`: 5/5 PASS for the WD2 net (`WDNET.md`).
* `tests/pmtools/test_pmtools.py`: 11 tests that decode every fixture above
  plus synthetic zero, garbage, short, empty, open and closed inputs.
* `tests/pmtools/test_eyepm.py`: 11 tests. They cover:
  * check readiness against a fake `/proc` and `/sys`, with exit 0 when
    ready, 1 when not and 2 on a usage error;
  * `collect` into a 0700 directory;
  * `report` naming the open callback;
  * no false culprit on the clean baseline.

```
cd summit/sleep
python3 -I -B tests/pmtools/test_pmtools.py
python3 -I -B tests/pmtools/test_eyepm.py
```

## Limits

* Untested on J716c hardware:
  * WC mapping of the reserved region;
  * retention across WD2 or a reboot;
  * the persistent trace instance surviving.
* The DART, NVMe and DCP firmware can lose state across a cold reset. Only RAM
  content matters here.
* `printk:console` in the trace instance records messages, but with
  `console_suspend` the console drivers do not print them anywhere visible.
* The recorder sees PM callbacks, not what a callback waits on. The stack in
  the watchdog report (with `panic_on_fatal` and ramoops) supplies that.

## Privacy and rollback

See `config/PM-DIAG.md`. The records hold device and driver names, PIDs,
timestamps and kernel messages. Nothing leaves the machine. `collect` writes
only into the directory it creates (0700).

Rollback: boot without the extra parameters. Do not load the modules. Remove
the records with `rm /sys/fs/pstore/*`. Nothing persists otherwise.
