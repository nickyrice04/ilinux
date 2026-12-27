# A bounded Linux route to the Neural Engine

**Keep the current DSH model path.** This project now has a working offline H17 compiler, an addition diagnostic, a full causal attention example and host optimizations ready for review. The [M3 video and M5 Linux evidence](../video-review/README.md) justify a small second model for repeated work if the hardware qualifies. A compiled graph by itself cannot run the 35B model through the Neural Engine. Nothing here opened an accelerator, started firmware, loaded weights, touched an installed launcher or routed a user request.

The single-output H17 study also puts a price on dividing attention into tiny tasks. Even after eliminating almost all retries, the ten synthetic cases left at most 5.13 microseconds per tile for all remaining device work. Two cases favored keeping the entire operation on CPU. Test larger units before considering a new runtime.

## What to borrow from macOS

The [local Craft Anything study](structure.py) used the archived, hash-checked images described in [the inventory](../../mac-reference/README.md). [The structural results](structure.json) retain labels, counts and consistency checks. No Apple executable or implementation is needed by the Linux code.

* The daemon has a connection-aware program lookup, a key incorporating model and bundle, connection cleanup and explicit reference management. The call listings and recovered logic agree on synchronous dispatch for lookup and acquiring and dropping references. The image identity alone does not identify the exact running macOS revision.
* The driver has a core selector with direct selection and stats calls, and program and instance creation paths with explicit handle management. An independent decoder confirmed the five named direct calls. The request path has two indirect calls. We cannot reconstruct the complete scheduler, discover a measured hit rate or deduce when the OS evicts programs from these edges.
* Vane also prepares chains for reuse. Keep the immutable program separate from per-conversation state, reuse programs only within a compatible session, and invalidate on a changed release, target, runtime, weights, shape or manifest. Reusing someone else's KV state or retaining a large speculative pool would work against privacy and memory goals. Start with one session and zero switching. The [build 58 review](../accelerator/README.md) and [unresolved H17 switching report](https://github.com/aurora-silicon/linux/pull/7437) rule out assuming safe load churn.

## What works here

1. The [source manifest](sources.json) pins the CLI dependency closure at [Vane f5eba5d](https://github.com/aurora-silicon/vane/tree/f5eba5db076ec58986250dabe2fd2e606942c3b6). The [archive inventory](listing.json) describes the locally retained Lean 4.35.0 toolchain. Three resumable builds reached 28, 49 and 65 modules using two niced CPU workers. The first direct Main invocation failed. A one-line Lean entry point importing Main uses the compiled module as intended. The original sources are unchanged. We did not build the entire proof suite or conduct a trust audit.
2. [Addition](example.py) uses shape 1 × 4 × 1 × 32, with exactly representable nonzero FP16 values. The first and second compiles produced identical 33,211-byte H17 programs. Each simulation scored all 384 values over three cases exactly. The four LOAD sections matched the pinned build-58 helper byte for byte. The six-file package holds only the seed-zero diagnostic.
3. [Causal attention](attention.py) multiplies Q by transposed K, scales by 0.25, adds a causal mask, applies softmax and multiplies by V. This is an original tiny test with width and sequence length 32. Two independent compiles and simulations agreed on every artifact. The program contains 15 tasks in one 65,751-byte HWX. Three 1,024-value outputs compared to a separately computed double-precision reference had a maximum absolute error of 0.0009765625. All 496 future cells were exactly zero when V was the identity. Altering K and V at position 19 changed later results while the first 19 rows stayed byte-identical. Unmasked controls missed by at least 0.87 at the worst element. A real platform can differ from the simulator.
4. The Linux runtime changes reduce repeated cache traffic and accelerate FP16 checks. The Go program now has a test that runs the actual host chain around a simulated device, using the real Linux compiler and simulator for both the baseline and candidate. Each version executed six cases across two memory modes and blocked all 18 injected NaNs before dispatch. Validation of a 4.13 MB cache input took 0.122 ms versus 2.111 ms with both checks enabled. The first Go log parser misclassified passing tests because of the formatting and an unavailable optional tokenizer. The recheck reports the skip separately.

## Why the diagnostic has its own verifier

The Linux selftest recognizes 0xffff padding and compares complete half-words. A one-byte expectation or an all-padding expectation can score **zero** values and still report zero ULP error. [check_add.py](check_add.py) regrows the input and expected bytes from the original generator, pins the complete package, checks all 128 finite sums and verifies the upstream helper. [receipt.py](receipt.py) checks a saved, cold-build-58 Q2 report against the same absolute package path, helper command, parsed sections, device, firmware transitions, job and activity counters, error lines, status and exact 128/128 log. No execution path exists in this verifier. Its result establishes internal consistency of an unsigned document. It cannot prove the document's origin, the files present at the time of a run or eventual autosuspend. All Q2 examples here are synthetic. The older [staged qualifier](../../ane/qualify/README.md) remains separate.

## Offline reproduction

From this directory on the original development tree, use a single niced CPU for the following lightweight checks. The last check of underlying private compiler products is skipped after retirement of that scratch directory. All files in the upstream checkout stay read-only.

```sh
for t in test_add.py test_receipt.py test_attention.py; do
  taskset -c 1 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IBS "$t" || break
done
python3 -IBS check_add.py
python3 -IBS runtime/delta.py --check
python3 -IBS runtime/fast.py
python3 -IBS runtime/neon.py --check
python3 -IBS runtime/scan_report.py
```

[forge.py](forge.py) is a bounded CPU-only harness for this machine. It takes one explicit phase, for example `timeout -k 6 84 python3 -IBS forge.py --cpu-only attention`. Its private work area is under `~/eyelinux/build/astra-lab/vane-cpu-26B123`. The dedicated scope has 4 GiB maximum, 3 GiB high, no swap, 64 tasks and a short lifetime. The parent checks AC, topology, RAM, temperature, power, process limits and cleanup. A private mount and PID namespace exclude the host's shared storage and device nodes. The compiler runs at nice 19 on CPUs 0–1. The tested sequence used bootstrap once on an empty directory, then build until complete, smoke and attention. Go phases include go-stock, go-delta, go-stage, go-bench, go-fast, go-scan, go-neon, go-pure, go-tune, go-basejoin and go-join. Use a fresh measurement set for additional repetitions. The reports intentionally reject mixtures of different harness versions.

The next hardware question is whether a single authorized cold diagnostic completes, reports exactly one job and returns to idle on this board. A separate approved session is needed for that. A successful addition alone would leave real attention, memory coherency, program lifetimes, useful context, model quality, coexistence with graphics and joules per finished answer open.
