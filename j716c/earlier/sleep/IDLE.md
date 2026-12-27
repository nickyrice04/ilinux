# Lower-power idle candidate: battery-only Wi-Fi power save

## Evidence

All of this was gathered read-only on this J716c (build 58, on AC):
`evidence/wifi-ps-baseline-*.txt`, made with `idle/wifi-ps/evidence.sh`.

* **Power save is off.**
  * `iw dev wlp1s0f0 get power_save` reports `Power save: off`.
  * The cause is Omarchy's `/etc/NetworkManager/conf.d/omarchy-wifi-powersave.conf`
    (`wifi.powersave = 2`, disable), which NetworkManager applies at every
    connection.
* **The link.** 6 GHz, 160 MHz EHT (Wi-Fi 7), signal −45 dBm.
* **The radio stays busy.**
  * The `apple_centauri_t6050` interrupts ran at 74 per second over a 30 s
    sample with the machine idle at the desktop.
  * There were about 2.6 million in 12.5 h of uptime, mostly three vectors.
* **The driver supports power save in build 58.** `wifi_power_mgmt`
  (`drivers/net/wireless/apple/centauri/t6050/centauri_wifi.c`) sends
  firmware command 7, mode 0 (on) or 3 (off). A traffic worker (`ps_worker`)
  already holds power save off during bursts, and the driver accepts the
  request from cfg80211, which is what `iw` uses.
* **Upstream J716c measurements.** Commit `7e0a6da12`, "wifi: apple:
  centauri: hold power save off for low-rate unicast TX" (2026-12-11, in build
  71, not in 58), reports the following. Read it with `git -C
  upstream/adjacent/git/aurora-silicon-linux.git show -s 7e0a6da12`.
  * A radio kept awake by continuous ping cost about **140 mW** (battery
    charge counter). That is the scale of saving when the radio may doze.
  * With power save on, the build 58 policy gave a **57.1 ms** median RTT for
    a 1 Hz ping on the same 5 GHz AP. The fix brought it to 2.75 ms. The
    direction is not stated. PR #5773 later measured both: 71.9 ms for a wired
    host pinging the Mac, and 6.88 ms for the Mac pinging out (2.83 ms with
    power save off). So on 58, traffic that starts elsewhere waits for the
    next beacon, while a reply to the Mac's own send mostly does not. See
    `wlan/WLAN.md`.
  * The commit also says quiet idle samples varied with background traffic.
    No clean idle saving was published, so the A/B below is needed.

For scale, `lid/README.md` measured the lid-closed, panel-off machine on
battery at 2.19 W (median of a short awake run) and 1.97 W (over 3 h 13 min).
If power save off costs what the upstream awake radio cost, about 140 mW, that
is 6 to 7 % of the closed-lid draw. That is an inference from the upstream
number. It has not been measured here. The later PRs put power save off at
262 mW (#5773) and 165 mW (#5934) above power save on at idle, in short runs
with the backlight on.

## Candidate

A battery-only policy, opt-in, in `idle/wifi-ps/`:

| file | install path (for the user; not installed here) | role |
|---|---|---|
| `eyelinux-wifi-ps` | `/usr/local/lib/eyelinux/eyelinux-wifi-ps` (root:root 0755) | `status` (read-only), `apply`, `off`. Runs Python with `-I`, standard library only. |
| `wifi-ps.conf` | `/etc/eyelinux/wifi-ps.conf` | `POLICY=battery` (on only without external power), `on`, `off`, `leave`; `DRIVERS=apple_centauri_t6050` |
| `90-eyelinux-wifi-ps` | `/etc/NetworkManager/dispatcher.d/` (root:root 0755) | re-applies the policy after NetworkManager's activation, which sets power save off |
| `60-eyelinux-wifi-ps.rules` | `/etc/udev/rules.d/` | re-applies on Mains/USB `power_supply` change events |
| `evidence.sh` | run from here | read-only snapshot. `--seconds N` samples battery `power_now` once a second and prints the median. |

The policy:

* **Power source.** External power is decided the way systemd's
  `on_ac_power()` decides it. Any non-battery supply with `online=1` counts
  (`macsmc-ac` or a USB-C source). Supplies with `scope=Device` are ignored,
  and no battery means powered.
* **Interfaces.** Only interfaces bound to the listed drivers are touched.
* **Writes.** Nothing is written unless the target differs from the current
  state.

Omarchy's file stays in place, so with the hook removed everything is back to
off.

Tests (offline: fake sysfs, fake `iw`, no root):

```
cd summit/sleep
python3 -I -B tests/wifi-ps/test_wifi_ps.py   # 23 tests
bash tests/wifi-ps/mutate.sh                  # 7 mutants, all killed
```

The 23 tests cover:

* power-source detection: AC, battery only, USB-C source, `scope=Device`,
  no battery;
* `status` making no change and needing no root;
* `apply` requiring root, and its battery, AC, idempotent and dry-run cases;
* `off` overriding the policy;
* the `leave`, `on`, `off`, unknown and missing policy cases;
* the driver filter and named interfaces;
* the drivers list in the config;
* an `iw` failure and an unreadable state.

The live `status` and `apply --dry-run` on this machine (on AC) both report
"unchanged".

## A/B protocol (coordinator or user; not run here)

1. Unplug. Set the display to a fixed brightness. Close or stop background
   downloads and sync clients. Keep the same AP and position.
2. Wait 10 min to settle after unplugging.
3. Alternate the arms, 10 min each, in the order A B A B:
   * arm A: `sudo iw dev wlp1s0f0 set power_save off`
   * arm B: `sudo iw dev wlp1s0f0 set power_save on`
4. In each arm, run `bash idle/wifi-ps/evidence.sh --seconds 600 >
   arm-X-N.txt`. In parallel, run `ping -i 1 -c 600 <gateway>` for RTT. The
   first 60 s of each arm can be dropped.
5. Compare the median `power_now` per arm (B − A), the median and p95 ping
   RTT, and the Wi-Fi interrupts per second (difference of the `irq` lines).
6. Accept if B saves at least 50 mW in both rounds and nothing user-visible
   regresses. On build 58, expect inbound sparse-traffic RTT in the tens of
   ms. Build 71 carries upstream's final policy (`95fa57581`, 100 ms holds for
   two-way exchanges). That helps sustained interactive traffic but not 1 Hz
   pings: #5934 measured 71.4 ms inbound. `wlan/WLAN.md` has the lineage, a
   build-58 port and a replay of both.

The same can be done with the hook installed: set `POLICY=on` or `POLICY=off`
and run `sudo eyelinux-wifi-ps apply`.

## Risks

* **Latency.** On build 58, sparse traffic (SSH typing, 1 Hz pings, game or
  VoIP keepalives) waits for a beacon interval while the radio dozes. The
  policy keeps power save off on AC for this reason. Users who mind can set
  `POLICY=leave` or `off`.
* **AP behaviour.** Some APs buffer poorly for dozing clients. The A/B
  measures this on the user's AP only.
* **Sleep interaction.** None. The hook does not suspend anything and runs
  only on connection-up and power-source changes.

## Rollback

* Immediately: `sudo iw dev wlp1s0f0 set power_save off`, or reconnect.
  NetworkManager re-applies `wifi.powersave = 2`.
* Permanently: remove the four installed files and run `udevadm control
  --reload`. Omarchy's setting is untouched throughout.

## Other idle observations, not implemented

All are from `evidence/runtime-pm.txt` and the read-only sysfs state.

* **SD reader.** The GL9755 SD reader (`0000:02:00.0`) stays in D0 with
  runtime PM `active`: 37 ms suspended against 9.7 h active at the 00:49
  capture. `sdhci_gl9755` does not set
  `allow_runtime_pm`, in build 58, mainline v7.4 and Asahi alike. Card-detect
  wake from D3 would need hardware work and a supervised test. Not done
  offline.
* **External DCPs.** The DART status alone is misleading. The three USB-C
  pipelines shut down within seconds of boot. Firmware 27 keeps the HDMI
  pipeline live for hotplug. Upstream `259837a7f` has no display PMP votes to
  withdraw on M5. The [external display audit](external/EXTERNAL.md) explains
  the evidence and the risks of changing this behavior.
* **USB4.** Build 58 forces the AUSS domain on even with all routers
  idle. The [device tree change](external/EXTERNAL.md#3-auss-a-domain-build-58-holds-on-for-nothing) in 71 and later
  allows power gating. The separate 58 backport was compiled only. Neither
  docked sleep nor the power saving has been measured here.
* **Scalers and AVD.** The scalers are held by design. The separate
  [58-dart1 build](../dart/README.md) releases a power reference when AVD
  firmware is missing. Its power effect also needs a hardware trial.
