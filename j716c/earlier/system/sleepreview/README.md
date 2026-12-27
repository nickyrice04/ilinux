# J716c sleep: what blocks a supervised test

Offline review, December 22. Nothing was suspended, booted, installed or read from hardware.

## Result

**Do not admit a sleep test on 58, 79 or 84 as they are signed today.** There are two reasons.

1. **On this Mac, "suspend" means deep sleep. Every test so far targets suspend-to-idle.**
   - The [December 16 notes](../../lid/README.md) recorded `deep` selected for `mem` on 58.
   - The kernel source agrees for all three builds. `apple_sleep.deep=N` turns deep sleep off only on an untested or binned part, and the J716c profile is neither.
   - The earlier report read `deep=N` as disabling deep sleep on J716c. The corrected report retains all five relevant changes and records the [selected mode on 58](selected-58.txt). The five generator tests check this distinction, the unchanged blockers and the effect of the upstream fix set.
   - So a passed `freeze` test would not qualify lid close or `systemctl suspend`. They are safe today only because `AllowSuspend=no` and the lid settings hold them.
2. **A hang during suspend-to-idle has no recovery in any signed build.**
   - The kernel's device watchdog is off, `apple_wdt` stops the hardware watchdog while devices suspend, and none of the builds contains the lab safety net.
   - The existing net patches do not apply to 84. A port is included here.

The December 16 failure is still unexplained.

## The three builds

From `python3 -IB admit.py static`, saved in evidence/static.md.

| | 58 (running) | 79 (staged) | 84 (held) |
|---|---|---|---|
| Ordinary `mem` reaches | deep, also seen running | deep, from source | deep, from source |
| Kernel device watchdog | off | off | off |
| Safety net in the signed build | no | no | no |
| Net patch that applies | [58](../../sleep/patches) | [79](../../bridge79/power/candidates) | new port |
| GPU module matching this Mac | `aurora` | `aurora` | `aurora` and `drm_aurora` |
| GPU during suspend-to-idle | left running | left running | `drm_aurora` drains it first and can refuse the sleep |

The [84 change notes](../../ktrial/research/kernel-delta-71-84.md) say `drm_aurora` is the module that binds. If so, a pass on 58 or 79 does not carry over to 84, or the reverse.

For 79 and 84, one input is only known at run time: a missing device-tree part would make the driver fall back to suspend-to-idle. Read `/sys/power/mem_sleep` on each build before planning anything.

## What to do next

1. **Correct the 79 readiness report.** The five fixes `02e75d85e`, `7476c15f9`, `88cd36fc6`, `a2ab157de` and `e227a10d3` belong to the path an ordinary suspend takes. All are in 79 and none is in 58. Two concern this chip family (`88cd36fc6`, `a2ab157de`), two name other chips, and I did not show whether `02e75d85e` reaches this panel.
2. **Pin suspend-to-idle before lifting the hold**, for as long as deep sleep is unqualified. The kernel's own functions, compiled for the host, gave this comparison:

   | Setting | `systemctl suspend`, lid | Direct write of `mem` |
   |---|---|---|
   | Nothing | deep | deep |
   | `SuspendState=freeze` | suspend-to-idle | deep |
   | `MemorySleepMode=s2idle` (drop-in) | suspend-to-idle | deep |
   | **`mem_sleep_default=s2idle`** on the kernel command line | suspend-to-idle | suspend-to-idle |

   The command line is the better choice because it covers every writer, but it needs a boot change. The drop-in does not. Neither is installed, and the systemd column relies on its manual page for what it writes.
3. **Build a kernel with the net, then test it in its own guarded trial start.** The net covers only device suspend and resume. The trial's 900 s auto-return is what covers a Mac that resumes with no display, network or disk. A plain start has neither. Keep this apart from the 79 power trial.
4. **Run the gate on a saved capture first:** `python3 -IB admit.py gate CAPTURE freeze`. It refuses `/`, `/proc` and `/sys`, so it cannot touch the running Mac.
5. **Qualify deep sleep separately, after suspend-to-idle passes.** It uses different driver paths and a different wake.

## Other gaps

- **The current check can say "ready" when it should not.** `eyepm.py check` accepted four captures that this gate refuses: a net value the kernel rejects, a value clamped to 10 s, the hold lifted while `mem` means deep, and a plain start with no cover after resume.
- **The earlier driver scan missed Rust drivers.** It searched C files only, so 11 bound drivers have no source listed. The GPU, AOP, PMP and SEP drivers do have sleep callbacks. I read those four on 58 and found nothing that blocks this test stage. The T6050 audio driver (`t8152_aop_audio`) shows no sleep callback, which is worth checking before a full sleep with the microphone in use.
- **One more explanation for December 16 fits the evidence.** The storage controller is disabled and rebuilt in this stage. If the rebuild failed, disk access would hang: no desktop and no logs, with the kernel still alive. Nothing shows that this happened.
- **The five clean display cycles before the failure did not cover a lit panel.** On this display, a panel that is already off takes a shorter path. Start the next test with the panel lit.
- **An SSH session that dies does not prove a kernel hang.** Wi-Fi suspends in the same stage.

## Compared with macOS

| | macOS | Linux on this Mac |
|---|---|---|
| Hang during sleep or wake | A 35 s timer on Apple silicon, then a panic ([timeouts](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/iokit/Kernel/IOServicePMPrivate.h#L494-L500), [expiry](https://github.com/apple-oss-distributions/xnu/blob/xnu-12377.121.6/iokit/Kernel/IOServicePM.cpp#L5925-L5938)) | Suspend-to-idle: no limit. Deep: 120 s |
| Sleep path | The Linux T6050 deep-sleep code follows recorded macOS sleeps, by its own comments | Deep follows it. Suspend-to-idle does not, and keeps display firmware running |
| Storage | Allows up to 35 s to shut down, with 1.7 s seen once, by Linux driver comments | Disables the controller in the device stage and rebuilds it on resume |

- **We agree** on the deep-sleep sequence. **We diverge** on protection, which is the cheaper gap to close.
- The XNU file is the nearest public version. The exact source for this Mac's macOS builds is not published. No macOS sleep was measured here.
- The Linux deep-sleep limit has a condition. It starts the watchdog but does not set the route that turns expiry into a reset. That depends on the boot loader having set it earlier, which was never confirmed on this Mac.

## What worked and what failed

**Worked**
- 19 offline tests pass (log). They compile the pinned kernel's own state-selection code for all three builds.
- The 84 port applies with no fuzz. It passes all 68 checks of the existing watchdog model, and three deliberately broken versions fail.
- Weakening any of 14 rules in `admit.py` makes the tests fail (log).

**Failed or ruled out**
- I suspected that a `freeze` with deep as the default confused drivers on December 16. It does not. This kernel marks the sleep as suspend-to-idle before any driver is told.
- I suspected the net would lose a trial's auto-return afterwards. By source, it hands the watchdog back.
- The 58 and 79 net patches both fail on 84.
- The saved shutdown code is the same after clean and failed boots, so it cannot show which reset route worked.

**Still needs a physical check**
- Whether an expired watchdog resets this Mac at all. Normal restarts use the same route first, but the SMC is a fallback and no record tells them apart.
- `/sys/power/mem_sleep` on 79 and 84.
- The 84 port as a real kernel. It has not been built or booted.
- Any suspend, resume or deep sleep, and the cause of the December 16 failure.

**Not covered:** changes in display and storage helper functions between builds, and the video encoder driver on 79 and 84, whose source is not on this disk.

## Run it

About five seconds in total, on one core, with no network:

```bash
cd ~/Projects/eyelinux/summit/system/sleepreview
lim='taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --'
$lim python3 -IB admit.py static
$lim python3 -IB tests/test_admit.py
$lim python3 -IB tests/mutate.py
```

`pins.py` reads sources already on this disk by commit and verifies each hash. It never fetches. The tests read `sleep/tests/wdnet/host_wdnet.c` and `sleep/tools/eyepm.py` in place.

My early file reads ran without the CPU and memory limits. The diagnostic, tests and mutation runs used them. For the macOS comparison I read about a dozen public XNU files from GitHub without signing in, and kept no copies.
