# What the -23 and -36 audio sets change for our installed checks

**Nothing breaks, and no speaker safety verdict changes.** One informational field in `audio.py` turns false when it should be true. A small fix is ready, but it should wait for the audio update itself.

Everything here ran offline on made-up listings, built from each version's own published graph files. Nothing was installed, changed or tried on the Mac's sound.

## Findings

| Installed code | With -23 or -36 | Matters? |
|---|---|---|
| `audio.py status`, field `spatial_output_available` | **Wrong: false** when spatial sound is on. The separate output is gone, and the one speaker output carries it (12 channels in -23, 8 in -36) | No. I found nothing that reads this field |
| Other `audio.py status` fields | Same | – |
| Shift+Mute output switch | Works. One fewer stop, because the second speaker entry is gone. A saved choice of the old entry goes to the speakers | Visible, harmless |
| Volume popup | Works | – |
| `bridge79/media` graph checker | Same verdict as -20 in all four states tested, with or without spatial sound | See "Already true today" |
| `ilinux-speaker-test`, `omarchy-audio-output-sink` | Names, units and telemetry layout they use are unchanged (read, not run) | – |
| `bridge79/media` self-check fields and journal messages | Unchanged (read, not run) | – |

## The fix for `audio.py`

audio.diff adds one small function. Spatial sound counts as available if the old output exists, or if the speaker output carries the mark `sgv2.spatial = true` that -23 and -36 put on it.

| Option | -20 | -23 / -36, spatial on | -23 / -36, spatial off |
|---|---|---|---|
| Installed now | right | **wrong** | right |
| **Candidate: read the mark** | right | right | right |
| Simpler: any speaker output counts | **wrong if spatial is off** | right | **wrong** |
| Simplest: change nothing, know the field is stale | right | wrong, unused | right |

The one-line rule fails because the new versions keep the same output name when spatial sound is unavailable.

**Recommendation: change nothing now, and apply the candidate together with the audio update.** Editing `desktop/audio.py` alone makes its installed-copy check fail (`deploy.py` line 181), and `eyelinux-health` runs that check. So it needs, in order:

1. `deploy.py audio undo`
2. `patch -p1 < system/audiochange/candidate/audio.diff` from `summit/`
3. `desktop/verify.sh`, to refresh the saved hashes in `test-results.txt`
4. `deploy.py audio install`

To go back, undo, reverse the patch and install again.

## Already true today, worth a decision

**The graph checker can't report "protected" while sound is playing, on any of the three versions.** Each version's link code connects the protection stage to the speakers *and* to its silent "hold" output for as long as something plays. The checker calls that `protect-output-split`, which is inconclusive.

- It errs on the safe side, and its [report](../../bridge79/media/graph-review/REPORT.md) says that rule was deliberate.
- I ran the three versions' link code on a pretend graph. Nobody has recorded this on the Mac.
- I didn't change it, because accepting that state would relax a protection check. **Decide this before the live `audio-graph` test, or that test can't pass during playback.**

## Comes from kernel 79, not from these packages

Kernels 71 and later rename the microphone's card from `AppleJ716HPAI` to `AppleJ716Mic`. Two checks only know the old name, so they would report a fault on 79 even after the microphone works:

- **`eyelinux-health`** would say "Device check failed — audio". health.diff accepts either name and still needs both cards with drivers. It is an installed copy too, so it must go through `eyelinux/bin/deploy.py`.
- **`bridge79/media`** would say `sound card missing: AppleJ716HPAI`. **Leave this one for now.** With -20 on 79 the microphone really doesn't work, and this wrong reason is the only thing in that check that catches it. Fix it once it also checks that the microphone is set up.

## Faults that stay refused

- **Graph checker (unchanged), all three versions:** eight faults are still "unsafe". They are two bypass links, two raw users of the speaker card, a tap on the sense signal, a duplicate stage, a mismatched pair and a moved speaker device. A missing sense link is still inconclusive.
- **Candidate:** raw outputs are never offered. A mark on any other output, a value other than `true`, or a hidden, internal or unplugged speaker output doesn't count.
- **Health fix:** still fails if either card or its driver is missing, or for a similar but wrong name.
- **No speaker card:** -23 and later let the sound service start without it. The graph checker then says "powered-down" or "hold", which is not a pass.

## Linux and macOS

- **Agree:** Aurora's code says one speaker entry, with spatial sound inside it, is how macOS does it. I found no Apple page that confirms this, and `summit/mac-reference` has nothing on it.
- **Differ:** no measured comparison. None was possible offline.

## Still needs the Mac

After an audio update, with someone present:

1. Run `audio.py status`. With spatial sound on, the candidate should say true. If it says false, check whether the speaker output shows `sgv2.spatial` in `pactl list sinks`.
2. Compare the speaker and sense device numbers in `/proc/asound/pcm` with 1 and 2. -36 looks them up on each start, but our graph checker has them fixed. If kernel 79 moved them, the checker would wrongly say "unsafe". That is a refusal, not a risk.
3. Press Shift+Mute with a headset connected and check both stops.

## What worked and what failed

- **Worked:** all 24 tests pass: 18 new, plus 6 existing `audio.py` tests run on the candidate. Results. Five deliberate breakages of the fixes were all caught. Both diffs apply cleanly in a dry run.
- **Failed, then fixed:** the first fixture run stopped because the published test data leaves out the speaker model. I filled in `AID41`, which its note names.
- **Not run:** the existing Lua shortcut test, because it starts a program. The deploy steps above were read, not run.
- **Limits:** the listings are built from configuration text, so they show what each version asks for, not what PipeWire did. That the mark reaches `pactl` comes from reading PipeWire 1.6.11 and 1.6.12 source.
- **Outside the CPU wrapper:** small shell tools such as `ls`, `cmp`, `rm`, `pacman -Q` and one short Python text edit. While searching for users of the old name, I also searched your settings folders by file name match, including WirePlumber's saved defaults. I printed no contents from them.

```sh
w="taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --"
$w python3 -IB tests/test_audiochange.py
```

[PROVENANCE.txt](PROVENANCE.txt) lists sources and hashes. To remove this work, delete `summit/system/audiochange`.
