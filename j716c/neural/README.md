# Neural Engine: a general way to run models, and what blur costs · December 23, 2026

**What it is.** A command, `neural`, and a small Python library. They take an ordinary ONNX file, compile it for the engine and compare
a simulation with the processor's answer. Only then does it run on the engine. On any refusal, error or mismatch the
processor answers instead, and the tool says which one ran and why. Nothing changes for the owner until a program uses it.

    neural check model.onnx --size x=1,3,256,256      where it runs and why, how exact, how fast, a rough power estimate
    neural run model.onnx --input x=picture.npy       also: neural list, neural forget all, neural status

**Background blur is not worth moving to the engine for calls.** It is right and fast there, but the laptop draws more.
Watts are for the whole laptop above rest (about 8.8 W, screen on), the middle of 6 alternated passes (3 at full speed).

| Blur, 256 x 256 | Engine | Processor, 1 core | Graphics |
|---|---|---|---|
| 30 a second: extra power | **2.38 W** (2.09 to 6.65) | **0.50 W** (-0.58 to 0.85) | 0.95 W (0.00 to 3.14) |
| 30 a second beside a video encoder, 4 passes | 2.92 W | 0.54 W | 1.12 W |
| Time for one picture; processor time in it | 0.70 ms; 0.24 ms | 1.35 ms; 1.60 ms | 1.88 ms; 0.26 ms |
| 120 / 360 a second, 4 passes each: extra power | 2.9 / 4.1 W | 1.8 / 7.3 W | 3.0 / 16.3 W |
| Full speed: pictures a second; energy each | **1627; 4.8 mJ** | 781; 16.4 mJ | 1211; 28.3 mJ |
| Mask overlap with the 32-bit model, 24 photographs | 0.999, worst 0.980 | 0.999, worst 0.974 | 1.000, worst 0.992 |

**Why.** After each request this kernel keeps memory and the chip's interconnect fast for at least 32 ms. At 30 a second they never slow
down: raised in 109 of 109 looks, against 0 of 109 with the processor doing the work. That fits the extra power but was not proven by
switching it off. Single answers cost about 0.1 J each (1, 5 and 10 a second). The engine pays for long stretches of work, or for
models that need more than about 8 ms of processor time per answer. That rule comes from one small model.

**Reading text from the screen** went to the processor instead (`copy-text`): on the engine its detector gave the simulated answer bit for bit, but loading takes
116 ms and one answer about 21 ms, against about 50 ms for the whole job on the processor. The compiler (vane) refused the recognizer at its attention block.

**Idle.** No service and no polling. The driver turns the engine off 2 s after the last answer; programs stay loaded while the
process lives, and the next answer after a pause takes about 14 ms.

**Install.** `./apply.sh` (no root), `./check.sh`, `./undo.sh`. 172 MB in `~/.local/share/neural-engine`, one link in `~/.local/bin`,
1.3 MB per small model in `~/.cache/neural-engine`. Tried in a made-up home folder, not in the real one.

**What can go wrong**
- The first use of a model is slow, about 10 seconds for blur and longer for larger models. The result is stored.
- One process at a time gets the engine; others use the processor. This avoids a known fault of this kernel (report 7437).
- While the camera is on, the tool uses the processor, because the two together are untested. A blur for calls would need that test.
- After an engine error a model stays on the processor until `neural check --again`. A Python update needs a new package.
- ONNX Runtime 1.32 reports each start to Microsoft by default. The tool switches that off, and a test checks it.

**Evidence.** `blur/results` (all power samples; `blur/table.py` prints the table), `results` (every engine session with its kernel lines),
`test` (30 tests on a made-up engine), `sources.json` (origins and licences). Live runs only through `supervise.sh`.
