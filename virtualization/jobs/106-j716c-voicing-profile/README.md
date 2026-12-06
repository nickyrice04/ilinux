# Job 106: the capped voicing profile in an isolated PipeWire graph

Checks the capped voicing profile (`tools/usb1-omarchy/speaker/voicing/`, reasoning in
`research/j716c-speaker-voicing-study.md`) as far as a VM can. The method is the one M1 used on
December 5 for the −24 dBFS cap: a PipeWire 1.6.11 graph with no sound card. Here it runs in the
network-isolated ARM64 build VM, inside the kit v9 root.

```bash
python3 -I -B virtualization/jobs/106-j716c-voicing-profile/run-host.py j716c-voicing-vm-<n>
```

## Inputs

| Share or file | What |
|---|---|
| `v9root` | job 104's `omarchy-v9.cpio.zst` (pinned by its recorded digest) |
| `job/make_voicing_profile.py` | the tool, copied at launch |
| `job/voicing_graph_check.py` | the check, run as the desktop account under the root's Python 3.14 |
| `job/wiring.json` | the wiring record of speaker preflight run v6: this Mac's lane map from the kit's device tree (private; stays under `build/`) |

Each PipeWire instance has its own runtime directory, WirePlumber (under `dbus-run-session`, as in the
preflight), and a six-channel null sink named like the protect stage's input. There is no ALSA
device, no protect stage, no supervisor and no network.

## What it checks

1. **Generator.**
   - speakerguardd's own `gen.py`, in the root, writes this Mac's file (protect stage plus voicing
     sink) from the wiring record.
   - The tool turns it into stage A. The text before and after the voicing module is byte-identical.
   - The vendor maps unit lanes 0–5 to AUX0–5 (wiring `cbba18ec53f0a442`).
2. **The real plugin.**
   - The profile's voicing module loads with speakerguardd's real `#voicing-6ch` LV2 plugin.
   - The six ceilings are in the live graph.
   - Each slider position, set with `wpctl` as the desktop and the staged tool do, reaches the
     plugin's `volume` control as `0.35 × slider`.
   - The control value is read from the filter graph's log of every control write. `pw-dump`'s Props
     keep a snapshot of this control, which speakerguardd's own README notes.
   - With no published parameters in a VM, the plugin renders silence. Its audio is therefore not
     checked here; the test plan's isolated render on the Mac does that.
3. **The stand-in, on recorded audio.** The same profile text, with the plugin replaced by builtin
   gains, plays a stereo test signal into the null sink, and the sink's monitor is recorded:
   - **Mapping:** slider 1.0 and 0.5 give gains of exactly 0.35 and 0.175.
   - **Ceilings:** a 997 Hz ramp to 2.0 peak, in both polarities, peaks exactly at each lane's
     ceiling. All 96,000 frames match the clipped input within 1.5 × 10⁻⁸, and nothing below the
     ceiling changes.
   - **Bass trim** (optional, at −6 dB here): the woofer shelf matches the RBJ shelf within 0.03 dB
     at 40, 80, 150, 300 and 1,000 Hz.

## Results, December 6

Seven runs, `build/j716c-voicing-vm-1` to `-7`. **Run 7 passed** all 15 checks
(`VOICING_PROFILE_CHECKS_PASSED`).

Runs 1–6 stopped on the harness's own mistakes, each fixed in the next run:

| Runs | Problem | Fix |
|---|---|---|
| 1 | The check matched only single spacing in `sgv2.stage = "protect"`, but the vendor aligns it. The tool had the same weakness. | Both now match any spacing. |
| 1–2 | The isolated config lacked `core.daemon`. | Added. |
| 3–4 | The isolated config lacked `module-access`, so clients were never granted permissions. | Added. |
| 5 | Without a session manager, no node gets ports. | WirePlumber runs in each instance. |
| 6 | Stale `pw-dump` snapshot (see above). | The check reads the filter graph's log instead. |

Run 6 also showed that PipeWire 1.6.11 does not expose the EBU R128 meter's output values. The
meter passed audio exactly, but its readings were not available, so the tool's meter option was
removed.

| Check | Run 7 |
|---|---|
| Protect stage byte-identical (9,364 bytes before the voicing module, 3 after) | pass |
| Vendor lane map, wiring `cbba18ec53f0a442` | pass |
| Real plugin loads; ceilings live at ±0.412098 (woofers) and ±0.146218 (tweeters) | pass |
| Slider 1.00 / 0.80 / 0.50 / 0.20 / 0.05 / 0 → control 0.35 / 0.28 / 0.175 / 0.07 / 0.0175 / 0 | pass |
| Recorded mapping 0.350000 and 0.175000 | pass |
| Ceilings −7.70 and −16.70 dBFS exact, both polarities, frame match ≤ 1.5 × 10⁻⁸ | pass (6 lane checks) |
| Tweeter lane level below and at its ceiling | pass (2) |
| Bass trim against RBJ | pass |

## What it cannot check

- The plugin's audio with this Mac's parameters. That needs the Mac's published parameters and its
  device tree, so it is part of the test plan's isolated render.
- Anything acoustic.
- The protect stage, the lease and the cutout path. The profile does not touch them; the check only
  confirms that their text is unchanged.
