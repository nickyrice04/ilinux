# J716c speakers: how macOS voices them at each volume, and a capped profile for Linux

December 6, 2026. A study of the MacBook Pro 16-inch M5 Max (J716c, T6050) on macOS 26.6.2
(25G83), with an original proposal for the Omarchy speaker path. Nothing was played on the
speakers, and no macOS setting was changed. Labels: **Confirmed**, **Likely**, **Hypothesis**,
**Unknown**. Measurements were made offline: Apple's own speaker Audio Units were loaded in a test
program with this Mac's tuning and fed test signals, rendering to files only. Apple files, the
values inside them and the renders stay in the private evidence folder (index at the end). This
document records behaviour only.

## Summary

- **Confirmed: macOS changes the speakers' EQ and bass handling with volume.** At low volume the
  woofers get a large bass lift, about +17 to +24 dB at 50–80 Hz above the volume setting itself
  (a flat path would read 0 dB). The lift shrinks as the volume rises, while a high-pass on the
  deep bass rises with it. From about 55 % to 100 % the drive below about 70 Hz barely changes,
  even though the volume adds 16 dB. A four-band compressor squeezes the bass band hardest, and a
  look-ahead limiter caps each speaker lane.
- **Confirmed: on this Mac, Apple's speaker protection unit guards coil temperature only.** Its
  displacement protection is off. Cone excursion is handled by the voicing above, so the voicing
  has to stay in the path at every volume.
- **Likely: Omarchy already runs this voicing.** speakerguardd's generated voicing chain is a
  re-implementation of Apple's chain. Our provisioning compiled it for this Mac: in the December 3
  preflight, and on the Mac on December 5. It takes the desktop slider through macOS's own volume
  law. The community attests parity with Apple's units. We have not yet rendered it against
  Apple's units ourselves on this Mac's tuning; the test plan does that.
- **Likely: the December 5 rattle came from the lab cap, not from missing EQ.** That profile
  attenuated after the voicing and then hard-clipped every lane at −24 dBFS. Replayed through
  Apple's chain at the owner's settings, bass-heavy material clips the woofer lanes on:
  - 3–8 % of samples at −15 dB and 65 %;
  - 15–23 % of samples at −12 dB and 80 %.

  The tweeter lanes never clip, and nothing clips at −24 dB. That matches each report: clean but
  quiet, then "slight rattle", then "near-rattle" with "excess bass".
- **Proposal:** move the loudness limit in front of the voicing. The slider's 100 % becomes
  macOS's volume `s_cap`, so every slider position is voiced as macOS voices that loudness. Keep a
  per-lane ceiling only as a backstop, set to the lane peaks this Mac already reached under
  protection in the ladder. Raise both in stages as the remaining ladder steps pass. The profile is
  generated from the vendor's own file by
  [`make_voicing_profile.py`](../tools/usb1-omarchy/speaker/voicing/make_voicing_profile.py). It
  leaves the protect stage, the lease and the cutout path byte-identical. Job 106 checked it in an
  isolated PipeWire 1.6.11 graph.
- **Next sitting:** a matched-level A/B against macOS with one excerpt, plus an isolated render of
  that excerpt through the live voicing plugin. That render shows where its peaks fall against the
  ceilings, and whether Linux matches Apple's chain on this Mac's tuning. See
  [`j716c-speaker-voicing-test-plan.md`](j716c-speaker-voicing-test-plan.md).

## Where macOS keeps this Mac's speaker tuning

**Confirmed** (files read on this Mac; the evidence index lists them):

| What | Where | Notes |
|---|---|---|
| Tuning folder | `/System/Library/Audio/Tunings/AID41/` | The tuning speakerguardd collects for J716c (`AID41`). It is byte-identical in 25G83 and in the 26B131 restore image. |
| Which graph and preset per mode | `/System/Library/Audio/Tunings/DeviceDSPDatabase.plist`, key `AID41` → `Built-in Speaker` | Every speaker mode at 48 kHz uses one graph. It picks one of three preset strips by the speaker module ID (`spid`). |
| Preset strip for this Mac's speakers | `AID41/DSP/Strips/builtin_speaker_out_general_0.austrip` | Speaker module 0. Provisioning recorded `speaker_id 00000000` for this Mac. Modules 3 and "unknown" share a second strip, which differs. |
| DSP graph | `AID41/DSP/Graphs/builtin_speaker_out.dspg` | A plain-text graph: boxes, wires, and the graph parameters for volume, mute, balance and the volume scalar. |
| Protection properties | `AID41/DSP/Strips/builtin_speaker_out_general.propstrip`, `aid41-aufx-spp3-appl.plist` | Speaker protection settings and its per-unit calibration inputs. |
| Volume range | `/System/Library/Audio/Tunings/Config/AID41.plist` | The built-in speakers' range, −63.5 to 0 dB (CoreAudio reports the same range), and their starting level. |
| Diagnostic path | `AID41/DSP/Graphs/builtin_speaker_out_raw.dspg` | Six channels straight through, no processing. |
| The units themselves | `/System/Library/Components/AudioDSP.component` | ToneMeister, VariableEQ v2, VirtualBass, LoudnessNormalizer, the MeisterStück multiband dynamics, ControlFreak, XTC and SpeakerProtection v3. AudioDSP registers them in-process; they are not listed system-wide. |
| Kernel side | `AppleSN012776Amp` (six amps), `AppleEmbeddedAudio` (`hardware/adt/kext-personalities.tsv`) | The amps run at a fixed operating point. No per-volume tuning lives in the kernel (**Likely**: the graph applies the user volume, and the amp's own volume control has a narrow fixed range in `Config/AID41.plist`). |

## The macOS speaker chain, in order

**Confirmed** order and wiring (graph file). The behaviour column is measured offline, except where
marked.

| # | Stage | Volume-dependent | Behaviour |
|---|---|---|---|
| 1 | Non-finite protection | no | Replaces NaN and infinity. |
| 2 | Loudness normalizer | no | Moves programme loudness toward a fixed target, with a few dB of upward gain and downward compression. Settings read from the preset; the effect was not measured separately. |
| 3 | VirtualBass | no | Adds mostly a third harmonic of deep bass. A 45 Hz tone at −12 dBFS gets a 135 Hz component 26 dB under the fundamental at 50 % volume and 10 dB under it at 100 %, because the fundamental itself is cut at high volume. |
| 4 | Tone 1 (ToneMeister) | yes, takes the volume scalar | EQ. |
| 5 | Volume | yes | The user's volume in dB, one gain per side. Mute and balance sit here too. |
| 6 | XTC | no | Crosstalk cancellation (stereo widening). |
| 7 | Tone 2 (ToneMeister) | yes | EQ. |
| 8 | VariableEQ v2 | yes | Five EQ sets chosen by the volume scalar. The low-volume sets lift the bass most. |
| 9 | Multiband dynamics | indirectly (it sees the post-volume level) | Four bands, linked across channels. The bass band is compressed hardest. |
| 10 | Split | — | Six lanes: left woofers 1 and 2, left tweeter, and the same on the right. |
| 11 | Per-driver ToneMeister | yes | Crossover and per-driver EQ on the six lanes. |
| 12 | ControlFreak, woofers and tweeters | no | A look-ahead peak limiter per lane group, at digital full scale (**Likely**, from its settings; no rendered lane passed −2.4 dBFS). |
| 13 | Speaker protection v3 | no | Closed-loop thermal model with 12 channels of V/I sense and a pilot tone. Displacement protection is off in this tuning. |
| 14 | Ramp | no | Fade at start and stop. Outputs: the six amps and a six-channel echo reference. |

The Linux protect stage takes the place of stage 13. speakerguardd's voicing chain covers stages
1–12.

## The volume law

**Confirmed.** For the built-in speakers, slider `s` (0–1) gives
`dB = −63.5 × (1 − √s)`.

- **The live device:** the speakers' volume read 0.8125 and −6.262 dB, which is this law exactly.
  This was a read-only query.
- **Apple's presets:** the saved volume gain and volume scalar in the speaker strip satisfy this law
  to within 0.001 dB.
- **The configured starting level** is the 50 % point of this law.

CoreAudio's scalar-to-dB conversion property gives a straight line in dB instead (0.5 → −31.75 dB).
The live pair contradicts it, so that property is not what the slider uses. The graph also gets the
scalar itself, which drives the volume-dependent EQ.

| Slider | 6.25 % | 25 % | 37.5 % | 50 % | 62.5 % | 75 % | 81.25 % | 87.5 % | 100 % |
|---|---|---|---|---|---|---|---|---|---|
| dB | −47.6 | −31.8 | −24.6 | −18.6 | −13.3 | −8.5 | −6.3 | −4.1 | 0 |

speakerguardd's plugin uses the same law, so Linux x % gives macOS x %.

- **Confirmed by job 106:** the sink maps the desktop slider cubically to the plugin's volume
  control.
- **Likely, from the plugin's documentation:** the law inside the plugin.

## Per-volume voicing, measured

Small-signal response of the chain (stages 4–12; the normalizer and VirtualBass are bypassed). The
values are relative to the volume law, so 0 dB means "as loud as the volume setting alone", rounded
to whole dB.

Left woofer 1 (the other woofers are the same):

| Volume | 40 Hz | 50 Hz | 63 Hz | 80 Hz | 100 Hz | 125 Hz | 160 Hz | 200 Hz | 330 Hz | 500 Hz | 1 kHz |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 6.25 % | +3 | +17 | +24 | +22 | +18 | +17 | +13 | +8 | −5 | −13 | −21 |
| 25 % | 0 | +14 | +22 | +20 | +17 | +16 | +13 | +8 | −5 | −13 | −21 |
| 37.5 % | −1 | +13 | +21 | +19 | +16 | +16 | +13 | +8 | −5 | −13 | −20 |
| 50 % | −2 | +12 | +20 | +18 | +16 | +16 | +14 | +9 | −4 | −12 | −19 |
| 62.5 % | −5 | +9 | +17 | +16 | +13 | +14 | +12 | +8 | −4 | −12 | −19 |
| 75 % | −9 | +5 | +13 | +11 | +9 | +11 | +10 | +6 | −5 | −13 | −20 |
| 81.25 % | −15 | +1 | +10 | +9 | +7 | +9 | +8 | +5 | −6 | −13 | −21 |
| 100 % | −27 | −9 | +3 | +5 | +6 | +9 | +9 | +7 | −4 | −11 | −20 |

Above 1 kHz the tweeter lanes follow the volume setting, varying by at most about 3 dB across
volumes. At low volume they also carry more of the low midrange.

As woofer drive (volume plus voicing), the same data show a **bass ceiling**:

| Volume | 50 Hz | 63 Hz | 80 Hz | 100 Hz | 125 Hz | 1 kHz |
|---|---|---|---|---|---|---|
| 50 % | −6.7 | +1.1 | −0.3 | −3.0 | −2.4 | −37.9 |
| 62.5 % | −4.2 | +3.8 | +2.4 | +0.1 | +1.1 | −32.6 |
| 75 % | −3.8 | +4.1 | +2.9 | +0.8 | +2.3 | −28.8 |
| 87.5 % | −2.4 | +6.4 | +5.6 | +3.8 | +5.6 | −24.6 |
| 100 % | −9.1 | +2.5 | +5.0 | +5.7 | +9.2 | −19.8 |

From 56 % to 100 % the volume adds 15.9 dB. Woofer drive changes by −4.6 dB at 50 Hz, −0.9 dB at
63 Hz, +3.0 dB at 80 Hz, +6.2 dB at 100 Hz, +8.9 dB at 125 Hz and +14.9 dB at 1 kHz. Deep bass is
held at about the same drive from mid-volume up, and the extra loudness comes from everything
else.

With real programme the dynamics add to this. Synthetic bass-heavy music (kick, sub-bass line, mid
chords, hi-hats) at −9 LUFS, a loud master, gives these woofer-lane levels:

| Volume | 35 % | 45 % | 50 % | 60 % | 70 % | 80 % | 90 % | 100 % |
|---|---|---|---|---|---|---|---|---|
| Peak (dBFS) | −8.3 | −6.0 | −5.2 | −4.2 | −4.0 | −4.0 | −2.7 | −2.7 |
| RMS (dBFS) | −18.4 | −16.0 | −15.1 | −14.0 | −13.8 | −13.8 | −12.9 | −13.9 |

Between 60 % and 80 %, the woofer lanes do not get louder at all.

## How the voicing sits next to protection

- **Confirmed:** on this Mac the protection unit limits coil temperature only (closed loop: V/I
  sense, a pilot tone, a thermal model). Excursion is left to the voicing: the per-volume EQ, the
  bass-band compression and the lane limiters.
- **Likely:** speakerguardd's protect stage follows macOS here as it does elsewhere (its design
  document: "Do what macOS does"). So on Linux too, only the voicing keeps the woofers inside their
  excursion. Any loudness control must sit in front of the voicing or at its volume input. A
  clipper after it adds distortion, and gives no excursion protection that the voicing would not
  already provide.

## What Omarchy runs

- **Confirmed (provisioning record, December 3 preflight v6):** `voicing_pre: "true"`, AID41,
  speaker ID 0, SPP3, no compile refusals. With no `gate.json` override for the J716c, the
  generated chain is the default.
- **Likely:** the chain renders like Apple's. The community gate renders every AID of 25G83
  through Apple's installed units and through its own code, and attests the result per tuning. Our
  preflight's `voicing-check` reported AID41 within +0.051 / −0.048 dB at full volume, and
  +0.137 / −0.031 dB at sliders 0.7, 0.46 and 0.25. That is an attestation lookup, not a render of
  our own.
- **Confirmed (source):** the sink's slider reaches the chain through `capture.volumes` with a cubic
  scale, and the plugin applies the volume law above.
- The December 5 lab profile added, per lane and after the chain, a fixed gain (−24, −18, −15 or
  −12 dB) and a hard clamp at ±0.0631 (−24 dBFS), in front of the protect plugin.

## Why the December 5 profile rattled

**Likely.** Through Apple's chain with this Mac's tuning, at each setting the owner used:

| Owner's setting | Report | Bass-heavy, −14 LUFS: woofer samples clipped | Same, −9 LUFS | Clipped-off energy (dB below the lane) |
|---|---|---|---|---|
| −24 dB, 100 % | too quiet, clean | 0 % | 0 % | — |
| −18 dB, 100 % | asked for a small increase | 0.15 % | 1.2 % | −41 / −30 |
| −15 dB, 100 % | asked for a final increase (left at 75 %) | 3.8 % | 7.2 % | −22 / −17 |
| −15 dB, 75 % | — | 3.1 % | 7.6 % | −25 / −20 |
| −12 dB, 80 % | excess bass, near-rattle | 15.5 % | 23.3 % | −15 / −12 |
| −15 dB, 65 % | slight rattle in bass-heavy parts | 2.8 % | 7.3 % | −26 / −21 |

- A hard clip of a woofer lane turns bass peaks into odd harmonics at 150–500 Hz. The woofers play
  those well, and they read as buzz or rattle.
- The tweeter lanes stayed under the clamp at every setting.
- The voicing was not adding bass. At −12 dB and 80 %, the chain applied its 80 % voicing, and the
  loudness equalled macOS at about 50 %. macOS lifts 50–80 Hz about 10 dB more at 50 % than at 80 %.
- What the owner heard as excess bass is most likely the clipping products.
- **Hypothesis:** the owner's macOS comparison ran at the volume macOS showed during this study
  (81.25 %). macOS would then have played about 12 dB louder than the −12 dB/80 % profile, and still
  cleanly. The comparison level was not recorded.
- **Unknown:** the actual clip's peaks. The synthetic material shows the mechanism, not the clip.
  The test plan measures the real excerpt.

## Proposal: a capped voicing profile

Our own configuration, made from the vendor's generated file by
`tools/usb1-omarchy/speaker/voicing/make_voicing_profile.py` (standard library, tests beside it):

1. **Volume curve.** The voicing sink keeps its slider, but the slider now reaches the chain as
   `s_cap × x`:
   - `capture.volumes = [ { control = "voicing:volume" min = 0.0 max = s_cap scale = cubic } ]`;
   - slider x then plays at `−63.5 × (1 − √(s_cap·x))` dB;
   - it gets macOS's voicing for exactly that loudness: the full bass lift at low levels and the
     bass ceiling higher up;
   - nothing attenuates after the chain.
2. **Per-lane ceiling.** PipeWire's builtin `clamp` sits on each of the six lanes after the chain,
   and after the vendor's own lane trims if a tuning has them. It is set at the peak each lane type
   reached in the last ladder step this Mac passed, at 100 % volume, as rendered through Apple's
   chain. A ceiling at that level adds no exposure this Mac has not already had under protection.
   `s_cap` is the largest volume, on a 0.025 grid, at which all the study's programmes peak at least
   0.5 dB under both ceilings:
   - bass-heavy music at −14 and −9 LUFS;
   - pink noise at −14 and −9 LUFS.

   Ordinary music at the cap does not reach the ceiling; only abnormal input does.
3. **Unchanged:** the protect stage (its text is byte-identical), the sense, the protection lease,
   the cutout path, the node names (the staged tool and the session helper find the sink as
   before), and the tuning blob.

| Stage | Qualified by | `s_cap` (dB at 100 %) | Woofer ceiling | Tweeter ceiling | Worst programme peak at the cap (woofer / tweeter) |
|---|---|---|---|---|---|
| A | ladder −20 dBFS step, run December 5 (lanes reached −7.66 / −16.67 dBFS) | 0.35 (−25.9 dB) | −7.7 dBFS | −16.7 dBFS | −8.3 / −37.2 dBFS |
| B | ladder −12 dBFS step (lanes −5.20 / −11.85) | 0.45 (−20.9 dB) | −5.2 dBFS | −11.9 dBFS | −6.0 / −31.4 dBFS |
| C | `ladder --full`, −6 dBFS step (lanes −3.69 / −9.22) | 0.575 (−15.4 dB) | −3.7 dBFS | −9.3 dBFS | −4.2 / −25.1 dBFS |
| — | an owner decision on everyday use | 1.0 | none | none | macOS's own chain and limiters |

- **Why these numbers.** Stage A's top is about as loud as the owner's December 5 listening at
  −15 dB/65 % (equal to macOS at about 33 %). It sounds like macOS at 35 %: more bass than that
  profile gave, and no clipping.
- **Above A.** More loudness needs the ladder's next step, as the staged tool already requires
  before `on`.
- **Above stage C.** The woofers' bass ceiling makes higher caps cheap: the loud bass master peaks
  at −4.0 dBFS anywhere from 62.5 % to 82.5 %. After `ladder --full`, a cap of 0.8 (the volume
  macOS showed) would add about 0.2 dB of woofer peak over stage C.
- **The ladder runs on the vendor's uncapped sink.** It sets the slider to 100 % and qualifies
  macOS's 100 % voicing. Turn the profile off for ladder steps and on for listening.

One optional part, off by default, is for diagnosis: `--bass-trim-db` adds a low shelf cut on the
woofer lanes, for an A/B probe only. Use it if matched listening still finds Linux bassier than
macOS. It departs from macOS, so it is not part of the proposal.

**Checks.**

- `tools/usb1-omarchy/speaker/voicing/test_voicing_profile.py`: 10 offline tests covering the
  mapping, the ceilings, the physical lane order, the vendor's lane trims, a byte-identical protect
  stage, the refusals, the curve and the stage table.
- Job 106 ([`virtualization/jobs/106-j716c-voicing-profile/`](../virtualization/jobs/106-j716c-voicing-profile/)),
  an isolated PipeWire 1.6.11 graph in the offline VM. Run 7 passed all 15 checks:
  - the vendor's own generator output keeps its protect stage byte-identical;
  - the real voicing plugin loads with the six ceilings live;
  - the slider reaches the plugin's volume control as exactly `0.35 × slider`
    (1.0/0.8/0.5/0.2/0.05/0 → 0.35/0.28/0.175/0.07/0.0175/0);
  - on recorded audio, the ceilings hold exactly against input up to 2.0 peak in both polarities.
    Every frame matches the clipped input within 1.5 × 10⁻⁸, and the optional trim matches the RBJ
    shelf within 0.03 dB.
  - PipeWire 1.6.11 does not expose an EBU R128 meter's readings, so live lane metering was dropped;
    the test plan measures peaks with an isolated render instead.

## What this study does not settle

- **Unknown:** whether the generated chain matches Apple's chain on this Mac's tuning at large
  signals. The community attestation covers it; the test plan's isolated render checks it.
- **Unknown:** the owner's excerpt and the level used on macOS on December 5.
- **Unknown:** acoustic level and tone at the listening position. Everything here is digital, at the
  amplifier inputs.
- **Hypothesis:** macOS's normalizer and VirtualBass contribute to how loud macOS seems at a given
  volume. Both are in the Linux chain too, so they should not differ.

## Evidence index (private)

Kept under `build/speaker-voicing-study/`, never committed. The index there,
`build/speaker-voicing-study/EVIDENCE.md`, lists checksums.

| File | Contents |
|---|---|
| `apple-tunings/` | Copies of the AID41 tuning, `DeviceDSPDatabase.plist`, `Config/AID41.plist` and `DRC/loudness-manager.plist` |
| `aid41-speaker-db.json` | The database entries for the built-in speaker: modes, graph and strip per speaker module |
| `aid41-gtk-strip-params.txt`, `*_named.txt`, `params-*.tsv` | Decoded presets and the units' parameter names (offline instantiation) |
| `hal-volume-law.txt`, `hal-controls.txt` | The read-only CoreAudio queries behind the volume law |
| `harness/` | The offline Audio Unit host and the query tools (C) |
| `tools/`, `runs/` | Signal generation, analysis and every render behind the tables (`lin_noNormVB_small_signal.json`, `levels.json`, `profiles.json`, `stages.json`) |
| `root-extract/` | PipeWire 1.6.11 filter-graph plugins and stock configuration from the kit v9 root |
| `build/j716c-voicing-vm-*` | Job 106 runs |
