# Is the Neural Engine a better place to read a document?

**It is worth pursuing as a second processor for repeated work.** Keep the existing Qwen4 35B A3B chat route on MLX and Vulkan. Build a separate, explicit option for a small, supported model. The first things to check are answer fidelity, energy per finished answer, and whether a graphics client stays responsive during prefill. A chat user can care about both time to first text and time until the entire answer is available.

**Overnight update.** Our single-output attention test got correct results from 25 small simulated tiles with selective CPU repairs. Per-tile overhead could easily erase the benefit. The measured improvements to host copies and a future resident block of a supported model look more promising. Nothing in this test changed live inference.

## What the video actually tested

The [M3 Air test](https://www.youtube.com/watch?v=Ok3GlG5YtIg&t=24s) describes a modified laptop and a Gemma E2B summarization workload of roughly 20,000 input tokens. The [reported comparison](https://www.youtube.com/watch?v=Ok3GlG5YtIg&t=276s) covers 30 repetitions. The numbers below are the creator's. The [source record](source.json) identifies the English captions and public thumbnail frames I checked. The full stream returned HTTP 403. I retained counts, timestamps and hashes. I did not inspect private browsing data.

| Metric | GPU | Neural Engine |
|---|---:|---:|
| Elapsed for 30 summaries | 628 s | 220 s |
| Mean per summary, computed | 20.93 s | 7.33 s |
| Displayed battery | 56 → 44% | 43 → 40% |
| Percentage points used | 12 | 3 |

That is **2.85 times as many summaries per unit time** and **a quarter of the reported battery-point drop**. The latter is a coarse gauge reading from different starting levels. Battery rounding, thermals, charging history, reused context, build and warm-up, output lengths and the actual backends are not controlled by anything I could verify. These results give no wattage, generation speed or answer-quality comparison. Treat the line out to 100 repeats as a projection. One latency-sensitive question on a different model can behave quite differently.

[Google's December accelerator comparison](https://developers.googleblog.com/en/run-gemma-4-faster-on-desktop-with-new-litert-accelerators/) is a second reference. A 48 GB M4 Pro under macOS 27.2.1 ran a 16,000-token prompt and about 128 output tokens on Gemma 4 E2B INT4 per-channel QAT. They reported a 1.5× speedup and about 1/13.2 of the energy with LiteRT Core AI relative to LiteRT Metal, without the speculative drafter. That energy covers the SoC above idle. A laptop-battery percentage or our Linux total-system sensor has a different boundary. Keep all three separate.

## What travels to Linux

* **Specialize once and reuse the correct program.** The [LiteRT documentation](https://developers.google.com/edge/litert/next/litert_lm_npu#apple_neural_engine_core_ai) describes an Apple-only dispatch path requiring macOS 27 or later. A first compilation on M4 is quoted at around 27 s for the 4K model and 149 s for the version with five context sizes up to 32K. A precompiled format still has a first-use cost. An always-on helper would also cost memory. Use a bounded session cache and count cold and warm cases separately.
* **Split work where the implementation supports it.** Google's example assigns the text model and drafter to ANE, image encoding to GPU, and audio encoding to CPU. A model file alone cannot provide the macOS runtime on Linux. Do not pass a Core AI package, a GGUF file or our MLX weights to an H17 loader. Vane expects a supported graph and exports different programs and surface layouts.
* **Keep attention and memory transfers bounded.** Google's plugin tiles attention. Linux's [long-context candidate](https://github.com/nickyrice04/eyelinux/blob/main/ai/efficiency/slices/README.md) also bounds intermediate arrays, in this case via row slices of sparse attention. Those approaches share a goal but use different algorithms. Separately, the Vane host change avoids remirroring old key and value rows on every 32-token step. A copy optimization cannot make the attention calculation itself linear.
* **Qualify the route before using it.** A [J714c report](https://github.com/aurora-silicon/vane/pull/215) and the [J775c results](https://github.com/aurora-silicon/vane/pull/216) are unusually close Linux references. Both use T6050. Neither establishes a safe J716c firmware transition. A [program-switching hang](https://github.com/aurora-silicon/linux/pull/7437) remains relevant. No device operation has been scheduled.

## The newer Linux comparison

The [Vane evidence table, lines 116–117](https://github.com/aurora-silicon/vane/blob/68a4d9b35b80f5f9ee65095b3007af8695be269f/Vane/Spec/EVIDENCE.md#L116-L117) reports a Mac Studio with an M5 Max, kernel `7.3.0-studio-m5-924a852b9434`, H17 with capability flags 3, external surfaces, all programs resident and zero swaps.

| Model | Compiled chains | HWX size | Prompt rate, 32-token blocks | Greedy generation |
|---|---:|---:|---:|---:|
| Qwen2.5 0.5B INT8 | 54 | 819 MiB | 1,374 tokens/s | 39.02–39.97 tokens/s |
| Qwen3 1.7B INT8 | 62 | 2,994 MiB | 463–484 tokens/s | 17.53–18.29 tokens/s |

The 1.7B report checked four real-weight chains against the simulator and generated answers on four prompts. It does not establish 16K or 20K prompt performance, laptop energy savings, or superior speed or quality versus our 35B model. Neither the model nor the CPU and GPU baselines match the Air test. These results do establish that Linux can run substantial H17 programs on the same SoC family.

Our [compiler and simulator](../neural/README.md) use the existing f5eba5d checkout. The [comparison with the evidence revision](https://github.com/aurora-silicon/vane/compare/f5eba5db076ec58986250dabe2fd2e606942c3b6...68a4d9b35b80f5f9ee65095b3007af8695be269f) changed documentation, ownership and evidence pins only. The new evidence file's SHA-256 is `58d554f937177a421373ff308fbd799b141940cd72e4ad0b3ad26461054c6c5c`.

## What would change the recommendation

1. Qualify one tiny program on this exact J716c with the owner present. Keep the [device gates](../../ane/qualify/README.md) and [program-lifetime restrictions](../accelerator/README.md). Stop on any disagreement. A usable recovery plan and a separate review of the switching fault come before any multi-program trial.
2. Check short, cold and warm answers on a small model with an identical tokenizer, model revision, quantization and policy across backends where possible. Require comparable answers on fresh documents and a new prompt with a shared prefix. Count cache reuse separately. If model formats differ, label the result a product comparison.
3. Use a 16K → 128 workload only after the graph, memory budget and driver support it. Include a second 20K test to anchor the video. Rotate documents to prevent answer replay. Compare table facts, conflicting updates, refusals for absent facts and a scored summary. Record intermediate, total and cache-only runs. Preserve the same safety gates in every arm.
4. Compare responsiveness of a foreground client under load alongside first visible answer, full completion, steady generation, memory peak, thermal delays, fan state and equal-window joules. Record the power profile and starting temperature. Separate system and above-idle figures. Use a crossover order and fresh repeats with recovery. Do not infer savings from fan silence, a single battery reading, or two related power counters.

The M5 Mac does not need to be booted to make progress on any offline step above. The first real J716c test needs a person present because a firmware stall can require a reboot.
