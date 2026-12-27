# Verification and limits · overnight through December 22

[Report](README.md) · [Next decisions](NEXT.md) · [Log with attempts](TRACKER.md) · Lab design

## What was checked

| Recheck | Result | Meaning |
|---|---:|---|
| [Saved result replay](replay.json) | 55/55 | The named checkers regenerated exactly the recorded JSON from their local inputs. This replays evidence, without repeating the measurements. |
| [Fixed test list](selftest.json) | 486 tests, 38 suites | No skip or expected failure accepted in this list. No general discovery. These tests overlap the component reports. |
| Worker receipt check | 76/76 assignments | Each assignment has a distinct task and dispatch, a completed successful status, an admitted Claude Opus 5.6 runtime and xhigh effort. Includes follow-ups. The count includes repeated assignments to the same reviewer. |
| [Tool access](tools/README.md) | Two matching proofs | The same local Craft Anything 0.7.0 operation ran from Codex and Claude through a restricted standard-input/output process. The tool picker lacked a direct connection. REA was unavailable. |
| Two Apple builds | 22/22 original counts | Static driver relationships. The follow-up accounts for three differences on the second build. No execution of Apple binaries or claim about live policy. |
| Private release | 26/26 candidate files | The checker and window can be reconstructed. The ten changed files in the inert archive match the review. The live project intentionally differs. The archive is **not an installer**. |

The [source identity check](dayone/identity.py) compares the original checkout with the bases of the candidate changes. A pass is expected while the reviewed-release check still rejects that same checkout. One asks if a change can be prepared. The other asks if the exact new files are already in place.

The team’s model receipt check now stops on a mismatched task or dispatch even if the model and final status look correct. It also rejects duplicate JSON fields. The 11 fault and control tests use archived data only. Codex coordinated the work, integrated the candidates and handled direct model work. The earlier tests define the original runtime checks.

## One command to check this review

From the project root, run `python3 -IBS summit/system/review.py`. It checks the frozen evidence and test lists, all assignment identities, candidate source files, the inert release, local links and both report views. The short check reads existing results. Add `--replay` to regenerate the measurements’ summaries and run the fixed tests, or `--json` for a concise machine-readable result. Use the limits below for the longer replay.

A passing [review](review.py) requires the expected ten differences in the checkout, including the older executable and the missing helper. It also reconstructs all 26 paths as they would be in the candidate. If the checkout has changed since December 22, this historical comparison stops, even if it changed for a good reason. Check the release instructions separately. Neither mode checks the installed desktop or permits deployment. The [16 review tests](tests/test_review.py) are separate from the fixed component suite. I also reran 15 [lab control tests](tests/test_lab.py), 29 [energy tests](energyreview/test_energy.py) and 10 dock watcher tests. These use disposable scratch files, so they stay out of the read-only replay.

## Reproduce from this directory

These commands use the original local tree and its private evidence. Their fixed lists omit arbitrary test discovery, system settings, live devices, personal applications, network operations and new hardware trials. The two main readers launch only named Python checkers with caps and audit hooks. The hooks detect accidental access and are not an OS isolation boundary. The hashes check local consistency. They cannot establish provenance on their own.

```bash
set -euo pipefail
review_eyelinux_receipts() {
    taskset -c 1 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- timeout 240 python3 -IBS "$@"
}
review_eyelinux_receipts review.py --replay
review_eyelinux_receipts tests/test_review.py

# Individual checks when investigating a discrepancy
review_eyelinux_receipts replay.py | cmp - replay.json
review_eyelinux_receipts selftest.py | cmp - selftest.json
review_eyelinux_receipts dispatch/audit.py
review_eyelinux_receipts dayone/identity.py
review_eyelinux_receipts checks/release/pack.py
review_eyelinux_receipts report.py | cmp - index.html
```

A comparison against a later changed checkout or an absent private reference may stop. Preserve the original receipts and compare the reasons. Do not regenerate evidence just to make the checks accept new code. Tests that create private scratch files, compiled guests, live measurements and the optional Moonshine tokenizer case are outside this fixed suite. The neural runtime report records the skipped case.

## Boundaries and exceptions

* The permitted live work was short CPU-only comparisons on AC. The parent and guests checked the running kernel, lock, temperature, power, memory pressure, input versions and task cleanup. CPU compilation, offscreen rendering, private software audio graphs, in-memory device simulations and reading previous logs do not verify a display, headset, microphone, GPU, Neural Engine or video codec. There was no live installation, changed fan or power policy, reboot, suspend or new local-model run in this overnight phase.
* **The journal had 53 process failure records** in the session window starting at 01:22 EST. The aggregate query used the process name, signal and presence of a stored-core filename. None contained a stored-core filename. There were 41 pactl file-size stops, five GIO aborts, two Node traps, one gated abort, one batched Craft abort, one curl and one Git file-size stop, and one bench segmentation fault. Attribution of the Git entry is uncertain. This count concerns individual processes. The earlier desktop incident is [separate](../resilience/README.md).
* Two early private audio readiness runs account for the 41 pactl entries. The [corrected transport](checks/GRAPH.md) was retested. [GIO](openpath/README.md), [Node](webtiming/README.md) and [window](idleapp/README.md) trials exposed restrictive test limits. The change to single-function Craft calls avoided the batched failure. The first vector attempt was withdrawn after the benchmark fault. The corrected functions were exercised with optimization, guard bytes, negative strides and undefined-behavior instrumentation. This does not certify all untested formats or code paths.
* Some delegated reads, edits and public source downloads missed the requested CPU or memory wrappers. Earlier GPU scheduling metadata scans used 256 MiB instead of 128. A [storage reviewer](syncpath/README.md) read the kernel configuration, and a [release fixture](releaseaudit/README.md) made 12 metadata calls on the real shared mount before correction. A [window reviewer](workspacereview/README.md) briefly started an additional helper and stopped it before it returned results. The [I/O reviewer](ioforeground/README.md) reported temporary copies of the media tree totaling about 815 MB in /tmp, removed immediately. One model run hit the CPU cap. These departures are separate from the accepted timed trials.
* Earlier attempts and refusals remain in their component folders. Examples include the two thermal start refusals, an excluded timing block, a pilot that rejected the runtime and a cache repair that changed extra bytes. They are not additional successful samples. The final mixed CPU comparison completed all 16 scheduled runs. The second build comparison retained two preliminary harness refusals before training and completed all 32 scheduled measurements. The command timeline analysis is exploratory.
* No new external disk image, proprietary code or user capture was uploaded for the comparisons. Apple restore components, pre-existing local samples and public source are distinct evidence. The [video review](video-review/README.md) used captions and public preview frames when the full stream returned 403. The M3 result is a reported external result, with no matched M5 or Qwen speed estimate.
