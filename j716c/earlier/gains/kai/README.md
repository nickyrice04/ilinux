# ARM matrix instructions on this M5 Max

## One missed feature

This concerns the local CPU build of llama.cpp. The headline 18-thread FMA test uses a different program and NEON instructions. The daily Qwen client uses a different inference engine.

When the original llama.cpp checkout was configured, the SME execution probe faulted. On this GCC 16.1.1 build the original function calls `__arm_get_current_vg` without saving the AArch64 link register. The call overwrites the caller's return address. The final `ret` jumps back into the function after the call. Each pass advances the stack until a register store hits unmapped memory. The old system crash record agrees with this explanation. No saved crash dump or user context is needed to reproduce the code generation.

[feature.py](feature.py) compiles the unmodified probe to assembly only. To run an executable it first requires the compiler output to save and restore both the frame pointer and return address. With `-fno-omit-frame-pointer -mno-omit-leaf-frame-pointer` the probe passed on every CPU at both optimization levels. See the generated assembly and counts. This workaround applies to this compiler and source. No system flags were changed. The separate non-streaming SVE probe was left alone.

## Experiment

* Keep the exact original GGUF, tokenizer, llama.cpp commit, backend ABI, metadata checks and CPU-only inputs from [the generated network test](../apps/decode.cpp). Keep the Qwen model and all private prompts out of the comparison.
* [Build](build.py) private CPU libraries with disconnected CMake. The assembly workaround is local to this experiment. The original library is the control. A clean rebuild with the SME feature and no KleidiAI isolates build changes. Two other libraries use the [Arm v1.24.0 release](https://github.com/ARM-software/kleidiai/releases/tag/v1.24.0) with and without matrix dispatch. The optional library requires its own [llama.cpp build setting](https://github.com/ggml-org/llama.cpp/blob/61881b1f7f0b13d9e46d561fc25afcd6bbaec479/docs/build.md). Merely fixing a feature test does not turn the library on.
* [Observe](observe.h) which module supplied the CPU implementation and which kernel the backend selected. Require the chosen CPU library to resolve to the expected inode. Verify the three runtime-detected shared matrix units for the accelerated case. Reject a fallback that reports no kernel.
* [Check output](measure.py) independently of speed. All runs reject nonfinite logits. For numerical comparison, a separate pass feeds the same token sequence to each implementation. It checks all 128,256 scores at every position and records the fraction of top predictions that agree, the lowest cosine similarity and the highest relative L2 difference. This keeps a single swapped prediction from changing all subsequent inputs. The reference scores stay in a temporary directory in the local runtime filesystem and are discarded after each series. Continuous timing on fixed inputs uses no reference file. A changed output does not qualify as a lossless speedup.


## Full-vocabulary comparison

All three forced-input checks preserved every top prediction in every variant. The clean build matched the original scores exactly. The repacked NEON and SME2 variants changed the floating-point scores. The maximum relative L2 difference below is the largest Euclidean distance between the two output vectors divided by the length of the reference vector. These checks say nothing about answer quality, sampling from the distribution, other model weights or longer contexts. The short runs share their input, so their counts are kept separate.

| Workers | Prompt × independent sequences | Positions | Top prediction, SME2 | SME2 worst relative L2 | NEON worst relative L2 |
|---|---:|---:|---:|---:|---:|
| 12 | 128 × 2 | 66 | 66/66 | 0.000964 | 0.000721 |
| 18 | 512 × 3 | 195 | 195/195 | 0.000872 | 0.000791 |
| 3 | 128 × 2 | 66 | 66/66 | 0.000927 | 0.000721 |

The accelerated binary also ran with its SME path turned off. It selected the NEON variant for the tested Q4 operations. A kernel being callable is only the first check. End-to-end time includes weight preparation, prompt processing, generation and cleanup.

## Can assignment to the three CPU groups make matrix acceleration faster?

In three blocks of six launches, each launch evaluated a 1,024-position prompt and 32 steps on the same generated inputs. All placements were checked from the masks the OpenMP runtime reported. The six-worker interleaved case, for example, selects two CPUs in each group. The original 12-worker control is a known efficient configuration, and this trial varies the algorithm and placement together. To isolate the library, use the equal-thread comparisons below.

| Algorithm and placement | Setup | Prompt positions/s | Steps/s | Elapsed | Finish + 7 s | 18 s |
|---|---:|---:|---:|---:|---:|---:|
| Original, 12 free | 0.220 s | 636 | 134.6 | 2.092 s | 132.9 J | 211.0 J |
| SME2, 3 interleaved | 0.585 s | 368 | 71.7 | 3.839 s | 137.5 J | 199.6 J |
| SME2, 6 interleaved | 0.620 s | 447 | 80.1 | 3.357 s | 136.6 J | 202.3 J |
| SME2, 12 in three groups | 0.652 s | 627 | 111.4 | 2.618 s | 134.9 J | 207.1 J |
| SME2, 12 interleaved | 0.669 s | 715 | 112.2 | 2.404 s | 128.2 J | 202.4 J |
| SME2, 18 interleaved | 0.596 s | 824 | 116.7 | 2.186 s | 130.4 J | 206.4 J |

The 18-worker matrix option processed this prompt 29.6% faster in paired comparisons with the 12-worker original. Setup increased and generation slowed. Overall, time increased by 2.5% and equal-time energy decreased by 1.1%. The three-worker case demonstrates why matching workers to the number of shared matrix units gives an incomplete picture. Other work still runs on the CPU cores.

## Is it worth switching at the same thread count?

In a two-block worker screen, I tried 3, 6, 9, 12 and 18 workers, including CPU sets spanning the three groups, with 512 prompt positions and 96 steps. Total time ranged from 2.35 to 3.99 seconds with SME2. The 12-worker original took 1.70 s.

For the stronger comparisons I kept worker count, forced input sequence and default thread placement identical within each test and used four complete blocks. The 18-worker job prioritizes prompt processing, with two 1,024-position prompts and 16 steps after each. The 12-worker job evaluates 256 positions followed by 256 steps. “Clean” uses the repaired CPU probe without the KleidiAI library. “Packed NEON” and “SME2” are two separate, verified dispatch paths using that library.

| Case | Library | Setup | Prompt positions/s | Steps/s | Elapsed | Finish + 7 s | Equal time |
|---|---|---:|---:|---:|---:|---:|---:|
| 18 workers | Original | 0.238 s | 809 | 77.2 | 3.237 s | 188.1 J | 273.4 J / 20 s |
| | Clean | 0.236 s | 807 | 70.6 | 3.267 s | 189.3 J | 273.6 J |
| | Packed NEON | 0.286 s | 793 | 31.8 | 3.913 s | 206.0 J | 285.2 J |
| | SME2 | 0.611 s | 777 | 36.8 | 4.152 s | 202.9 J | 279.4 J |
| 12 workers | Original | 0.231 s | 835 | 161.3 | 2.161 s | 160.5 J | 236.9 J / 18 s |
| | Clean | 0.245 s | 743 | 160.2 | 2.219 s | 160.0 J | 236.1 J |
| | Packed NEON | 0.297 s | 703 | 79.5 | 3.891 s | 201.1 J | 262.3 J |
| | SME2 | 0.630 s | 873 | 74.5 | 4.409 s | 210.9 J | 267.4 J |

The SME2 path increased end-to-end time **28.1% and 103.0%** and increased equal-time system energy **2.2% and 13.4%**. Setup is one contributor. In the 12-worker runs, the median 99th percentile step also rose from 6.45 to 33.66 ms. Packed NEON slowed down too. These comparisons evaluate this integration on a particular model. They do not imply a hardware limit for large dense matrix operations.

Across the 66 launches in the four timing studies, the top token sequence hashes agreed within each study, while the score hashes varied. I retained the compiler reproducer and private builds for reference. The installed application libraries, model files and CPU compiler flags were left alone.
