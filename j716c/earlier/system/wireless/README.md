# Wi-Fi and Bluetooth on J716c: 58 against 79

Offline work, 2026-12-22. Nothing was installed, loaded or probed, and no radio was used.

## Answer

**The first practical obstacle is moving between access points. 58 and 79 fail in different ways.**

| | who roams | what goes wrong | basis |
|---|---|---|---|
| 58 | the firmware, on its own | Linux keeps reporting the old access point, and broadcasts (including ARP) can stop. Peers then lose the laptop while Wi-Fi looks connected. | Upstream measurement on a J716c without the fix, which 58 also lacks: the radio moved 31 to 35 s after joining ([ca2da8e3f](https://github.com/aurora-silicon/linux/commit/ca2da8e3f)) |
| 79 | the host | That bug is fixed, but the driver never tells the host that the signal is weak. With NetworkManager and wpa_supplicant, the laptop stays on the old access point until the next scheduled scan. | Source, both sides |

- **The missing piece** is `set_cqm_rssi_config`. Without it cfg80211 answers "not supported" (`nl80211.c:15173`).
- The other Centauri driver in 79 has it, added for exactly this reason ([502675f5b](https://github.com/aurora-silicon/linux/commit/502675f5b)). T6050 lacks it in 79 and in upstream main as fetched today.
- **The candidate** adds it to T6050. It passes offline tests. It has **not been compiled or run**.
- **Keep 58 as the default.** This finding alone does not justify switching either way.

wpa_supplicant is an inference: Omarchy's public package list has NetworkManager and no iwd. Step 1 of the test plan confirms it.

## What the replay shows

It replays the same 100 seeded walks (20 seeds for the desk hours) for each option. The driver rules are extracted from the C source and the scan settings from NetworkManager's source. wpa_supplicant's scan logic is ported by hand. Signal, noise and scan time are assumed. **These are model estimates, not measurements.**

Seconds spent below −75 dBm before moving to the better access point, at 1 dB/s (median / 95th percentile), then activity in one hour at the desk (−45 dBm):

| option | network seen on one AP | network seen on several APs | scans per hour (one / several) | signal reads per hour (one / several) |
|---|---|---|---|---|
| 79 as built | never moved within 30 min (100 of 100) | 112 / 272 | 0 / 11 | 600 / 593 |
| A. scan every 60 s from userspace | 24 / 52 | 24 / 52 | 56 / 56 | 563 / 563 |
| B. driver event, fixed 2 s check (generic driver's method) | 0.4 / 2.5 | 0 / 0 | 0 / 11 | 1801 / 1779 |
| **C. driver event, adaptive check (staged)** | **0.3 / 2.4** | **0 / 0** | **0 / 11** | **601 / 601** |

- **C is the better design.** It moves as promptly as B, and at the desk it reads the signal about as often as today. It reuses the reading NetworkManager already takes every 6 s and checks every 2 s only within 10 dB of the threshold.
- **A is worse.** It is slower, and every scan leaves the channel. Those scans include 2.4 GHz, which Bluetooth headphones share.
- **A second effect applies to 58 too.** If the link starts weak and then improves, wpa_supplicant never hears that it improved. In the model it scans 106 times in the next hour on a one-AP network, against 0 with C.
- **C has a cost.** Sitting just above the threshold (−68 dBm) on a one-AP network, it scans 33 times an hour against 0 today, and reads the signal about 1770 times against 600.

`results/roam-replay.txt` has every rate, spot and scan-time variation.

## Compared with macOS

[Apple's deployment guide](https://support.apple.com/guide/deployment/wi-fi-roaming-support-dep98f116c0f/web) says a Mac keeps its access point until −75 dBm, then looks for one at least 12 dB stronger. I read this in search excerpts, because the page refused direct fetches.

- **Agree:** a signal threshold should start the search.
- **Diverge:** NetworkManager uses −70 dBm, or −65 dBm for networks with several access points. wpa_supplicant accepts a gain of 5 dB or less when estimated throughput is equal. Once the event works, Linux should move earlier than a Mac, so no threshold change is proposed.

## Bluetooth and headphones

- **No regression found in source.** The 58 to 79 driver diff changes the LE state reply, wake, suspend and probe order. Headphone audio and call paths are unchanged.
- **79 fixes one misreport:** a second Bluetooth LE device can connect while the Mac acts as a peripheral. Ordinary headphones do not need this.
- **No saved evidence of use.** The four saved boots show no Bluetooth faults, but no saved record exercises headphones, reconnection or Wi-Fi with Bluetooth.
- **Open on both builds:** after a command timeout the driver only logs and retries. I found no automatic recovery, and no saved case of it happening.

## What worked, what failed

- **Worked:** 16 tests, including 10 deliberate breakages that were all caught. The patch applies to and reverts from 58, 79 and main exactly, and `patch --dry-run` agrees.
- **Rejected:** the 60 s userspace scan, and the fixed 2 s check.
- **Switching to iwd** is a possible workaround. For ordinary password networks its source polls the signal every 6 s when the event is missing. It was not replayed, and it replaces a service.
- **Unexplained:** one saved 58 boot logged two Wi-Fi scans that ended with a firmware error and one refused scan. The others logged none.
- **Limits:** NetworkManager, wpa_supplicant and iwd sources are current upstream, not the installed versions. A few file writes and one hash listing ran outside the resource wrapper. All Python, git, curl and patch runs were inside it.

## Still needs physical checks

First build the 79 patch in the isolated kernel build with `W=1` and run the T6050 KUnit suite. Then, supervised:

1. **Confirm the gap from existing logs, no radio action.** Look for `bgscan simple: Failed to enable signal strength monitoring` from wpa_supplicant. Its presence confirms both wpa_supplicant and the missing event.
2. **Silent move on 58.** Join, wait 60 s, then compare the access point's client list with `iw dev wlp1s0f0 link`. From a peer, clear its ARP entry and ping the laptop.
3. **Walk test on 79, with and without the patch, three times each.** Use two access points with one network name. Record `iw event -t` and a 1 s ping. Pass: a scan starts within 10 s of crossing the threshold, the laptop moves, and there are no firmware command timeouts.
4. **Headphones.** Join far from the access point, return to the desk, play audio for 10 min and count scans. Then turn the headphones off and on and time the reconnection.
5. **One suspend and resume** with the patch, then repeat step 3 once.

Any command timeout, lost link or new kernel warning rejects the patch.

## Files

| path | contents |
|---|---|
| `candidate/0001-79-…patch`, `0001-main-…patch` | the staged change with its KUnit cases |
| `candidate/0001-58-…patch` | the same plus upstream's ca2da8e3f, which it depends on. A one-off for 58 is not recommended. |
| `candidate/make_patch.py` | generates the patches, and refuses a driver whose code has moved |
| `candidate/roam_gap.py` | checks a driver source for this gap: exit 1 on 79 and main today |
| `replay/`, `results/` | the model and its output |
| `upstream/` | private source copies with hashes in `PROVENANCE.txt` |

```
cd summit/system/wireless
python3 -IB tests/test_wireless.py
python3 -IB candidate/make_patch.py --check
python3 -IB replay/roam_replay.py --out results/roam-replay.json && python3 -IB replay/show.py
```

**Rollback:** delete `summit/system/wireless`. After a future install, boot the previous kernel.
