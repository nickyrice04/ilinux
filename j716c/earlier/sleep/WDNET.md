# Opt-in WD2 hang safety net for s2idle (lab only)

`patches/0001-soc-apple-sleep-opt-in-WD2-hang-safety-net-for-s2idl.patch`
(sha256 `28530dd1ff8c6a3533dd2f0e6ce4f5b8a3de0d1d137729e13e4c9b89f0415e82`)

* Base: build 58 (`aurora-silicon/linux` `84734bd09c79`).
* Files: `drivers/soc/apple/sleep.c`, a new `sleep-s2idle-wdt.h`, and
  `sleep-test.c`. Total +425/−3.
* `git apply --check` passes on `upstream/src58/linux`.
* The coordinator's 58 and 58-dart1 builds do not carry it.

## Why

* **Deep sleep** arms WD2 at `.begin`. A device callback that hangs before
  `.end` then resets the machine after 120 s.
* **s2idle arms nothing.** On J716c the sleep node has no `apple,apcie`, so the
  driver installs no s2idle ops. For s2idle the PM core then calls only
  `apple_sleep_begin`, which returns early for anything but `mem`, and
  `apple_sleep_end`. A hang in the s2idle device stage, which is all that
  `pm_test=devices` runs, leaves the machine stopped until the power button is
  held. The console is suspended across it, and `panic=0`.

## What it does

* **Off by default.** With `apple_sleep.s2idle_wdt_secs=0`, the default, the
  probe installs exactly what it installed before, or nothing, and no line of
  the net runs.
* **Opt-in.** `apple_sleep.s2idle_wdt_secs=N` on the kernel command line,
  with N from 10 to 178. The value is read-only after boot (`0444`). The
  32-bit WD2 alarm at 24 MHz allows at most 178 s.
* **Where it can arm.** Only where WD2 can be routed to a reset: WD2 present,
  neither `wdt_wd1` nor `no_wd2`, and the `wdt-aux` routing word mapped. That
  is T6050 here.
* **How it arms.** At `.begin` of a suspend-to-idle it arms WD2 the way
  `apple_wdt` does on a "reconfig" SoC:
  * the bite is never set;
  * the bark fires after N s;
  * routing bits 5:4 are set to `01`, a run-time cold reset.

  The routing word is restored when the net comes off.
* **Ownership.** WD2 is taken through `apple_sleep_wd2_owned`, as deep sleep
  takes it, so `apple_wdt` leaves it alone. It is handed back through
  `apple_sleep_wdt_end()` at `.end`, which restores a user-space watchdog
  timeout.
* **The idle loop itself is never under the net.** The net is parked in
  `s2idle_ops->prepare_late`, after the last noirq suspend, and re-armed in
  `->restore_early`, before the first noirq resume. A real s2idle may last
  hours.
* **Edge cases.** A net already held (a deep sleep that never reached `.end`)
  is left alone. A bark that latched without a reset is reported when the net
  comes off.

Expected log lines when enabled:

```
apple-sleep ...: s2idle: lab safety net on, WD2 resets after 60 s in device suspend or resume
apple-sleep ...: s2idle: WD2 resets the machine after 60 s in device suspend or resume
```

Covered: everything from `.begin` to `.end`. That includes:

* `suspend_console`;
* every device `prepare` through `suspend_noirq`;
* `resume_noirq` through `complete`;
* `resume_console`;
* the `pm_test` delay.

Not covered:

* PM notifiers, the freeze and the thaw, which run before `.begin` and after
  `.end`;
* the s2idle loop.

## Tests (all offline)

| test | result | where |
|---|---|---|
| Build at W=1 with gcc against `build/k58`, and with the build's own clang SDK | 0 new diagnostics (the SDK's "compiler differs" note appears for both the original and the patched files) | `bench/build_wdnet.sh`, `build/wdnet/diag-*.txt` |
| KUnit case `apple_sleep_test_s2idle_net` | compiles (`k58-kunit` mode); not run on hardware | `build/wdnet/b/drivers/soc/apple/sleep-test.c` |
| Host model: WD2 (W1C status, 24 MHz count, reset on `01`), `apple_wdt`, the probe and the PM core's s2idle order, running the real header | 18 scenarios, 68 checks, 0 failed, under ASan and UBSan | `tests/wdnet/run.sh` |
| Mutations: no-park, no-route, no-handback, no-unpark, no-route-restore, default-on | all 6 caught | `tests/wdnet/mutate.sh` |
| QEMU fault injection of the device stage (`kmod/pmhang` + `kmod/wdnetsim` running the real header) | 5/5 PASS | `results/qemu/wdnet-0300` |

The five QEMU scenarios:

* `wdnet-ok`: no reset, routing restored.
* `wdnet-slow-ok`: an 8 s callback under a 20 s net, no reset.
* `wdnet-hang-suspend`: the net barks at 9.98 s of 10 s, and the recorder
  names `pmhang.1` in `dpm_suspend`.
* `wdnet-hang-resume`: the same in `dpm_resume`.
* `wdnet-off-hang`: with secs 0 nothing arms, and the hang stays a hang.

Run them with `bench/qbench.py` (`wdnet*` scenarios; not in the default list).

Not tested, and only testable on hardware in a supervised lab:

* that the routed bark resets a J716c from these phases;
* what that cold reset leaves in RAM (see `TRACE.md`).

## Risks

* **A legitimately slow device stage trips the net.** Use 60 s or more. The
  slowest known J716c step, the display power-off chain, runs within about a
  second under its own timeouts (`02e75d85e`), and the 5 s `pm_test` delay
  counts too. A false trip costs one reboot and loses unsaved work.
* **A reset loses the kernel log.** That is why the net is paired with SSH and
  the recorder.
* **WD2 contention** is handled: a held net is left alone, and `apple_wdt` is
  a no-op while the sleep code owns WD2.
* **Build 71 needs a port.** It adds `apple_sleep_wd2_deadline` (used by NVMe
  M5), and `git apply` fails there. Do not port it to 71 until a root-cause
  hypothesis calls for it (coordinator instruction).

## Rollback

* Remove `apple_sleep.s2idle_wdt_secs=` from the command line (or set 0). The
  next boot runs the original s2idle path.
* Or boot a kernel without the patch.

Nothing persists outside the kernel image.
