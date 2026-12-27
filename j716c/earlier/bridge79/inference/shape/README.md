# Packed compute after paired Vulkan S2

This is a single synthetic arithmetic test for the private Vulkan driver. It uses no model weights, tokenizers, profiles, conversations, network or desktop surface. It does not run MLX or llama.cpp. Normal 58 and 79 production checks remain unchanged. A pass applies only to this small calculation.

## What is tested

The [CPU reference](reference.h) generates logical values and calculates expected answers with small integers before packing the inputs. The [shader](qwen_packed.comp) independently unpacks the GPU buffer and reduces each row across 64 lanes. Every factor is a small multiple of 1/16 so FP32 additions and products can be compared exactly. Each of 37 activation rows selects a permuted expert row.

* One mixed-scale Q4_K block per row. This follows the 256-value block, FP16 superblock scales, 6-bit local scales and offsets, and paired nibble layout in the local ggml quantization source at llama.cpp revision `d0a75b311e636c2aee571ba7ef0b555a60370523`.
* Two unsigned affine Q8 calculations with FP16 scales and biases at group sizes 64 and 128. These exercise packing, selection and reduction paths similar to the local MLX extensions. This fixture deliberately uses signed-byte activations and tiny dyadic values.
* An activation sum, all original weight bytes, all original activation bytes and four untouched guard words per row. The expected 111 dot products and 37 sums fit in one 26,048-byte buffer. The 148 comparisons group data by row and region. The result signature is `c3ac503c9cd67c2a`. The host checks every region as well as the signature.

The [runner](runner.c) requires one Vulkan device and the exact mapped driver, one compute queue, one coherent storage allocation, one command buffer and one dispatch. It accepts only the private Borealis d14 GPU identity or the software-only control in an empty-device sandbox. It has no default ICD option. Its fence wait is limited to two seconds and its process alarm to eight seconds. Fault controls are software-only.

## Resource limits after the workstation restart

The [incident hold](../../../resilience/README.md) includes all driver tests and
builds. The [coordinator's procedure](../../README.md) takes precedence over the
individual commands below. The earlier 58 dispatch and software control predate
the current limits. Their measurements remain historical.

Both the 58 and 79 graphics records must satisfy the [shared evidence checks](../../graphics/tools/b79evidence.py).
The paired graphics job needs 47–56 seconds of permitted runtime, a 2 GiB cap, no swap and at most 256 tasks.
Its file hashes, scope identity, 17 system and kernel checks, initial and final counters, and all four steps have
to agree. Only the parent can record a clean exit. A green S2-d14 image alone cannot authorize the calculation.
The following limits cover the separate calculation.

The supervisor sees system memory and every containing cgroup. It keeps the
64 GiB free-memory requirement for the public inference preflight. Only the
render process enters a [temporary user scope](https://man7.org/linux/man-pages/man5/systemd.scope.5.html).
The [scope entry code](limits.py) checks the actual memory and task controls,
identity of the parent and full sandbox command before executing bubblewrap.
This uses the [foreground execution path in systemd 262](https://github.com/systemd/systemd/blob/v262/src/run/run.c#L2519-L2728).
The slot includes the cost of starting this scope. A lost parent, missing limit,
wrong device, timer expiry or unexpected output ends the attempt.

| Resource | Maximum or condition |
|---|---|
| Renderer | 1.5 GiB memory high watermark, 2 GiB maximum, no swap, 128 tasks |
| Processes on exhaustion | The kernel must report `memory.oom.group=1` for the scope |
| Runtime | 10 s monitored dispatch, 12 s scope lifetime |
| Scratch | Private 16 MiB in /tmp, 8 MiB in /dev/shm, 4 MiB each in /home and /run |
| Individual output | 4 MiB file size, cores disabled, 1 KiB dispatch result |
| Compiler and software controls | 1.5 GiB address space per process, 8 s command deadline, at most 64 KiB of captured stdout |

The foreground proof on 58 used only Python
and read the five kernel controls inside a fresh scope. It confirmed that the
supervisor remained the parent. It did not allocate up to a limit, exercise the
driver, test the full bubblewrap launch or verify the actual time cutoff. The
receipt for the calculation records the policy required by the code. It gives
no estimate of a full model's memory use. Verify compiler and driver headroom
on a supervised 58 control before treating the path as ready.

```sh
cd ~/Projects/eyelinux
I=summit/bridge79/inference
python3 -IB "$I/test_shape_limits.py"
python3 -IB "$I/test_shape_evidence.py"
python3 -IB "$I/test_shape_watch.py"
# Optional transient Python scope, no renderer or compiler
python3 -IB "$I/shape/probe_limits.py"
```

## Software control

```sh
taskset -c 1 nice -n 19 python3 -IB summit/bridge79/inference/shape/check.py
```

This recompiles the exact executable in a private temporary directory and validates the SPIR-V. It uses an isolated Lavapipe process with empty `/dev` and `/sys`, private temporary storage and no network. The unmodified case must pass every comparison. A flipped result must fail one check. A dropped dispatch, wrong expert selection, wrong nibble selection and wrong Q8 group size must each fail 37 checks. Source, tool, binary and shader hashes live in [check.py](check.py). Any toolchain replacement requires a separate review of the new binaries.

## Supervised hardware command

The first 58 receipt is a historical Stage 6 baseline. All 148 groups passed on d14. The corresponding [evidence notes](../EVIDENCE.md) include its hash and the independent inventory-switch rehearsal. A later stack must use its own fresh receipts.

Run only as the desktop owner, in a slot coordinated for GPU use, from the project root. There is no trigger, timer, automatic retry, service or persistent cache. Keep AC connected and the lid open. Leave the stock thermal and fan protections running. A fresh paired [S2-d14 and S2-sys run](../../graphics/contract-s2-d14.json) with the graphics worker is a prerequisite. The smoke or full graphics suites alone are insufficient.

```sh
I=summit/bridge79/inference
G=summit/bridge79/graphics/evidence/runs
python3 -IB "$I/shape/trial.py" plan
```

Set `END` to the agreed local end time in HH:MM:SS on the same day. Leave at least 45 seconds and at most 15 minutes before that time when each command starts. The runner uses at most 45 seconds of its own admission budget. Allow time for both commands.

### First, on 58

```sh
python3 -IB "$I/shape/trial.py" check --s2 "$G/LATEST-s2d14-58.json" --until "$END"
python3 -IB "$I/shape/trial.py" run   --s2 "$G/LATEST-s2d14-58.json" --until "$END"
```

Use the run command only after a successful check. Keep the printed `receipt` path and `receipt_sha256`. A successful check alone says nothing about device access or performance.

### Later, on a separately approved guarded 79 boot

Only proceed after the operator has confirmed boot health. Use a fresh 79 S2 result and set `REF` to the exact relative path printed by the previous 58 packed run. Earliest admissible uptime is 205 seconds. The runner will refuse to start at 405 seconds or later and stops before 450 seconds. The coordinator's earlier deadline always takes priority.

```sh
python3 -IB "$I/shape/trial.py" check --s2 "$G/LATEST-s2d14-79.json" --until "$END" --reference "$REF"
python3 -IB "$I/shape/trial.py" run   --s2 "$G/LATEST-s2d14-79.json" --until "$END" --reference "$REF"
```

The check opens no render node or SMC channel. It cannot verify session availability, current GPU load or journal access. The live runner takes the normal shared lock without waiting and holds the CPU inhibitor under stock clocks. It verifies firmware-exposed aggregate GPU time, AC, CPU limits, fresh telemetry, available RAM and GPU headroom. The chip must start below 60 °C, power below 75 W, aggregate GPU usage below 40 ms/s. The dispatch is isolated with only the matching render node, read-only libraries and limited sysfs mounts, the pinned private ICD, an empty process environment before the explicit sandbox settings, and private runtime directories. No user home is bound.

A guard stops the run at 70 °C die temperature, 41 °C battery temperature, 165 W, loss of any resource or lease, a new kernel line, timeout, unexpected output or changed evidence. The supervisor compares journal cursors without collecting kernel messages and checks again after a one-second tail. A user-space timeout cannot guarantee recovery from a kernel stall. No tool here opens a watchdog, changes a power setting, suspends, reboots, rearms or edits boot files.

## How to interpret a result

| Exit | Meaning |
|---|---|
| 0 | The requested step passed. Only a successful run proves the fixed shader calculation on hardware. |
| 1 | A pin, receipt or result did not match. |
| 2 | A prerequisite or evidence was unavailable or malformed. |
| 5 | Safety stop or failed supervision. |
| 6 | The slot, resource state or session was unsuitable, or the paired attempt was spent. |

The current paired pointer must still be the latest. Both graphics cases must have passed all nine scenes on their expected ICD, with clean safety fields and exact library mappings. On 79, each driver's hashes must also match its corresponding 58 result. The guard checks the pointer, both receipts, the verdict and their filesystem times in the current boot. It treats the 58 reference on 79 as historical. Local evidence assumes the owner account is trusted.

A dispatched attempt consumes one S2 run. A new mode 0400 receipt is created in this folder's private evidence directory with exclusive creation. An interrupted or failed attempt remains spent. The current build, exact launcher inventory, test sources, shader, renderer, clock window, temperature peaks and S2 evidence must all match. No reports include text, application names from the session, serials or boot IDs.

Historical verification with `python3 -IB "$I/shape/trial.py" report 58` or `report 79` checks the corresponding latest receipts and code. It cannot add a grant or stand in for a fresh current-boot result. A changed release or test policy requires another baseline.

## Recovery

On any unexpected result, stop the series. Leave active safety controls in place. On 58 inspect the cause and retain the incomplete receipt. The same S2 run cannot be reused. On a guarded 79 trial, prioritize the operator's normal restart with adequate slack and follow the [return and raw-ESP checks](../../../trial79/RESUME.md). A black screen or unresponsive system belongs to that supervised recovery procedure. Do not wait for an automatic reset to end a healthy session.

This calculation cannot establish model integrity, real kernel fusion correctness, large allocation behavior, speed, energy use or first-text latency. Those remain separate checks for each client.
