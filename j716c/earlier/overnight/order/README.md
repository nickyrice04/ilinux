# Scheduling the Qwen4 experts

The omission of a materialization in the base [8-bit projection](../q8/README.md) was the largest arithmetic win. This follow-up explores the smaller cost of fetching a weight row when different input positions use the same expert. It is local to this model and runtime.

For 32 or more active positions, [the adapter](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/schedule.py) sorts the selected expert numbers once per layer and 512-position chunk. It passes the permutation to all three projections. The [shader](routes.comp) resolves every workgroup to its original route before reading features or writing output. The first projection reads the shared input for that token. The down projection reads the result for that specific route. This keeps the model's original top-eight sequence, scale, bias and per-feature arithmetic. The client only uses tile 1. It clears the temporary index views after the down projection or on reset.

The [build script](build.sh) uses a checked copy of the original C++ adapter and adds a seventh Vulkan binding. The builder validates every fixed shader with spirv-val. All 14 generated shapes matched the direct implementation, including an offset view, repeated extreme expert IDs, and a 513-position input spanning two chunks. The full model then repeated 39, 127, 4×127 and 511 positions in both orders. Each complete vocabulary vector matched. Median prefill dropped by 3–5% in these small tests. Larger tiles were slower in both directions and excluded. See [qualified results](../results/qualified.json).

## Reusing the decode graph

The separate [compile helper](../tape/config.cpp) requests the wheel's no-simplification mode in the worker. The [trace](https://github.com/nickyrice04/eyelinux/blob/main/ai/qwen/capture.py) contains fixed operations. Each step supplies its own activation, rolling convolution and recurrent state. Changes to the attention length remain dynamic. The trace never calls a tool or reads a file. The ordinary lexical table lookup happens before the static graph. No persistent graph of any conversation is stored.

On the trained model, twelve forced positions supplied the same 248,320 scores each time for the direct and replayed paths. Forcing extra compiler optimization gave 57.05 tokens/s versus 57.17 in the unchanged mode on the 32-output screen. Disabling wave scheduling reduced the rate to 51.76. Both experiments were confined to their own worker processes.
