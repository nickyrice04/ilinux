# CPU performance on the 18-core J716c

**Current Linux default · December 13, 2026.** CPU scaling now starts automatically on AC. Leave `eyelinux-cpu adaptive` selected for everyday use. No timer or Terminal is needed. Run `eyelinux-cpu` for a readout or `eyelinux-cpu stock` to restore the previous limits. The [active settings](../adaptive/README.md) and [new measurements](../adaptive/RESULTS.md) supersede earlier CPU setup and energy recommendations here. The material below records a previous configuration.

The [results](RESULTS.md) separate the unchanged CPU test, fixed amounts of arithmetic and an end-to-end application. All machine measurements are local to this laptop. No boot, service, governor, thermal or fan settings were installed by this directory.

The [verified x264 option](codec/README.md) runs with `eyelinux-ffmpeg`. The [SME matrix module](matrix/README.md) is available to local Python programs. Both operate at the usual system limits and require no sudo.

The optional [balanced CPU session](BALANCED.md) watches for sustained CPU work on AC and permits short raises to a 2,652 MHz request. It starts only when requested. It requires a normal sudo-capable Terminal.

## Read-only and offline checks

From `~/Projects/eyelinux/cpu`, as an ordinary user, run the following commands.

```bash
ilinux-cpu status
python3 -I -B tests.py
python3 -I -B test_balanced.py
python3 -I -B compare.py --check
python3 -I -B encode.py --check
eyelinux-ffmpeg --check
eyelinux-balanced --check
python3 -I -B combined.py --check
python3 -I -B verify.py
```

The readiness checks expect AC, all 18 CPUs available, the original 2,100 MHz request, maximum limits 1,992 / 1,992 / 1,980 MHz in policy order 0 / 6 / 12, schedutil, normal health data, a lit panel and the original kernel and tools. A hot start can stop the check. The tests simulate the privileged components without elevating or writing power controls.

- The [stock experiment](fixed.py) alternates the reference arithmetic with an alternate register and work distribution. See [the build script](build.sh), [the generator](generate.py) and [the exact-work driver](work.c). Rebuilding needs this user's original cpubench source. Compare digests after any toolchain change. The matched binary and its source under `~/eyelinux` have not been modified.
- [pin.py](pin.py) calls the original executable with and without its explicit CPU list. For example, `python3 -I -B pin.py fma 18 APPA` does a four-trial screen. [The matrix module](matrix/README.md) is a separate, opt-in CPU path for Python. It is independent of power profiles.
- All intensive lab commands take the same session lock as the local inference and boost tools. Keep other heavy jobs paused, the machine awake on AC and display brightness steady.

## Repeating the AC tests

These steps are optional. Run as a **normal user**, in the local Terminal. Each control runs at the original settings. The three trials use sudo to adjust the machine-wide limit temporarily. Never start a trial in the middle of another CPU or inference job.

```bash
python3 -I -B compare.py --control
python3 -I -B encode.py --control
python3 -I -B compare.py --trial
python3 -I -B encode.py --trial
python3 -I -B combined.py --trial
```

The arithmetic trial takes about four minutes. It waits for the CPU ceilings to rise before the benchmark and the fixed job. The encode trial takes about five minutes and starts the work as soon as it requests a change. The combined trial takes about seven minutes and uses the automatic trigger. Each interval ends at the original limits. Ctrl+C cancels a run. If restoration is unconfirmed, run `sudo ilinux-cpu safe`, then `ilinux-cpu status`. Confirm both the 2,100 MHz request and all three limits above.

## Guard behavior

[The client](compare.py) runs the workload as the desktop user, authenticates in the Terminal and submits a SHA-256 checked copy of [the guard](ceiling.py) to an isolated system interpreter. The guard accepts only fixed CPU limit requests and a tiny start, heartbeat and stop protocol. It checks the root-owned controller files, machine model, daemon, AC, temperature, fan reports, thermal events, timestamps and starting state. No workload path, arguments or environment variables are inputs to its controller command. The installed thermal manager chooses actual frequency steps and retains authority throughout.

Each raised interval is limited to 29 seconds including the ramp. A separate supervisor monitors the guard, owns the controller subprocess, stops it if required and requests the original profile even on loss of its parent. The client monitors the panel and total power as well. The trials stop if the measured hotspot reaches 84 °C, power becomes unavailable or expected state is lost. Software cannot guarantee recovery from a kernel or controller failure. Do not suspend, disconnect power or reboot during a trial. Authentication time is excluded from the measurement. No change to sudoers, login tasks or credentials is needed.

## Replay saved evidence

These commands use only completed local data and write reports in the corresponding experiment folders. Each result directory holds the monotonic meter samples, per-job records and a completion count. The power integral uses linear interpolation at the start and end, with gaps of 600 ms or more rejected. System power includes the display and other applications. Heat and power sensors can lag fast work. Only use energy across complete intervals. The immediate pre-job draw is useful for sensitivity checks, and does not isolate the CPU power rail.

```bash
python3 -I -B analyze.py runs/placement-jkslscnt runs/fixed-pnz9hhqe runs/pilot-eo09e3zt runs/sweep-bhgn5de7
python3 -I -B audit.py runs/sweep-bhgn5de7
python3 -I -B desktop.py
python3 -I -B encode.py --report runs/media-ab52nw35
python3 -I -B diagnostic.py
python3 -I -B pin.py
python3 -I -B matrix/measure.py --report runs/matcheck-jaqtpbkm
python3 -I -B matrix/run_numpy.py --report runs/pythonmm-pmmndx8v
python3 -I -B codec/replay.py report runs/xmeasure-r0l4vm5q
python3 -I -B sensitivity.py
python3 -I -B paired.py runs/combined-xc27agu_
```

The live trials require an interactive sudo-capable Terminal. Offline reports use the originals as cross-checks. They do not contact external services or expose prompts, audio, screens or user documents.
