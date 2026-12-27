# Where Apple’s design changes the Linux plan

This comparison starts with user-visible failures and capacity limits. A version match helps select the right code to study. It cannot show how the desktop behaved during a particular run. [The archive](../mac-reference/README.md) records which images match. [Local tools](tools/README.md) records which questions were answered from binaries. The comparisons below use API and source guidance where a public contract is stronger evidence than guesses about a compiler’s output.

## Which engine does the work?

Apple lists the [M5 Max CPU](https://www.apple.com/newsroom/2026/03/apple-debuts-m5-pro-and-m5-max-to-supercharge-the-most-demanding-pro-workflows/) as six super cores and twelve performance cores. That distinction matters for the bounded builds. The twelve lower-capacity cores we used are still performance cores. In the saved build-58 topology they form two clusters of six, with the other six available to foreground work. Apple's descriptions also distinguish Neural Accelerators inside the GPU from the separate Neural Engine.

| User action | Useful measurement | Where the Mac comparison helps |
| --- | --- | --- |
| Type while compiling | Editor delay, missed deadlines, total useful work and memory peak | [Apple's scheduling guidance](https://developer.apple.com/videos/play/wwdc2020/10686/) assigns importance and distributes work on unequal cores. Linux scheduling groups, CPU eligibility, build graph order and job count are independent choices. |
| Start a local reply | Cold load, first visible token, time to useful completion | A different engine can win on prompt processing and lose on output. Include model loading, engine setup and input/output transfers in a real trial. |
| Summarize many large documents | Quality at a fixed length, elapsed time, energy over equal windows | The Neural Engine is worth evaluating for repeated, relatively large inputs. Apple's [transformer guidance](https://machinelearning.apple.com/research/neural-engine-transformers) explains why layout, working-set size and avoiding extra copies matter. |
| Watch video | Presented frames on the real display, processor work, audio sync and recovery | A broken clock in a virtual display can resemble a slow decoder. Qualify the timing source before comparing playback. |

None of these choices is validated by fan noise, a single utilization percentage or advertised peak throughput. A worker that finishes sooner may even produce a lower average utilization over a fixed window. Where a measurement covers only part of a request, keep its claim at that boundary.

## Three places to remove work before raising clocks

### Interactive work during a build

Our two Linux builds illustrate why a scheduler policy cannot choose the right concurrency from core count alone. With eight ordinary jobs the C++ program ran one command alone for 867.5 ms before linking, versus 46 ms for the input library. The first project benefited from changing which work started first. For the second, additional parallelism mattered more. Both used the same twelve eligible CPUs.

[Apple’s guidance on unequal cores](https://developer.apple.com/videos/play/wwdc2020/10686/) leaves the task distribution to the scheduler with a description of its importance. [Linux scheduling weights](https://docs.kernel.org/admin-guide/cgroup-v2.html) apportion service among active siblings. A thread’s nice value affects a different level of that hierarchy than a unit’s weight. Consequently a lower nice priority alone can disappoint when the interactive client runs in an entirely different group.

The public [XNU 12377.1.9 scheduler](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/kern/sched_clutch.c#L1467-L1507) permits a preferred cluster per thread group and quality of service. Its [placement path](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/kern/sched_clutch.c#L5475-L5501) can consider another cluster under load. This earlier public release is a design reference for the 12377.161.14 image, with a different patch level. It does not establish this laptop's live macOS decisions. The Linux build wrapper's eligible CPU set is a hard boundary within the process. A temporary work preference and permanent exclusion of faster cores have different effects on the last long compile. Compare the time spent finishing the last file and linking before deciding whether that exclusion should ever change.

Our [placement analysis](placement/README.md) describes what a lower group weight might do. The controlled experiments go one step earlier. For a known build, avoid finishing most objects before the longest one even starts. Give the editor room by limiting concurrency and start long commands sooner. Use historical durations only where the project and toolchain match. Cache hits, a different machine and an incomplete dependency graph can make those durations harmful. The optimal order may change if the user values one specific output first. The energy trial asks a separate question with the foreground task removed.

### Unattended work

[Apple’s Mac energy guide](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/power_efficiency_guidelines_osx/Timers.html) favors events over repeated reads of unchanged state. The [window patch](checks/README.md) rechecks corner rounding on relevant events. The [monitor helper](idlescan/README.md) avoids reparsing window-title traffic. The thermal service is a separate case. It needs fresh sensor readings. The [candidate](thermal/README.md) reuses paths and keeps sampling.

The idle-protocol replay found the reverse problem too. Rechecking the same condition on every focus change can restart an otherwise correct deadline. The controlled fix checks for a repeated inactive state. Replacing timers indiscriminately would break real deadlines, inhibit release, or video playback. The unattended screen still needs a physical validation.

### Loading a model or application

[Core AI](https://developer.apple.com/videos/play/wwdc2026/324/) distinguishes a portable definition from device-specific executable work, checks for a prior specialization and can reuse it. That pattern transfers to the [Linux accelerator work](neural/README.md). Reuse only with matching device, program, model shape and runtime, and verify actual results at each stage. A numerical emulator pass cannot tell us whether the firmware will execute a program safely. The [Blender proposal](launchreview/README.md) applies the same principle at a different level with versioned Python bytecode that checks the original source.

## Consent and predictable behavior

When a window disappears, asking again is preferable to saving the click. The [XDG screencast contract](https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.ScreenCast.html) permits restoration but calls for normal selection if the previous source is no longer available. The [upstream report](https://github.com/hyprwm/xdg-desktop-portal-hyprland/issues/446) and [local review](portals/README.md) give a reason to prioritize this before any screen-sharing session. No live share was opened.

On the internal screen, macOS offers a [camera fit setting](https://support.apple.com/en-us/102125). The narrower Linux implementation preserves the usual application toolbar and uses the existing bar's reservation. A per-display pointer check is more reliable than assuming keyboard focus moved with the pointer. The practical test is a first click on a real menu, followed by docking, undocking and another F11. The unit tests do not cover a physical display server.

## What would justify a change?

1. Does the job spend its time doing useful work, waiting for a dependency, waking a process, reading the same data, or recovering from an error? Keep those intervals separate.
2. Is a win still present for the first launch after reboot, a second launch, a larger input and while a foreground task is typing or scrolling?
3. Which idle state and display brightness applied, and was the comparison on equally warm hardware under the same power policy? Keep whole-system energy, chip energy above idle and wall power separate.
4. Does every selected output remain correct? Include the inverse operation, loss of an input or display, an interruption, and a version change. A return code alone cannot establish that pixels appeared, a microphone remained available, or the intended file opened.
5. Which kinds of work are actually blocked by this kernel, firmware, driver, file format or model? A missing measurement and an unsupported feature call for different next steps.
6. Could deleting work beat tuning it? Where a gain is small, does maintaining another privileged service or custom build cost more than it returns?

For the morning, start with low-risk checks that settle decisions. Keep an unmodified control available. A model, a replay, a compiled stand-in, a private end-to-end run, a physical test and a deployed release answer different questions.

## Which CPU should run a background job?

The two-build comparison resolves both outgoing calls that were unnamed in the earlier CPU scheduling study. Both J716c images have a route for thread-group cluster preferences. The newer image also sends the update directly to the cluster selection interface. That is a reason to evaluate different classes of work separately. It gives no numeric setting for Linux. The [foreground trials](qos/README.md) showed a cost to relaxing the background CPU mask. The build order trial achieved its speed gain within that mask. A real compiler cache can reverse the decision. Keep the existing launch policy, use project-specific measurements, and treat the stock pool alternative as a candidate for clean builds.
