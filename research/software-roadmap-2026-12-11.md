# iLinux after the hardware: what is left, how, and where

December 11, 2026. Written after the speaker parity sitting, at the owner's request. The owner's
goals for this stage:
- the input and output hardware finished, Touch ID last;
- then gaming and local AI inference as efficient as on macOS, or more;
- macOS's other efficiencies carried over to Linux.

## Where the hardware stands

v10 is the default start on the internal SSD (kernel 7.3.0-1-58, Aura b20).

| Area | State |
|---|---|
| Display, GPU | Accelerated desktop; the internal panel with ProMotion; HDMI 4K60; USB-C displays on all three ports (4K30 through the owner's Anker hub) |
| Input | Keyboard, trackpad, keyboard light |
| Storage, USB, network | SSD, USB on every port, SD reader, Wi-Fi, Bluetooth, Ethernet |
| Camera | Works (30 fps) |
| Speakers | **Daily use since December 11** (`ilinux-speakers enable`): speakerguardd's protection, macOS's volume scale (Linux % = macOS %), the full ladder passed (−6 dBFS at 100 % for 60 s). The volume keys move the voicing's own volume (iLinux's resolver) |
| Microphone | speakerguardd's microphone, running Apple's processing on this Mac's tuning: −14 dBFS peaks when talking; recording and playback through the speakers both work |
| Touch ID | **Next.** Needs a kit rework for v10's driver (below) |

Measured speaker parity (`tools/usb1-omarchy/speaker/parity/`, compare run of December 11):
- **Level:** within 0.2 dB of Apple's chain on the woofers and 0.5 dB on the tweeters, at volumes
  0.125 to 1.0.
- **Tone, where it misses the ±0.5 dB mark:**
  - narrow bands on the tweeters, about −2 dB at 2 kHz and 8 kHz;
  - about −0.6 dB from 500 Hz to 1.25 kHz on the woofers;
  - +1 to +1.6 dB at 25–32 Hz on loud input.
- **The cause is open:** either the plugin, or our hand-wired reconstruction of Apple's graph that
  served as the reference. speakerguardd's own attestation claims +0.25/−1.0 dB. Rendering through
  Apple's own DSPGraph (`builtin_speaker_out.dspg`, with reverse engineering on macOS) would settle
  it. If the plugin is the cause, a per-lane trim corrects it.

Smaller hardware leftovers:
- the faint buzz when a new sound starts (the amplifiers powering up at the lease grant);
- merging the Displays menu with Omarchy's "Monitors";
- no picture through the owner's Ethernet adapter;
- 4K at 60 Hz through USB-C hubs;
- the AVD video-decoder firmware (missing, so video decodes on the CPU; aurora-silicon/avd-fw is
  MIT-licensed);
- the ambient-light calibration (auto-brightness; per-Mac data read from macOS);
- the staged speaker tool's re-arm after `off`;
- the boot splash, and the Eyelinux name.

## Touch ID (next)

v10's Secure Enclave driver changed since the kit's December 2 pins (kernel -51):
- **Factory records:** it reads this Mac's Touch ID factory records itself (calibration, root key,
  seal, trust bundle) from the iBoot System Container on the internal disk
  (`drivers/soc/apple/sensor_factory.rs`, commit 44868faf). It refuses another Mac's container. The
  kit's own calibration step can go.
- **Sensor lines:** they come from the device tree only (#2802). v10's tree describes the J716c's
  sensor (`apple,mesa-fingerprint`, with its enable line and interrupt).
- **New behaviour:**
  - an enrolment state "refused" (enrol again);
  - lockout and finger-quality reports;
  - the M5 enclave's `srep` endpoint, reported and left alone (#4928);
  - xART guard changes (keybag copy and first activation covered, December 4–5);
  - root may now create a volume group's boot policy. The kit must stay away from that.
- **Upstream userspace:** it is now a stack: `aurora-sep` 1-32 (service, readiness unit, timer,
  setup), `aurora-sep-host-state` (recovers a host-state store a power cut left short), plus
  libfprint and fprintd and the re-arm service, unchanged since December 2.

The kit (`tools/usb1-omarchy/ssd/touchid/`) takes only a setup tool and a keybag file. The rework:
- **Packages:** upstream's current stack as a unit, pinned to Aurora testing-20261210.1;
- **Our layer** around it:
  - Touch ID off until the owner consents (`install apple_sep /bin/false`), with our own loader:
    upstream's `load-driver` leaves a kernel from outside pacman alone, and ours is unpacked;
  - a backup of the iBoot System Container before the first load;
  - the read-only evidence snapshots;
  - the macOS checks between stages;
- **Re-pinned** to -58;
- **The procedure** updated for the new xART guard (`XART-SAFETY.md` in `aurora-sep`);
- **VM job 105** run again.

Before the sitting, the owner's part: the DFU rehearsal with the M1 (control C3), still open. C1
(the backup) and C2 (the recovery key) are done.

## Local AI inference (the owner's top software goal)

- **Hardware:** unified memory (the same bandwidth on both systems), the M5 GPU with its per-core
  neural accelerators, and the Neural Engine. Kernel -58 already has a driver for the Neural
  Engine ("[drm] Initialized ane 3.2.0 for 508000000.neural-processor").
- **How, in order:**
  1. **Baseline.** The same model, quantisation and prompt set on both systems: llama.cpp with Metal
     on macOS, and with Vulkan on Linux (Mesa's Honeykrisp). Tokens per second for prompt and
     generation, and watts. This has never been measured on this Mac, and Vulkan compute on the M5
     under Linux is not yet proven.
  2. **Profile the gap:** the shader compiler, memory management, and synchronisation.
  3. **The engine.** Vulkan compute kernels for the model's hot paths (matmul, attention, the MoE
     router), on Vulkan's cooperative matrices. v10's driver already exposes them on the M5 and
     encodes the M5-only 16×16 matrix instructions (below), so the first job is to measure how
     close they get to Metal. Then the Neural Engine through the -58 driver, which needs its
     program format.
  4. **Into Seymour** (the owner's harness): the engine as the local backend beside Claude Code and
     Codex.
- **Where:**
  - the engine is built and run on Linux, on the M5 (the agent in Omarchy, with builds in the VM
    for arm64);
  - macOS supplies the reference numbers;
  - reverse engineering on macOS: Metal's compiler output for the M5's matrix units, and Apple's
    Neural Engine compiler format. That is allowed under the project's rule: decompile freely,
    publish only original code, nothing to Asahi or Mesa upstream.

## Graphics: "a native engine like Metal"

- **On Linux, Metal's counterpart is Vulkan, and we already run Asahi's.** The owner's suggestion
  (December 11) is to start from the Asahi project. v10's whole graphics stack is Asahi's, carried
  to the M5 by Aurora:
  - the kernel GPU driver (`asahi`, in Rust);
  - Mesa's AGX shader compiler;
  - Honeykrisp, the Vulkan driver, which reports Vulkan 1.4.

  Asahi's own releases stop at the M2. Aurora's Mesa fork (aurora-silicon/mesa, from Asahi's
  through omacom's) adds the M3 to M5 generations.
- **What v10's Mesa already has for the M5** (source at `ed8956b`, the build v10 installed):
  - **Cooperative matrices** (`VK_KHR_cooperative_matrix`, with bf16 and fp8), selected by ISA. On
    the M5 they use the 16×16 matrix-multiply instructions in f16, bf16, f32 and int8, which only
    the M5 has (`src/asahi/compiler/agx3_matrix_core.c`). These are most likely the "neural
    accelerators" Apple lists in each M5 GPU core. llama.cpp's Vulkan backend does its matrix
    multiplies through this extension.
  - **Ray tracing** on the M5 class, behind a kernel feature check.
  - Mesh shading only in part.

  None of this has been measured on this Mac yet.
- **How:**
  1. **Measure first** (the same Mac, both systems):
     - in Linux: what Vulkan reports (`vulkaninfo`); peak throughput for fp32, fp16, int8 and the
       matrix path (vkpeak); llama.cpp with Vulkan;
     - in macOS: the same with Metal (llama.cpp with Metal, and MLX, which already uses the M5's
       matrix units through Metal 4's tensor API).
  2. **Learn where the gap is**, with Asahi's methods and tools:
     - Dougall Johnson's `applegpu` (the Apple GPU instruction set reference and disassembler
       that Asahi's compiler grew from);
     - Asahi's GPU notes and `agxdecode`;
     - the hypervisor tracing of m1n1, which Aura is built on;
     - Philip Turner's `metal-benchmarks` (instruction throughput and latency on Apple GPUs);
     - MLX's open Metal kernels.

     Reverse engineering on macOS fills what those don't cover: compiling Metal kernels with
     Apple's compiler and reading the M5 instructions it picks.
  3. **Fix it in our layer over Aurora's Mesa**, in original code: the compiler's scheduling and
     register use, the matrix path, memory and synchronisation. Then measure again.

  This shares most of its compiler work with the inference engine.
- **The project's rule:** use and build on all of it (Mesa is MIT, the kernel driver GPL/MIT).
  Our changes stay in this repository. Asahi accepts neither AI-written code nor work based on
  decompiled Apple code, so nothing goes upstream to Asahi or Mesa.
- **Where:**
  - Mesa built in the VM, measured on the Mac;
  - the Metal side and the reverse engineering in macOS.

## Gaming

- **Native arm64 games:** decompilation projects ("decomps") rebuild many classic games as source
  ports. They build natively for arm64 Linux on Vulkan or OpenGL, which is the fastest path, with
  no translation. Compare each with its macOS build where one exists.
- **Windows games:** Steam with Proton (Wine, DXVK and VKD3D-Proton on Vulkan), with FEX-Emu to
  translate x86-64.
  - Apple Silicon uses 16 KiB pages, and x86 games expect 4 KiB. Asahi runs them in a 4 KiB VM
    (muvm).
  - Aurora's `aurora-userpages` gives one process 4 KiB pages without a VM, which may be faster.
    Try both.
  - The macOS reference is the Game Porting Toolkit (D3DMetal with Rosetta) and native Metal ports.
- **Native Linux x86 games:** FEX-Emu alone.
- **The target:** the same title, same settings and same resolution on both systems, with frame
  rate and watts, starting with what the owner plays.

## macOS efficiencies to carry over

- **Power:** idle power and deep sleep (Aura's deep-sleep limits on some M5 starts); battery hours
  as the parity metric, the same workload on both systems.
- **Scheduling:** energy-aware scheduling across the performance and efficiency cores, and
  utilisation clamps for the desktop, as macOS's QoS does.
- **Display:** ProMotion's variable refresh (v10 has the 24–120 Hz modes; the compositor must use
  them).
- **Media:** hardware video decode (the AVD firmware above), and the ProRes and JPEG engines, which
  v10 has drivers for.
- **Memory:** compressed swap (zram or zswap), as macOS compresses memory.

## Order

1. Touch ID: the kit rework, VM job 105, the DFU rehearsal, then the sitting.
2. Quick wins: the AVD firmware, the add-on microphone rule removal, merging Displays with
   Monitors, the boot splash.
3. The inference baseline (llama.cpp, Metal against Vulkan) and the power baseline (battery hours).
4. The GPU baseline on both systems (vulkaninfo, vkpeak, llama.cpp with Vulkan and with Metal),
   then the compiler study, starting from Asahi's tools and Aurora's Mesa; shared by the inference
   engine and the graphics work.
5. Gaming: a decomp port, then Proton titles, against macOS.
