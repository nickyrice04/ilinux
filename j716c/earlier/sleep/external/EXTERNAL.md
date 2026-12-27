# summit/sleep/external: idle power of the external display pipelines, and AUSS

This is offline work on this J716c (M5 Max, T6050), build 58 (`84734bd09c79`,
kernel 7.3.0-1-58-ARCH, DCP firmware 27.2.0). It answers two questions:
* what the four external display pipelines (the "idle external DCP DARTs")
  hold at idle, and whether a sound change can lower it;
* failing that, which other demonstrably active power domain can be lowered
  soundly.

It also sets both against the public PCIe CLKREQ#/ASPM result, which may be
the larger lever.

Nothing was changed on the machine. Every live observation was read-only:
* the device tree under `/sys/firmware/devicetree/base`;
* runtime PM attributes under `/sys`;
* interrupt counts in `/proc/interrupts`;
* the kernel journal (`journalctl -k`; `dmesg_restrict` is 0 and the user is
  in `wheel`);
* the installed DTB file.

No device node was opened, no DRM connector status was read, and debugfs and
`sudo` were not used. Writes went only to `summit/sleep/external`.

## Answer first

1. **The external display pipelines: no sound fix offline; a diagnostic only.**
   * **Three of the four pipelines already waste nothing.** The USB-C
     pipelines DISPEXT0, 2 and 3 power off about 7 s after boot (5 s after
     their firmware session starts) and stay off:
     * firmware stopped;
     * display controller off;
     * DISPEXT CPU/FE/SYS words lowered;
     * PMC boost and bandwidth bits cleared.
   * **Their DARTs' "active" status is telemetry, not power.** The DARTs have
     no power domain, so runtime PM cannot see the power-off. The earlier
     `IDLE.md` note on "external DCP DARTs" is superseded (see
     [section 7](#7-correction-to-idlemd)).
   * **The HDMI pipeline (DISPEXT1) is the only one held on**, with nothing
     connected, for the whole uptime. It holds:
     * the DCP firmware;
     * its display controller (`fControllerPowerState 1`);
     * the fixed PHY's votes on `atc3_common` and `atc3_phymxwrap`;
     * the crossbar's vote on `atc3_common`;
     * by design, the DP-to-HDMI converter rails.
   * **Every way to lower it needs hardware validation**, so no patch is
     offered:
     * HDMI is excluded from the firmware-27 idle-off;
     * the fixed PHY must be running before a firmware-27 connect;
     * upstream keeps the converter powered on firmware 27 (`7b9e05e1c`).
     [Section 2.6](#26-the-m5-and-firmware-27-exclusions) gives a trial design.
   * **Upstream `259837a7f` (PMP withdrawal) cannot help on M5.** J716c has no
     DISPEXT PMP report entries, so there is nothing to withdraw. Its M5
     exclusion is safe, and lifting it would be a no-op.
   * **Deliverable: `tools/extaudit.py`**, a read-only auditor that classifies
     each pipeline (17 tests, 12 of 12 mutants caught). It is a diagnostic,
     not a fix.
2. **Another active domain: AUSS. Here there is a real fix, compile-tested, not
   booted.**
   * **Build 58 forces AUSS on at boot and never lets it go.** Every one of the
     34 boots with retained kernel logs on this machine (16 on build 51 from
     12-03, 18 on build 58 from 12-11) logged `always-on domain auss is off at
     boot, turning it on`. Yet nothing uses AUSS: the three USB4 routers'
     votes, including their `cio-auss` subdomains, were suspended for all
     59,169 s of this boot.
   * **Upstream removed the hold.** `164e76d6e` (PR #6533) drops
     `apple,always-on`; the `&ps_auss` hunk of `77dcdb878` adds AUSS's
     FAB5_SOC parent edge. Both are in builds 71, 84 and main. PR #6533 was
     tested, on trees that carry both, on a J716c and a J714s.
   * **The backport for build 58 is `patches/0001-…`, a DT change.**
     * It removes the boot-time power-on write and adds no write.
     * Opt-in: nothing changes until a DTB built from it is booted.
     * The DTB built from build 58's unpatched sources is byte-identical to
       the installed one. The patched DTB differs only in the AUSS node.
     * A lifecycle and failure model of build 58's PMGR probe, genpd and sleep
       code passes 13 tests, including 600 randomised lifecycles.
   * **Its saving in mW is not measured.** It needs a supervised boot, the
     dock rows that upstream still owes, and the battery A/B
     ([section 3.6](#36-rollout-prerequisites-and-rollback)).
3. **The larger lever is PCIe CLKREQ#/ASPM L1.2, and its saving is measured.**
   * Upstream #6510–6512 put the Wi-Fi/BT link and the SD reader link into
     L1.2 with clock gating. On a J716c they cut desktop idle by 842 mW at
     backlight 150 and by 894 mW at backlight 0, which is 17–30 % of idle
     drain.
   * Build 58 has none of it. Neither link has a usable ASPM state, and Clock
     PM is off on both (read-only;
     [section 4](#4-the-larger-lever-pcie-clkreq-and-aspm-l12)).
   * It is in builds 84 and main, not in 58 or 71.
   * It needs a new kernel image, because `pcie-apple` is built in, and the
     Wi-Fi driver half. It is therefore not ported here.
   * It also covers the SD reader, at the link level.
4. **Prefer build 84 or main.** One step brings both fixes: CLKREQ#/ASPM, and
   AUSS (which build 71 also has). Neither 84 nor main changes the HDMI hold on
   this machine.

## 1. Method and evidence limits

| source | read how | gives |
|---|---|---|
| live DT | file reads, `tools/dtnodes.py` (phandle-aware) | topology, consumers, domains, flags |
| runtime PM | `power/runtime_*` attributes, `tools/rpmscan.py` | mailbox and genpd vote state and time |
| interrupts | `/proc/interrupts`, `tools/irqsnap.py` | DCP mailbox traffic |
| PCI | kernel-held sysfs attributes only (`class`, IDs, `driver`, `runtime_status`, `link/*`, the `pcie_aspm` policy); no config space | PCIe link power state (section 4) |
| journal | `journalctl _TRANSPORT=kernel` across all 34 boots with retained kernel logs (12-03 to now: 16 on build 51, 18 on build 58; `journalctl -k` alone shows only the current boot) | firmware power-state lines, PMGR log |
| build 58 source | `../upstream/src58/linux` (read-only) | the code paths cited below |
| upstream | partial mirror (`../upstream/adjacent/git`, no blob fetch) plus three commit patches and PR #6533 fetched unauthenticated into `upstream/` (`PROVENANCE.txt`); PR #6511 and #6512 data already in `../wlan/upstream/prs/` | lineage, build membership (`git merge-base --is-ancestor`), tests published upstream |

What this account cannot see without privilege, and so is not claimed:
* the PMGR power words, for example DISPEXT1_SYS at PS0 +0x230 or AUSS at PS0
  +0x248;
* the PMC boost and bandwidth words at 0x286808028 and 0x286808020;
* `pm_genpd_summary` (debugfs).

Upstream verified AUSS with `pm_genpd_summary`. The coordinator can do the
same with root, read-only, as one of the rollout rows.

## 2. The external display pipelines

### 2.1 Topology (live DT)

| DCP | DISPEXT | connector | DARTs (disp, dcp) | mailbox | PHY / crossbar |
|---|---|---|---|---|---|
| `2b2e00000.dcp` (index 1) | 0 | USB-C | `2b2300000`, `2b2340000` | `2b2e08000` | combo PHYs `2a3`/`2ab`/`383`, crossbars `2a324c000`/`2ab24c000`/`38324c000` (shared by the three USB-C DCPs) |
| `392e00000.dcp` (index 2) | 1 | HDMI-A | `392300000`, `392340000` | `392e08000` | fixed PHY `38b000000` (`apple,t6050-dp-phy`), crossbar `38b24c000`; HPD on pinctrl@290824000 pin 14; `hdmi-pwren` and `dp2hdmi-pwren` on SMC GPIOs 1 and 0 |
| `302e00000.dcp` (index 3) | 2 | USB-C | `302300000`, `302340000` | `302e08000` | as index 1 |
| `306e00000.dcp` (index 4) | 3 | USB-C | `306300000`, `306340000` | `306e08000` | as index 1 |

Where the power controls are:
* No DCP node and no DART node has a `power-domains` property. Build 58 drives
  the DISPEXT words itself, in `apple_sleep_m5_dispext_power()`
  (`drivers/soc/apple/sleep.c:9578`).
* The `dispextN_adma` power controllers are `disabled`. There are no isoc
  DARTs and no DP-audio nodes.
* The crossbars and the fixed PHY vote through genpd:
  * on `atcN_usb_aon`, which is `apple,always-on`, so these votes change
    nothing;
  * on `atcN_common`;
  * the fixed PHY also on `atc3_phymxwrap`.

### 2.2 What build 58 does

* **USB-C: firmware-27 idle-off** (`dcp_ext_idle_off_work()`, `dcp.c:13200`).
  * It runs `DCP_EXT_IDLE_OFF_DELAY_MS` (5000 ms, `dcp.c:712`) after the
    session starts.
  * It opens the sleep endpoints and sends A484/A500, so the firmware drops
    the controller to power state 0.
  * It saves the display DART, stops RTKit, lowers the DISPEXT CPU, FE and SYS
    words, and clears the PMC boost and bandwidth bits for that DISPEXT.
  * It wakes again from `dcp_ext_idle_wake()` (`dcp.c:13484`), which the
    connect paths and `dcp_poweron` call first.
  * The display DART is snapshotted and rewritten around the power-off
    (`dcp-v27-sleep.inc`: "display DART snapshot", "display DART rewrite"),
    so the DARTs lose power with DISPEXTn even though runtime PM never shows
    it.
* **HDMI is excluded** by `dcp_v27_ext_idle_capable()`
  (`dcp-v27-sleep.inc:2062`): `!dcp->fixed_phy && !dcp->hdmi_hpd &&
  fixed_connector_type != HDMIA`. No rationale is written beside it.
* **The converter is powered at probe and never lowered** (`dcp.c:10009`):
  "Power DP2HDMI on as it is required for the HPD irq".
* **The fixed PHY is started once at probe** (`atc-t6050-dp.c:1003–1008`):
  "Firmware 27 does not get that far with the PHY off: the connect fails with
  link faults 22/24 on the PHY's target. Start it once here; it stays started
  until shutdown." Only the firmware-sleep path stops it (`suspend_late`) and
  restarts it (resume).
* **The crossbar holds `atc3_common` while a route is selected**
  (`apple-display-crossbar.c:1222–1260`, `1559–1579`). For the fixed HDMI
  output, the route is selected from probe. The common domain is released
  only for a firmware sleep (`1669–1730`, "a fixed output such as HDMI holds
  common_pd from probe").
* **Mailbox runtime PM is a valid proxy for a live coprocessor.**
  `apple_mbox_start()` and `apple_mbox_stop()` take and drop a runtime PM
  reference (`drivers/soc/apple/mailbox.c:1165`, `1201`), and RTKit stops the
  mailbox when the coprocessor stops.
* **There are no latency votes.** The DCP driver has no PM QoS requests, and
  cpuidle has only WFI states.

### 2.3 Live evidence

Kernel log of this boot (`evidence/klog-dcpext-boot0.txt`):
* All four firmwares start at about 1.84 s with `hard_power_state 0 …
  fControllerPowerState 1`.
* At 1.86 s the HDMI DCP logs `dcp_fixed_hdmi_reconnect: DP2HDMI HPD
  connected:0`.
* At 7.19–7.20 s the three USB-C DCPs log `fControllerPowerState 0` and go
  silent.
* The HDMI DCP logs nothing more.

| signal (sampled at 07:05; IRQs 06:28, 07:08, 07:29) | 2b2e / 302e / 306e (USB-C) | 392e (HDMI) |
|---|---|---|
| mailbox runtime PM | suspended after 5.4 s active; 57,572.7 s suspended | active 57,576.4 s |
| mailbox receive interrupts | 419 / 413 / 419, unchanged over an hour | 360, unchanged |
| both DARTs' runtime PM | active, 57,578 s | active, 57,578 s |
| genpd votes | none active apart from `usb-aon` (always on); all combo-PHY votes suspended | `38b000000.phy` `common` (atc3_common) and `wrapper` (atc3_phymxwrap) active 57,576 s; `38b24c000.mux` `common` (atc3_common) active 57,576.6 s |
| firmware's last state | controller 0, then stopped | controller 1, HPD 0 |

`tools/extaudit.py` on the live machine at 07:28 gives the same picture
(`evidence/extaudit-0728.{json,txt}`):

```
2b2e00000.dcp usb-c    stopped       (DARTs still report runtime-active: telemetry only)
302e00000.dcp usb-c    stopped
306e00000.dcp usb-c    stopped
392e00000.dcp hdmi     live-idle     held: coprocessor firmware; display controller
                                     (fControllerPowerState 1); 38b000000.phy holds atc3_common;
                                     38b000000.phy holds atc3_phymxwrap; 38b24c000.mux holds atc3_common
48ae00000.dcp internal live-in-use
```

### 2.4 Held-on hardware against telemetry

| observation | verdict | why |
|---|---|---|
| eight external DARTs runtime-active | telemetry | no power domain; dark mode (`apple_dart_power_dark()`) is a software flag; USB-C pipelines are off underneath |
| `apple-dcp` devices runtime "unsupported" | telemetry | no runtime PM on the DCP device |
| USB-C crossbar votes on `atcN_usb_aon` | telemetry | always-on domains |
| HDMI PHY and crossbar votes on `atc3_usb_aon` | telemetry | always-on |
| HDMI DCP firmware (mailbox active) | **held** | `dcp_v27_ext_idle_capable()` excludes HDMI |
| HDMI display controller, power state 1 | **held** | only the idle prepare drops it, and HDMI never runs it |
| `atc3_common` (PHY and crossbar) and `atc3_phymxwrap` (PHY) | **held** | fixed PHY started until shutdown; route selected from probe |
| DISPEXT1 CPU/FE/SYS words, PMC boost and bandwidth bits | **held** (inferred) | lowered only by the idle-off, which HDMI never runs; not readable without privilege |
| DP-to-HDMI converter and its 5 V HPD rail | **held, by design** | needed for the HPD interrupt; firmware 27 needs a warm converter at connect |

### 2.5 Upstream since build 58

Membership was checked with `git merge-base --is-ancestor` against 58
(`84734bd09c79`), 71 (`e5ad5200035c`), 84 (`5d87fa79150a`) and main
(`9c5282cb6`). Build 79 (`eaa4888ea110`) is not in the mirror, so nothing
here is claimed about it beyond what 71 and 84 bracket.

| commit | what | in | on this J716c |
|---|---|---|---|
| `259837a7f` | withdraw idle display-processor PMP requests; leaves M3/M4/M5 alone; needs the DCP's sole domain to be an acknowledged PMP report entry | 71, 84, main | nothing to withdraw: the PMP report has no DISPEXT entry (only `pmp-dispint`, unlinked) |
| `0590c9ab4`, `ada27279b` | T6041: converter down while idle-gated; `ps_atc3_common` may power off with dcpext0, atcphy3 and its crossbar | 71, 84, main | T6041 (13.5 line) only; the template for a T6050 design |
| `26e621b9d` | power the converter down after a firmware-27 sleep | 84, main | superseded by `7b9e05e1c` |
| `7b9e05e1c` | manage the converter on the 13.5 line only: a firmware-27 connect "raises AP HPD before its link wait and needs that wait" | 84, main | rules out converter power-down here |
| `133d8fa62` | T6050 DP PHY: stop the fixed PHY at hibernation power-off, restart it on cold restore | 71, 84, main | shows the fixed PHY can be stopped and restarted around a firmware restart |
| `e8ad365cc`, `6cd222d5a` | fixed DPTX PHY on T8132 hybrid pipes, late DEACTIVATE | 84, main | J773g; not this board |
| `2f816a113` | T8142 ATC and crossbar idle power-off | 84, main | T8142 |
| `6329bedec` | skip idle-off T6050 DISPEXT ADMA restore | 71, 84, main | ADMA domains disabled here |
| `67e242bde` | shared SIO audio idle | 84, main | no DP audio here |
| `fcbc5c9ca`, `6c1434569`, `98411ff3b` | shutdown keeps idle-off DCPs off; T6050 SKU gates; first HDMI hotplug not marking the link bad | 71, 84, main | no change to the idle hold |

No commit up to main lets a T6050 HDMI pipeline idle off.

### 2.6 The M5 and firmware-27 exclusions

| exclusion | verdict | reason |
|---|---|---|
| `259837a7f` leaves M5 out | safe, and lifting it does nothing | no DISPEXT PMP report entry exists on J716c; the commit's precondition fails for every DCP |
| `.v27_sleep_protocol = false` for `t6050_dcpext` (`dcp.c:14982`, "an inactive display DART's and its GAPF slice's handling is not validated") | nothing to lift | the field is not read in build 58 |
| HDMI out of the firmware-27 idle-off | cannot be lifted offline | see the three dependencies below |
| converter power-down on firmware 27 (`7b9e05e1c`) | cannot be lifted | a cold converter makes the firmware-27 connect skip the link wait it needs |
| PMC boost and bandwidth bits | no partial change | build 58 clears them only inside the DISPEXT power-down sequence; clearing them alone is a state macOS never produces |

The HDMI idle-off depends on three things:
1. The fixed PHY must be running before a firmware-27 connect (link faults
   22/24).
2. The HPD interrupt path (`dcp_dp2hdmi_hpd()` → `dcp_hdmi_update_locked()`)
   and `dcp_fixed_hdmi_reconnect()` call the firmware, and they would need to
   wake the DCP first.
3. The crossbar route must be selected again before the connect.

The pieces exist separately in build 58:
* the PHY stop and start in the sleep path;
* the crossbar's release of `common_pd` for a firmware sleep;
* `dcp_ext_idle_wake()` in the connect paths.

They have never run as a runtime cycle on this firmware.

**Trial design (not implemented; supervised hardware only).** It follows
T6041's working idle-off (`0590c9ab4`, `ada27279b`), kept within firmware 27's
limits. Behind a module parameter that defaults off:
1. With HPD low for the idle delay, run the USB-C idle-off sequence for
   DISPEXT1: A484/A500, RTKit stop, DISPEXT1 words and PMC bits.
2. Then deselect the crossbar route, which releases `atc3_common`.
3. Then stop the fixed PHY with the same call the sleep path uses.
4. Keep both converter rails up, for HPD and for `7b9e05e1c`.
5. On an HPD rising edge, reverse the order: PHY start, route select,
   `dcp_ext_idle_wake()`, then the normal connect.

Rows to run on the J716c:
* cold boot with a TV attached and without;
* hotplug ×20;
* modeset;
* s2idle with HDMI attached and detached;
* the USB-C ports at the same time;
* a refused wake, which must fall back to a live pipeline.

What it would save is not known: no T6050 measurement exists. Only a battery
A/B can say whether the HDMI pipeline is worth a firmware-27 trial.

### 2.7 The auditor

`tools/extaudit.py` takes no privilege, never opens a device node and never
writes. For each DCP it reports:
* the state: `stopped`, `live-idle`, `live-in-use`, `live-unknown`, `unbound`
  or `no-signal`;
* what the host keeps powered for it;
* why.

Rules:
* Votes on always-on domains are not counted.
* Votes of consumers shared between pipelines are reported but not
  attributed.
* Every `dcpext idle:` failure line is counted. The rule was derived from build
  58's log levels: errors, warnings and the "leaving pipe on" line are
  failures; an unknown message counts as a failure.

Use it after any kernel or DT change, and in the A/B, to confirm which
pipelines are really off.

Tests (`tests/test_extaudit.py`, 17 tests):
* the recorded log of this boot;
* every `dcpext idle:` message in build 58's source, sorted by log level;
* classification of this boot's state, an HDMI sink in use, a USB-C display
  in use, a failed idle-off, unbound, no signal and no log;
* `collect()` on a synthetic DT and sysfs of this board, checked to read only
  inside the trees it is given;
* a `--facts` round trip.

`tests/mutate.sh` plants 12 faults and all 12 are caught:
* always-on votes counted;
* DARTs taken as power;
* failures taken as benign;
* the retry taken as a failure;
* shared votes attributed;
* genpd index off by one;
* piodma DARTs dropped;
* first state wins over last;
* phandle arguments mis-stepped;
* HPD ignored;
* controller state dropped;
* HDMI taken as USB-C.

## 3. AUSS: a domain build 58 holds on for nothing

### 3.1 Evidence

* **Live DT.** `power-controller@248` in pmgr `280600000` has label `auss`,
  `apple,always-on` and `status = okay`.
* **Its children.** `atc0-cio-auss`, `atc1-cio-auss` and `atc2-cio-auss` are
  enabled; `atc3_cio_auss` is disabled. Each child has two parents, `atcN-cio`
  and `auss`.
* **Its direct users are disabled:** `iommu@395d60000` (`auss0_dart`) and
  `usb@3953f0000` (`usb_auss0`).
* **Its only enabled consumers are the three USB4 routers**, `2a1ac0000`,
  `2a9ac0000` and `381ac0000.acio`, bound to `thunderbolt-apple-acio`. They
  hold AUSS only through their `cio-auss` vote (genpd index 3).
* **Boot log.** All 34 boots with retained kernel logs, 2026-12-03 to now (16 on
  build 51, 18 on build 58), log
  `apple-pmgr-pwrstate 280600000.power-management:power-controller@248:
  always-on domain auss is off at boot, turning it on`. The boot loader
  leaves AUSS off, and Linux turns it on.
* **Router votes.** All 15 router votes (`genpd:0..4` for each router) were
  suspended for the whole boot: 0 ms active, 59,169 s suspended at 07:31.
* **Build 58's own sleep code** (`sleep-t6050.h:2255–2307`): "macOS has AUSS on
  only while a router uses it … it never sleeps with AUSS on. A sleep entered
  with AUSS on does not complete: the machine resets five seconds after the
  commit. Linux has AUSS always on, since not all of its users are described".
  The sleep entry therefore lowers AUSS "only if on" (`t6050_auss_lower()`,
  called at `:2428`). A refusal restores only what was lowered
  (`t6050_auss_restore()`, `:3526`), and the wake check reads only the
  lowered words (`:3704`).
* **The policy is DT-only.** In the PMGR driver "explicit DT policy wins"
  (`pmgr-pwrstate.c:959–966`): for T6050, `apple,always-on` alone decides it,
  and with it the driver turns the domain on and sets
  `GENPD_FLAG_ALWAYS_ON` (`:1202–1218`).

### 3.2 Upstream

| commit | change | in |
|---|---|---|
| `a8967d497` (12-08) | enable `ps_auss` in the die-0 file instead of per board; it stays always-on | 71, 84, main |
| `77dcdb878` (12-12) | `&ps_auss { power-domains = <&ps_fab5_soc>; }`: the AUSS → FAB5_SOC edge from the PMGR device table, "on all eleven T6050 boards" | 71, 84, main |
| `164e76d6e` (12-15, PR #6533, merged 12-16) | drop `apple,always-on` from `ps_auss` (and `ps_auss_die1`) | 71, 84, main |

Nothing touches AUSS after that, up to main.

PR #6533 records these tests (`upstream/prs/`, untrusted data, quoted):
* **J716c M5 Max** at the exact head:
  * boots to the desktop with 0 failed units;
  * `auss` goes from `on` to `off-0` in `pm_genpd_summary` at idle;
  * `rtcwake -m freeze -s 6` passes with `auss` staying `off-0`.
* **J714s**: 3/3 physical `mem` deep sleeps.
  * The entry logs `entry: AUSS 0x300 -> 0x300, lowered 0x0`. Without the
    patch, the entry had to force-lower `AUSS 0x3ff -> 0x300`.
  * Both routers registered; 0 oopses.
* **Review**: no enabled node depends on AUSS without holding it through genpd.
* **Still owed upstream**:
  * Thunderbolt dock hotplug, and sleep with a dock attached;
  * the K114s rows.

### 3.3 The backport

`patches/0001-arm64-dts-apple-t6050-let-AUSS-power-gate-when-routers-are-idle.patch`
(sha256 in the `.sha256` file) applies with `patch -p1` to build 58's tree:
* `t6050-die0.dtsi`: removes `apple,always-on` from `ps_auss`, and takes
  upstream's comment.
* `t6050-peripherals.dtsi`: adds `&ps_auss { power-domains = <&ps_fab5_soc>;
  };`, upstream's hunk at the same line.

`src58/` is build 58's `arch/arm64/boot/dts/apple` with the patch applied.

Why it is sound on build 58, and not only on upstream:
* **Boot.** Without the property, the PMGR probe reads AUSS as the boot loader
  left it (off), registers it off and writes nothing. The patch removes one
  register write and adds none.
* **On demand.** When a router powers its `cio-auss` vote, genpd raises the
  parents first. AUSS is a declared parent of every `cio-auss` child, and
  FAB5_SOC is AUSS's parent. FAB5_SOC is `apple,firmware-owned`, so it is
  always on, and the new edge only orders things.
* **A child already on at probe.** `apple_pmgr_ps_hold_parents()`
  (`pmgr-pwrstate.c:902`) raises its parents first.
* **Sleep.** The entry already lowers AUSS only if it is on. A refusal restores
  only what it lowered, and the wake check returns early when nothing was
  lowered. The wake replays the power-word snapshot taken at the entry,
  immediately before the lowering (`sleep_region_snapshot()` then
  `t6050_sleep_entry_lower()`, `sleep-t6050.h:2020–2021`), so an AUSS that was
  off before the sleep stays off after it.
* **Users.** The direct users are disabled, and the routers hold AUSS through
  genpd.

### 3.4 Compile test

`tools/dtbcheck.sh` (log: `evidence/dtbcheck-0736.log`):
1. It builds `dtc` 1.7.2 from build 58's `scripts/dtc` with host gcc, flex and
   bison, in about 1 s.
2. It compiles `t6050-j716c.dtb` the way the kernel does (`cpp -D__DTS__`,
   then `dtc -b 0`).

| DTB | sha256 |
|---|---|
| installed (`/usr/lib/modules/7.3.0-1-58-ARCH/dtbs/t6050-j716c.dtb`) | `812fc0f71bb0a9f9b9604eef8dd7ea02325576eb55764dc9c1fa593be49b717e` |
| rebuilt from build 58, unpatched | `812fc0f7…` (byte-identical: the no-op baseline) |
| rebuilt with the patch (`build/dtb/auss.dtb`) | `3af0f4a035b3a5779fa2e75aedac35b4966a6ded380ebba7cc3c9f1b02d7d96b` |

`tools/fdt.py` (a dtc-independent reader) lists every difference between the
baseline and the patched DTB. There are exactly two, both on
`/soc@200000000/power-management@280600000/power-controller@248`:
* `apple,always-on` removed;
* `power-domains = <0x22>` added, FAB5_SOC's phandle.

`fdt.py expect-auss` checks that nothing else differs.

### 3.5 Lifecycle and failure model

`tests/test_auss_model.py` transcribes the build 58 paths named above:
* the PMGR probe, including `hold_parents` and the late-init power-off of
  unused domains;
* genpd's parent-first and child-first ordering;
* the sleep entry's snapshot, AUSS lowering, refusal restore and replay.

It runs on the J716c tree of FAB5_SOC, AUSS, and CIO and CIO_AUSS for each of
the three routers, and compares the baseline DT with the patched one. After
every event it checks:
* the physical rule: no word on under an off parent, none off under an on
  child;
* genpd's view equals the hardware;
* an active router has its CIO_AUSS and AUSS on;
* a sleep never commits with AUSS on, which is build 58's reset hazard.

| test | result |
|---|---|
| boot | baseline: one write, AUSS on; backport: no write, AUSS off |
| routers attached and detached | AUSS on while any router is up; off after the last one with the backport, on with the baseline |
| idle sleep | baseline lowers AUSS and the replay raises it again; backport lowers nothing |
| sleep with a router, refused sleep | same as the baseline; the refusal restores the pre-entry state |
| AUSS fails to come on at a router attach | the attach fails cleanly with nothing left on, and works once AUSS does |
| AUSS stuck on at the entry | baseline only counts the timeout and commits, so the machine resets; with the backport an idle machine never meets this |
| loader leaves AUSS on | the backport lets genpd power it off at late init (one write) |
| a CIO_AUSS child on at probe | AUSS raised before the link, off after late init |
| 600 randomised lifecycles (attach, detach, sleep, refusal, injected AUSS failures) | no violation; with the backport AUSS is off whenever no router is up |
| the model bites | a CIO_AUSS without the AUSS parent, an entry that skips AUSS, and a refusal that restores children first are each caught |

It is a model of the code paths, not of the silicon. Its value is that the
backport's lifecycle is the same as the baseline's wherever a router is up,
and differs only where nothing uses AUSS.

### 3.6 Rollout prerequisites and rollback

None of these has been done.
1. **Prefer build 71 or later**, which carries `164e76d6e` and `77dcdb878`. A
   build-58 DTB makes sense only while 58 must stay.
2. **If build 58 stays:**
   * build the DTB from the patched tree in the coordinator's isolated kernel
     build, or use `build/dtb/auss.dtb` (same input);
   * install it as a separate boot entry, with the current DTB kept as the
     default and fallback.
   How this machine loads its DTB could not be read: `/boot/efi` is
   root-only.
3. **Read-only checks after the boot:**
   * the kernel log no longer has `always-on domain auss is off at boot`;
   * with root, `pm_genpd_summary` shows `auss off-0` and `atc{0,1,2}-cio-auss
     off-0` at idle.
4. **Rows, supervised:**
   * USB devices on each USB-C port;
   * a USB-C display: idle-off and wake, with `tools/extaudit.py` before and
     after;
   * the HDMI port;
   * a USB4/Thunderbolt dock: attach (AUSS on), detach (AUSS back off), and
     sleep with it attached. This is the row upstream still owes.
   * s2idle and deep sleep undocked: the entry must log `AUSS 0x300 ->
     0x300, lowered 0x0`;
   * lid, reboot and shutdown.
5. **Battery A/B** with the `IDLE.md` protocol (A B A B, 10 min arms): the
   current DTB against the patched one, idle and undocked. AUSS's cost has not
   been published anywhere, so the A/B is what sizes it.
6. **Rollback:** boot the previous DTB. Nothing else changes.

## 4. The larger lever: PCIe CLKREQ# and ASPM L1.2

Neither the HDMI hold nor AUSS has a measured cost. The PCIe CLKREQ#/ASPM set
does, on this model, and the saving is large. It belongs to the coordinator's
kernel and Wi-Fi work, so this section sizes it and checks this machine. It
does not port it. `../wlan/WLAN.md` section 2 has the Wi-Fi side.

### 4.1 This machine

Recorded read-only at 07:51 (`evidence/pci-aspm-0751.txt`). Only
kernel-held attributes were read: class, IDs, driver link, `runtime_status`
and `link/*`. No config space was read.

| device | function | driver | runtime PM | ASPM controls the kernel exposes |
|---|---|---|---|---|
| `00:00.0`, `00:01.0` | root ports 0 and 1 (`106b:100c`) | `pcieport` | active | — |
| `01:00.0`, `.1`, `.2` | Centauri N1: Wi-Fi, (no driver), Bluetooth | `apple_centauri_t6050`, —, `btcentauri_t6050` | active | `clkpm` = 0 only |
| `02:00.0` | SD reader GL9755 (`17a0:9755`) | `sdhci-pci` | active | `clkpm` = 0 only |

The `pcie_aspm` policy is `[default]`.

Build 58 exposes `l1_aspm`, `l1_1_aspm` and `l1_2_aspm` only for states in
the link's `aspm_capable` set (`aspm.c:2182`, `aspm_ctrl_attrs_are_visible`).
None is exposed, so the kernel puts neither link into L1 or an L1 substate.
This matches what `520e173f3` says build 58's `pcie-apple` does: adopted
T6050 root ports "stripped all ASPM capabilities and disabled Clock PM
unconditionally". Both links stay in L0, with their reference clocks running,
for the whole uptime, whatever the Wi-Fi and the SD reader are doing.

The live DT has no `supports-clkreq` and no CLKREQ# pinmux on
`pcie@1cb0000000` (`../wlan/WLAN.md` section 2). Build 58's only CLKREQ#
handling in `pcie-apple` is a sleep GPIO (`pcie-apple.c:5694–5701`,
`5922–5923`), which is unrelated to ASPM.

### 4.2 Upstream

| PR, commit | change | 58 | 71 | 84 | main |
|---|---|---|---|---|---|
| #6510 `520e173f3` | `pcie-apple`, on `supports-clkreq` ports: keep ASPM, set the default LTR, and enable L1/L1SS, Clock PM, APPCLK and REFCLK gating on non-N1 endpoints. Hold the N1 out of L0s/L1 until its driver releases it. | no | no | yes | yes |
| #6511 `e4022eee8` | `centauri-t6050`: after `CEN_BOOT_READY`, release the hold and enable L1/L1.1/L1.2. Re-suppress them before quiesce, on wake failure and before a fault report. | no | no | yes | yes |
| #6512 `6ae28f54d` | J716c DT: CLKREQ# pins 76 and 77, and `supports-clkreq` on `port00` (Wi-Fi/BT) and `port01` (SD) | no | no | yes | yes |

Membership was checked with `git merge-base --is-ancestor` against each
build's commit. All three were merged on 2026-12-16, after build 71 branched.

The published J716c result is from PR #6512, with all three applied, a full
Hyprland desktop and the `BAAC` coulomb meter:
* **Backlight 150/600:** 5,054.5 → 4,212.1 mW (−842.4 mW, −16.7 %). The
  same-boot A-B was −820.0 mW.
* **Backlight 0:** 2,984.7 → 2,091.1 mW (−893.6 mW, −29.9 %). The same-boot
  A-B-A was −852.1 mW.
* **Link state:** both ports in L1.2, with APPCLK/REFCLK gating, at idle and
  after s2idle.
* **Function (PR #6511):** Wi-Fi had 0 % ping loss before and after s2idle,
  with zero AER errors.

Later related commits, up to main `9c5282cb6`, none of which changes the
J716c path:
* `f6ba900cd` (#6829): J714s pins;
* `3704e8d6e` (#6845): the generic Centauri driver, tested on J815;
* `2948456e8` (#6891): polling in the generic driver;
* `8392bb34b`: host tests.

The mirror has no revert of any of the three.

### 4.3 Why it is the larger lever

* It is the only change in reach with a measured idle saving.
* That saving is 17–30 % of this model's desktop idle drain.
* Nothing comparable is published for AUSS or for the HDMI pipeline. Their
  size is unknown, not known to be small.

It also covers the SD reader. Section 5 lists the GL9755 as held at D0 by a
driver with no runtime PM. `520e173f3` enables L1/L1SS and clock gating on
non-N1 endpoints from the PCIe side. On `port01` it therefore needs only #6510
and #6512, and no GL9755 driver change. PR #6512 measured L1.2 on that port.

### 4.4 Why it is not ported here

* **#6512 alone saves nothing.** Build 58's `pcie-apple` ignores
  `supports-clkreq`.
* **#6510 means a new kernel image.** `pcie-apple` is built in
  (`CONFIG_PCIE_APPLE=y`), so this is not a DT or module change.
* **#6510 is not a clean pick onto 58.** `pcie-apple.c` has 39 non-merge
  commits between build 58 and #6510's parent. The partial mirror also lacks
  the file's blob at `520e173f3`, so a backport could not even be reviewed
  here.
* **#6511 is Wi-Fi driver work,** which is the coordinator's.
* **A kernel build is a heavy build,** outside this task's limits.

### 4.5 Recommendation

1. **Move to build 84 or main.** One step brings both CLKREQ#/ASPM and the
   AUSS fix (section 3). For the Wi-Fi policy see `../wlan/WLAN.md`; it was
   checked against 71 and main, not 84.
2. **If 58 must stay,** the three commits belong in the coordinator's isolated
   kernel build, with their own hardware A/B:
   * Wi-Fi and Bluetooth;
   * an SD card inserted and removed;
   * s2idle and deep sleep;
   * the `IDLE.md` battery protocol.
3. **The two DT changes compose.** The AUSS patch touches only
   `t6050-die0.dtsi` and `t6050-peripherals.dtsi`; #6512 touches only
   `t6050-j716c.dts`.
4. **Rollback:** boot the previous kernel and DTB.

## 5. Other active domains assessed

From `evidence/rpm-active-0705.jsonl` and the journal.

| domain or device | state | verdict |
|---|---|---|
| scalers `2285000000`, `23a1000000` (DARTs, genpd 0/1) | active 100 % | held by design (coordinator's `WORK.md`: retained SRAM and firmware state) |
| AVD | — | the coordinator's |
| Wi-Fi | — | `wlan/` |
| SD reader GL9755 `0000:02:00.0` and port `00:01.0` | D0, active 100 % | real but not sound offline: `sdhci_gl9755` has no runtime PM in build 58 or mainline, and card detect from D3 needs hardware work. L1.2 with clock gating needs CLKREQ# (#6510 and #6512, builds 84 and main; section 4) |
| NFC (`spmi-3/3-09`) | runtime-active | telemetry: the driver holds VEN low |
| PMIC nvmem (`spmi-0/0-0e`) | runtime-active | telemetry |
| ATC PHY mailboxes `2a3148000`, `2ab148000`, `383148000` | runtime-active | the mailbox started is not the PHY firmware running |
| SMC, AOP, PMP, SEP, NVMe and GPU-die mailboxes and DARTs | runtime-active | by design |
| `afr`, `gfx` (pmgr `2300e80000`), also "off at boot, turning it on" | GPU die | not assessed: GPU work is out of scope |
| keyboard backlight PWM `505040000` | 46.5 % active | in use |
| **AUSS** | always on, no user | **section 3** |

## 6. Fix or diagnostic

| item | kind | state |
|---|---|---|
| AUSS backport (`patches/0001-…`, `src58/`, `build/dtb/auss.dtb`) | **a real fix**: one domain that build 58 holds on for nothing goes back to the boot loader's and macOS's idle state | compile-tested (byte-identical baseline, two-property diff), modelled, tested upstream on a J716c; not booted here; saving not measured |
| CLKREQ#/ASPM L1.2 (#6510–6512) | **a real fix, upstream, and the larger lever**: the Wi-Fi/BT and SD links go from L0 with clocks running to L1.2 with clock gating | measured upstream on a J716c (−820 to −894 mW desktop idle); in builds 84 and main, not 58 or 71; not ported here (section 4.4) |
| `tools/extaudit.py` | diagnostic | 17 tests, 12 of 12 mutants caught; live result recorded |
| HDMI pipeline idle-off | no fix | trial design only (section 2.6); needs hardware |
| `259837a7f` on M5 | not applicable | nothing to withdraw on this board |
| `IDLE.md` note on external DCPs | documentation | superseded; replacement text in section 7 |

## 7. Correction to `IDLE.md`

`summit/sleep/IDLE.md` lines 146–148 say: "The four external DCPs' DARTs
stay runtime-active with nothing connected. Upstream `259837a7f` withdraws
idle display PMP requests, but it explicitly leaves M5 out." This task may
write only in `external/`, so the file is unchanged. Suggested replacement:

> **External DCPs.** Their DARTs' runtime status is telemetry. The three USB-C
> pipelines power off about 7 s after boot. Only the HDMI pipeline stays live, by
> design on firmware 27. `259837a7f` has nothing to withdraw on M5. See
> `external/EXTERNAL.md`.

## 8. Reproduce

From `summit/sleep/external`, outside the coordinator's quiet windows:

```
bash tests/run_all.sh                       # one nice-19 job, about 3 s; log in results/
python3 -I -B tools/extaudit.py             # live, read-only table (add --json for facts)
python3 -I -B tools/extaudit.py --facts evidence/extaudit-0728.json   # recorded facts
```

`tests/run_all.sh` runs these steps:
* the guard;
* the auditor tests;
* the auditor mutants;
* the AUSS model;
* `tools/dtbcheck.sh`;
* a check that the patch applies to build 58 and gives `src58/` exactly.

CPU used for this task: single nice-19 jobs at 07:28–07:40 EST, inside the
07:12–07:47 window, lasting seconds in total. After 07:47 there were only
file reads: `git log` and `merge-base`, `grep`, sysfs attributes and two PR
JSON files.

## 9. Files

| path | contents |
|---|---|
| `EXTERNAL.md` | this report |
| `tools/extaudit.py` | read-only pipeline auditor (diagnostic) |
| `tools/dtnodes.py`, `tools/rpmscan.py`, `tools/irqsnap.py` | read-only DT, runtime PM and interrupt readers |
| `tools/fdt.py` | DTB reader and comparer |
| `tools/dtbcheck.sh` | private dtc build and DTB compile test |
| `tests/test_extaudit.py`, `tests/mutate.sh` | auditor tests and mutants |
| `tests/test_auss_model.py` | AUSS lifecycle and failure model |
| `tests/run_all.sh` | all checks as one job |
| `patches/0001-…patch`, `.sha256` | the AUSS backport |
| `src58/arch/arm64/boot/dts/apple/` | build 58's DTS with the backport applied (private copy) |
| `evidence/` | DT extract, runtime PM, interrupt samples, kernel log, live audit, DTB check log and hashes, PCI link state (`pci-aspm-0751.txt`) |
| `upstream/` | fetched commit patches and PR #6533 data (untrusted), `PROVENANCE.txt` |
| `build/` | dtc, DTBs, scratch (regenerated) |
| `results/` | `run_all.sh` logs |
