# Qwen4 replay on the native Apple GPU

The exact Mac manifest pins the public [MLX checkpoint](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ8e-mtp/tree/a6ecad024f2202ba0f0969d5f98d2e4498494619). The download includes 13 weight shards and nine data files. No downloaded model code is used. The decoder comes from the same local Eyelinux revision as the Mac measurements. It runs text only and skips the vision, MTP and long-context retrieval parts. The 2,048 position limit includes output.

## What counts

Only the audited public checkpoint tests describe trained inference. The generated MoE model checks plumbing, and `ops.py` exercises the larger layer shapes with generated weights. It checks complete outputs for finite values, plus norms and sparse numerical samples against a CPU control. None of those small tests establish language quality. The production path must separately pass exact known-answer and stop checks. Matched questions, synthetic tokens and prefix protocols have different meanings. Four requests combined never count as one interactive request.

## Local files

- The transfer uses pinned HTTPS byte ranges. A partially transferred file stays in the ignored staging tree. Each file is hashed and made read-only before publication. A complete pass over the published directory in [verified.py](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/verified.py) checks every hash and tensor extent again, then records file identities. Future uses check those identities and reject drift.
- The Linux CPU environment is the upstream MLX 0.32.3 package. The Apple GPU environment uses the separate [Omarchy MLX release](https://github.com/joshuaswarren/omarchy-mlx/releases/tag/v0.7.56) for CPython 3.14 on AArch64. The wheel digest is `24ca7106debc543ab1cbcbc673a3cade1b3c342693b7d56d23ceb0c7b2adb9a0`. Both run mlx-lm 0.32.0. The GPU backend differs from Metal.
- Local weights live under `~/eyelinux/build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp`. The lab runtime and wheel artifacts live in `~/eyelinux/build/night`. There is no system install. The resource guard uses the normal stock policy. No clocks, fan curves, GPU memory settings or boot parameters are changed.
- Test records are local and use fixed inputs. The CLI passes no question on the command line, puts no user data in the lab reports, disables core storage, uses only the local data codec and never calls tools from generated text.

## Measuring changes in isolation

The lab codes identify implementations. **b4** uses the Linux base, **c1p4** submits work earlier and uses the wheel's recurrent and reduction primitives, **x2p2** adds the exact 8-bit projection and **a2p2** tests trace replay. **i1p2** combines these with prefill scheduling and the selected one-layer decode and two-layer prefill intervals. These code names apply to the lab only. The installed client selects its tested defaults internally.

The selected [8-bit shader](../q8/experts.comp) is path 3. The [prefill shader](../order/routes.comp) processes a single route per group in an order obtained by sorting expert indices. A permutation changes the order of independent jobs only. It writes each result at its original index before combination. The [compiler helper](../tape/config.cpp) requests the public C++ no-simplification mode. The [static sections](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/capture.py) take the recurrent state and current activations as explicit inputs. Rotary offsets, growing attention caches and lexical access stay outside. All three modules are loaded only in the isolated worker. No user prompts, generated text or traces of a user's conversation become persistent caches.

## Rechecking the results

From the project directory these programs read the saved, fixed tests and regenerate local aggregate reports. They do not run the model or modify the checkout. Use the checkout and local results from this visit.

~~~sh
python3 -I -B overnight/qwen/score.py
python3 -I -B overnight/qwen/tuning.py
python3 -I -B overnight/qwen/qualify.py
python3 -I -B overnight/qwen/replication.py
python3 -I -B overnight/qwen/expense.py
~~~

The model transfer, build and active-test wrappers were for this one supervised visit and have an expiry. The installed clients and read-only validation programs are separate. If the MLX ABI, Python, device, compiler, decoder or checkpoint changes, requalify extensions and model outputs before updating pins. Bypassing a failed check would invalidate comparisons.
