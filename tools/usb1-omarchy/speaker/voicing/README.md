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

How the profile reaches a running system (a boot-local override, as December 5's capped generator
did, or replacing the generated file and restarting the graph session) belongs to the sitting plan.

## Tests

`python3 -I test_voicing_profile.py` runs offline, with the standard library only. VM job 106
([`virtualization/jobs/106-j716c-voicing-profile/`](../../../../virtualization/jobs/106-j716c-voicing-profile/))
runs the tool on the vendor generator's real output. It loads the result into an isolated PipeWire
1.6.11 graph, with the real voicing plugin and with a stand-in, and measures the slider mapping, the
ceilings and the optional parts on recorded audio.
