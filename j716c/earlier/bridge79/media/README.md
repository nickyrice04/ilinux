# Build 79 media and audio bridge (J716c)

**Device workloads are on hold.** See the [Dec 21 desktop incident](../../resilience/README.md).
The installed user applications are separate. Only the passive checks belong in the
[supervised kernel procedure](../README.md). Build 58 remains the default.

**Known microphone setup regression on 79.** The service record reports no microphone after 20 seconds. The installed helper looks for `AppleJ716HPAI` after [the kernel renamed the card](https://github.com/aurora-silicon/linux/pull/5132) to `AppleJ716Mic`. [An upstream update](https://github.com/aurora-silicon/alarm-aurora/pull/621) supports both names. The [lookup replay](../../system/micpath/README.md) tests detection only. For the next visit verify the processed input and the desktop's privacy indicator separately from the speaker guard. The 79 kernel indicator defaults to off. An ordinary app needs an owner-present check. Leave the current installation alone until the audio package set and return to 58 are reviewed.

**Untested hardware:**
- ProRes encode, decode and playback on 79
- AVE H.264 encode (no qualified route on 58 or 79)
- AVD decode (unbound on both builds)
- JPEG encode and decode
- the scalers
- speaker playback, the headphone jack, microphones, HDMI/DP and Bluetooth audio
- camera capture

ProRes encode and decode passed once on 58 with 12 engine interrupts each after correcting
the generated color bars. The separate player lab exhausted memory and the owner restarted.
The new version requires a separate validation. Do not reuse the original v1 reports as
v2 qualification evidence. No live suite ran on 79.

The [scope and result checks](CONTROL.md) now separate the isolated media jobs from the
caller that saves evidence and publishes any qualification. Early exits, resource limit
events and skipped reference tests cannot unlock a device. Only the offline cases ran.

### Audio evidence

The [graph review](graph-review/REPORT.md) is integrated in `live/audiograph.py`.
The test reads a PipeWire graph without playing sound. It needs an unambiguous
speaker route and a matching sense route through the protection filter. A held,
suspended and disconnected, incomplete or still negotiating graph is inconclusive
(exit 2). A bypass or duplicate owner fails (exit 1), even if both builds show it.
Only a consistent protected topology passes. Evidence includes fixed role names
and counts and omits application names and object IDs. The topology alone cannot
authenticate a client or demonstrate acoustic protection.

The new graph checks have run on synthetic data only. A future supervised check
must confirm the shared filter owner, link group, device numbers and link states
on each build. Leave the guard in place if this evidence is missing. The incident
hold still blocks every live suite, including this one.

## Findings

| Area | 58 vs 79 | Evidence |
|---|---|---|
| Engines | Same set by V4L2 name. 79 moves the scalers to video12/13 and adds two `apple-jpeg-dec` nodes (#6225, inferred from WirePlumber disabling 4 JPEG nodes instead of 2). Consumers must resolve nodes by name: Studio already does, and the probe and gate do too | `parity.py journal`, trial 79 logs |
| Modules | Media and audio modules are signed and their vermagic matches. Only additions: other SoCs' compatibles and ProRes init images, and `fps60` on the ISP. The macaudio safety strings and the unlock parameter are identical | `evidence/parity-all-*.json` (modules) |
| Device tree | The speaker amps (6× sn012776), cs42l84 and the sound node are identical once phandles are resolved. Known: a floor-soc-max `perf` domain on AVD, ProRes, JPEG×2 and AVE (#5659). Attention: the AOP audio node gains a DART (`iommus`, `apple,dma-range`), and the ISP gains `apple,ane` and the privacy LED | same file (dt) |
| Journal | No faults on either build. ProRes, JPEG×2, scaler×2, cs42l84 and ADMAC×2 come up; AVE loads firmware 26B123; gate v2 is used; each boot's self-check passed for its own release. New on 79: `pmc-soc-vmax sync_state pending due to …avd` | same file (journal) |
| Speaker protection | Intact on both: the unlock parameter is 0, the self-check is bound per release, one supervisor runs. Any change fails `probe.py` (`SAFETY:` rows) and `parity.py dt`, and makes `gate.py` refuse every feature | `evidence/probe-58-*.json` |
| AVD | Unbound on both because `apple/avd-fw-v5-t2.bin` is absent. A signed open-source package with the verified image exists but is not installed. See `AVD.md` | `evidence/avd-fw-provenance.json` |
| Launchers | `eyelinux-studio`, `eyelinux-shots` and `eyelinux-play` hard-pin 58, so on 79 they fall back to software. All three bundle the same `runtime.py`, and the player's `__main__.py` is `playback/player.py` | `probe.py` routes, `candidates/` |

## Layout

| Path | Role | Opens devices |
|---|---|---|
| `probe.py` | Quick snapshot for the next trial | no |
| `parity.py modules\|dt\|journal\|all\|compare A B [--save]` | Bounded static 58/79 parity | no |
| `gate.py explain` | Feature admission for the running kernel | no |
| `bridge/` | Readers (sysfs, DTB, ELF modinfo, journal), expectations, rules, admission | no |
| `candidates/build.py build\|test\|verify` | Staged launcher candidates with the 58 pin replaced by the gate | no |
| `live/run.py --plan SUITE`, `compare` | Read-only plans and comparison | no |
| `live/cage.py check` | Verify small limits in a disposable foreground scope | no |
| `tests/test_offline.py` | 47 small checks and six contained integration checks | no |
| `AVD.md`, `INTERFACE.md` | AVD gap and options; command interface | |
| `evidence/` | Saved results; never overwritten | |
| `scratch/dl-avdfw/` | Untrusted public downloads (avd-fw package, signature, PKGBUILD, source). Never executed | |

## Reproduce (from the repository root, about 15 s in total)

```sh
python3 -IB summit/bridge79/media/probe.py                 # exit 0 pass, 1 regression, 2 unavailable or pending
python3 -IB summit/bridge79/media/parity.py all            # modules + pinned DTBs + journal pair
python3 -IB summit/bridge79/media/gate.py explain          # 58: prores-* admitted, exit 0
nice -n 19 taskset -c 17 python3 -IB summit/bridge79/media/tests/test_offline.py
nice -n 19 taskset -c 17 python3 -IB summit/bridge79/media/candidates/build.py test
python3 -IB summit/bridge79/media/candidates/build.py verify
python3 -IB summit/bridge79/media/live/run.py --plan prores   # expects exit 2 during the hold
python3 -IB summit/bridge79/media/tests/test_bounds.py
python3 -IB summit/bridge79/media/tests/test_records.py
python3 -IB summit/bridge79/media/tests/test_thermal.py
python3 -IB summit/bridge79/media/tests/test_cage.py
```

Results on 58 on 2026-12-21:
- `probe.py`: pass, 41 ms.
- `parity.py all`: exit 0.
- `gate.py`: exit 0.
- Before the incident, 50 tests passed. The [incident controls](CONTROL.md) passed 81
  small tests, including five for surviving processes. The earlier offline suite
  also has 47 small checks with some overlap.
  Six integration checks including the [software-only player control](tests/test_offline.py)
  are still pending. Real cleanup and resource limits need a supervised check on 58.
- Candidate harness: the original Studio and Playback offline suites pass before and after the
  overlay, the admission tests pass, and all **6 mutants are caught**. The mutants: speaker check
  ignored, tool digest ignored, 79 record not required, failed checks accepted, per-engine gate
  dropped, player gate dropped.
- All device suites currently refuse. AVD also lacks firmware.

## What guards against false passes

- **Engine use is proven, not assumed.** Each engine job must advance that engine's interrupt
  counter in `/proc/interrupts` (`.prores`, `.video-encoder`, `.avd`). A missing line counts as a
  failure. Offline, the real software outputs substituted for the engine's pass every quality check
  and still fail on exactly this one.
- **Quality is measured against references.** Each check is measured against the source and against
  FFmpeg's own encoder or decoder:
  - ProRes encode: SSIM ≥ 0.99, PSNR min ≥ 40 dB, and within 3 dB of prores_ks.
  - ProRes decode and player: ≥ 45 dB and SSIM ≥ 0.995 against FFmpeg's decode. Bit-exactness is
    recorded.
  - AVE: a conformance decode, SSIM ≥ 0.95, PSNR avg ≥ 35 dB, within 6 dB of libx264 at the same
    rate, and a sane size.
  - AVD: bit-exact against FFmpeg for H.264, HEVC and VP9.

  These are first-run thresholds (`LIMITS` in `live/run.py`). Confirm them against the 58 baseline.
- **Records are local consistency checks.** They are private (0600, single link) in a
  0700 folder. The owner can edit them. Version 2 requires an exact per-feature checklist,
  positive engine interrupt counts, a bounded record, a slot name and a pinned tool.
  AVD and JPEG paths without reviewed tool pins stay ineligible even with a record.
  Record creation never replaces an earlier result. The speaker parameter must be
  readable and zero when the module is present. The live runner rechecks tool identities
  and speaker protection before it reports a completed run.
- **Incomplete evidence stops comparison.** Both v2 reports must include the expected
  feature, job, interrupt, quality, thermal and resource data, with identical tool digests
  and thresholds. The [reader](CONTROL.md) recalculates the per-format results and checks them
  against the recorded quality, frame counts, elapsed time, output sizes and mismatches.
  Device minors can change. A missing or invalid report exits 2. Matching
  failures are not qualification. Review each report's verdict before using any result.
- **Parity compares by name, not by number.** Phandle renumbering is resolved before comparing,
  which was a real false positive. The DT matches on the exact first compatible, so the ISP DARTs no
  longer match the ISP.
- **A crashing probe reports `unavailable` (exit 2), never a pass.**
- **The probe output contains no hostname, user name or home path.** A test checks this.

## A future supervised trial

Use the [coordinator's instructions](../README.md) for the entire visit. Its six
probes include the media probe after the speaker self-check, save results in a
private evidence directory and compare them against the exact build 58 reference.
No additional commands, root-only diagnostics or device jobs are needed here.

Expected differences include two possible JPEG decoders and the
`pmc-soc-vmax` performance domain. Review a different decoder count or a raised
performance floor before further testing. Keep AVD unbound and media features
closed on 79 until separately qualified. Any speaker safety failure ends the visit.

## Prerequisites for further testing

The version 2 harness uses a foreground scope, private temporary filesystems, bounded
reads and explicit raw output sizes. See [the reference procedure](CONTROL.md). The
software-only 720p test comes first after proving resource enforcement. No device
tests or firmware changes are part of this procedure. Keep `INCIDENT_HOLD` set.

The recording directory for a later, separately authorized visit must belong to this
account and be private. Existing 58 production qualifications are unaffected.

The [monitor](live/guard.py) checks AC, fresh controller readings, event counts and
the sensor name and label, independent of its kernel-assigned index. The higher of
the direct and controller readings must be below 60 °C at start and below 70 °C
during the run. A failed preflight cannot produce a ready plan. The tests simulate
both normal and user-namespace ownership. Confirm the projected ownership, process
visibility and controller path inside the actual scope before attempting device work.

## Owner decisions

- **avd-fw:** installing the signed `avd-fw 0.1.aurora4-3` needs sudo and is reversible with
  `pacman -R` (see `AVD.md`). It is the only route to hardware decode that doesn't use private
  firmware.
- **Integration:** to integrate the candidates, put `candidates/out/media/*` into the three zipapps
  together with `bridge_gate.py`. On 58 the decisions are identical to today's pin, except that the
  ProRes routes now also refuse when the speaker unlock parameter is not 0. Removing the candidates
  restores the pin.
