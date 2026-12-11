# Capped voicing profile for the J716c speakers

`make_voicing_profile.py` turns speakerguardd's generated speaker file into the iLinux capped voicing
profile. The reasoning and all the numbers are in
[`research/j716c-speaker-voicing-study.md`](../../../../research/j716c-speaker-voicing-study.md).
The next sitting's steps are in
[`research/j716c-speaker-voicing-test-plan.md`](../../../../research/j716c-speaker-voicing-test-plan.md).

## What it changes

Only the voicing sink (`sgv2.stage = "voicing-pre"`). It works on the generator's full file
(protect stage plus voicing sink) or on the voicing module alone:

- **Volume:** in `capture.volumes`, `max = 1.0` becomes `max = s_cap`. The slider then reaches the
  chain's volume input as `s_cap × x`, so the chain voices each position as macOS voices that
  loudness.
- **Ceiling:** a builtin `clamp` on each unit lane after the chain, and after any vendor lane trim.
  Woofer lanes 0–3 and tweeter lanes 4–5 get their own ceilings.
- **Tag:** `ilinux.voicing.profile` on the sink's properties, and a comment before the module.

Everything else is left as the vendor wrote it: the protect stage, the sense, the lease, the cutout
path, the node names and the tuning blob. The result is refused if the text outside the voicing
module would change, if the voicing module holds the protect plugin, if the volume mapping is not
the vendor's, or if the text is already a profile.

## Stages

| Stage | `s_cap` | Woofer ceiling | Tweeter ceiling | Qualified by |
|---|---|---|---|---|
| A | 0.35 | −7.7 dBFS | −16.7 dBFS | ladder −20 dBFS step (December 5) |
| B | 0.45 | −5.2 dBFS | −11.9 dBFS | ladder −12 dBFS step |
| C | 0.575 | −3.7 dBFS | −9.3 dBFS | `ladder --full` −6 dBFS step |

Run ladder steps on the vendor's uncapped sink (profile off). The ladder sets the slider to 100 %,
and with the profile on that would no longer be macOS's 100 %.

## Use

```bash
python3 -I make_voicing_profile.py --curve --stage A
```

```bash
python3 -I make_voicing_profile.py --stage A VENDOR.conf PROFILE.conf
```

Options:

- `--bass-trim-db -3` adds a woofer low-shelf cut, as an A/B probe only.
- `--s-cap`, `--woofer-ceiling-dbfs` and `--tweeter-ceiling-dbfs` override a stage's values.

## On a running system: `ilinux-speaker-voicing`

```bash
sudo python3 -I -B ilinux-speaker-voicing apply A   # stage A, for this boot only
sudo python3 -I -B ilinux-speaker-voicing revert    # speakerguardd's own voicing again
python3 -I -B ilinux-speaker-voicing status
```

As on December 5, a capped generator, for one boot:
- `apply` bind-mounts, read-only, a wrapped copy of speakerguardd's generator over
  `/usr/lib/speakerguardd-v2/gen.py`. The copy is the vendor's own file, byte for byte, plus a
  wrapper that passes its speaker graph through `profile()`. speakerguardd then generates the
  capped graph itself, every time it regenerates in that boot (a supervisor restart, a seat change,
  a wake), and refreshes the session as it always does.
- `apply` checks before it touches the live graph:
  - the generator and this tool are the pinned versions;
  - a speaker graph is armed;
  - a scratch generation with speakerguardd's own self-check carries the profile, and its protect
    stage is the live graph's, apart from the profile's comment.
- Only then does it run `speakerguardd-provision activate`. Any failure unbinds and regenerates the
  vendor's graph.
- A graph the profile refuses (no voicing stage, or a changed protect stage) fails the generator:
  speakerguardd writes no graph, and the kernel keeps the speakers locked.
- Stage A only: B and C wait for the ladder's −12 and −6 dBFS steps.

Tests:
- `test_speaker_voicing.py`, offline, with a fake bind mount and generator.
- VM job 112 (`virtualization/jobs/112-j716c-speaker-voicing-bind/`): a real read-only bind over the
  real generator in the kit's root. This Mac's graph comes out exactly as `profile(..., "A")`; the
  WirePlumber file is unchanged; a graph with no voicing stage fails the generator; the unbind
  brings the vendor's output back.

The sitting's steps: [`native/boot/26b131-speaker-sitting-v10.md`](../../../../native/boot/26b131-speaker-sitting-v10.md).

## Tests

`python3 -I test_voicing_profile.py` runs offline, with the standard library only. VM job 106
([`virtualization/jobs/106-j716c-voicing-profile/`](../../../../virtualization/jobs/106-j716c-voicing-profile/))
runs the tool on the vendor generator's real output. It loads the result into an isolated PipeWire
1.6.11 graph, with the real voicing plugin and with a stand-in, and measures the slider mapping, the
ceilings and the optional parts on recorded audio.
