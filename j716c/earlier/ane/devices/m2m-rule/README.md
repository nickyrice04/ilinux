# Exact-name WirePlumber rule for the Apple m2m engines (per user)

`51-apple-m2m-exact.conf` keeps the Apple memory-to-memory engines (ProRes,
JPEG, AVE, scaler/CSC, AVD) out of PipeWire's v4l2 devices. It names each
engine by its exact V4L2 card name. `m2m_rule.py` preflights, installs,
verifies and undoes it for one user. Nothing here is installed. The published
`dist/device-readiness-0.1.0` bundle and its prefix rule
(`../fixes/51-apple-m2m-not-cameras.conf`) are unchanged.

## Why a narrow version

The prefix rule's match `"~Apple (ProRes|JPEG|AVE|AVD|scaler).*"` is an
unanchored regex search, so it disables any v4l2 device whose name contains,
for example, "Apple ProRes". The lab reproduced this with the real
WirePlumber: an external USB capture device named "Apple ProRes Webcam" was
disabled. Its AVD branch also never matched, because the AVD driver's card
name is `avd`.

This rule uses plain strings, which WirePlumber (`pw_conf_match_rules`)
compares for exact equality.

| Name | Driver | Live on build 58 |
|---|---|---|
| Apple ProRes encoder, Apple ProRes decoder | apple-prores | video10, video11 |
| Apple JPEG encoder | apple-jpeg | video12, video13 |
| Apple AVE video encoder | apple-ave | video14 |
| Apple scaler/CSC | apple-scaler | video15, video16 |
| Apple JPEG decoder | apple-jpeg | no node |
| Apple AVE MCTF | apple-ave | no node |
| avd | avd | no node (driver registered, no device bound) |

The names come from three read-only sources, recorded in
`evidence/devices/m2m-card-names.txt`:
- the live udev database;
- the build 58 module strings;
- the QUERYCAP code in aurora-silicon/linux 072cb474. For AVD it is
  `avd-drv.c:538`, `vdev.name = "avd"`, and `avd-v4l2.c:713`,
  `card = vdev->name`.

The camera ("MacBook Pro Camera", apple-isp) and every other name are left
alone. The file defines only `monitor.v4l2.rules`.

## Use

    python3 -I devices/m2m-rule/m2m_rule.py preflight        # read-only
    python3 -I devices/m2m-rule/m2m_rule.py install          # dry run, writes nothing
    python3 -I devices/m2m-rule/m2m_rule.py install --apply
    python3 -I devices/m2m-rule/m2m_rule.py verify           # after the next login, or any time
    python3 -I devices/m2m-rule/m2m_rule.py undo [--apply]   # rollback, dry run by default
    python3 -I devices/m2m-rule/m2m_rule.py status

- **Preflight** reads `/sys/class/video4linux` and `/run/udev/data` and never
  opens a `/dev` node. It derives each node's PipeWire product name the way
  `v4l2-udev.c` does. It lists every WirePlumber drop-in in the search path
  (user, `/etc/xdg`, `/etc`, data dirs, `/usr/share`) with its sections and
  sha256. It refuses to install when:
  - a capture device's name is in the rule;
  - a non-engine driver uses one of the names;
  - a node has no udev record;
  - another drop-in defines `monitor.v4l2.rules` (including the prefix rule
    under any file name);
  - a file with the rule's name exists elsewhere;
  - the packaged rule's sha256 differs from the one built into the tool.

  It warns, without refusing, when an engine is not covered or a drop-in
  disables the v4l2 monitor.
- **Install** never overwrites (`O_EXCL|O_NOFOLLOW`). It writes the rule to
  `~/.config/wireplumber/wireplumber.conf.d/51-apple-m2m-exact.conf` (0644)
  and a state file to
  `~/.local/state/device-readiness/m2m-rule/state.json` (0600). The state
  records the rule hash, any directories it created, and the hash of every
  other WirePlumber/PipeWire drop-in. For a link it also records the link
  target. That covers speakerguardd's links into `/run/speakerguardd-graph`.
  Install restarts nothing.
- **Verify** checks four things:
  - the rule is unchanged;
  - no other `monitor.v4l2.rules` has appeared;
  - the names still match only engines;
  - every guarded file is unchanged.

  It reports a change and never reverts it. A change in content that
  speakerguardd regenerates behind an unchanged link is only noted.
- **Undo** removes the rule only if it is still byte-identical to what was
  installed. It also removes the state and the empty directories it created,
  and touches nothing else. Without the tool, deleting the rule file before
  the next login is the whole rollback.

Exit codes: 0 ok, 1 problems found, 2 usage/environment (including running as
root), 3 refused.

## When it takes effect

WirePlumber reads drop-ins only when it starts. Installing changes nothing in
the running session. The rule applies from the next WirePlumber start, which
is normally the next login.

Anything that restarts WirePlumber earlier applies it then. One example is
`speakerguardd-provision`'s `session_restart()`, which runs when the speaker
graph changes while PipeWire is running. A manual restart does the same.

## Evidence (offline)

- `evidence/devices/m2m-preflight-live-*.{json,txt}`: live preflight. All 7
  engine nodes match, video0 is kept, and there are no conflicts. 9
  WirePlumber drop-ins were found; none defines `monitor.v4l2.rules`.
- `evidence/devices/m2m-install-dryrun-live-*.txt`: the live dry run. It
  would guard 12 config files by hash and wrote nothing.
- `evidence/devices/m2m-rule-tests.log`: `test_m2m_rule.py`, 22/22. It uses a
  throwaway HOME, synthetic roots, and fake `systemctl`/`wpctl`/`pkill`,
  which were never called. Cases:
  - the near-miss names;
  - "Apple ProRes Webcam" staying visible;
  - an exact-name USB capture collision (refused);
  - no overwrite of a user file, an identical file or a symlink;
  - the prefix rule under any name;
  - a changed rule left in place by undo;
  - user audio edits reported, not reverted;
  - the full install/verify/undo cycle.
- `evidence/devices/pwlab-20261221T090022Z/`: the isolated lab, 297/297.
  - Eight scenarios run with no rule, the prefix rule and this rule.
  - "external capture named Apple ProRes Webcam": the prefix rule disables 8
    devices including the webcam, while this rule disables the 5 engines
    ahead of it and creates the webcam.
  - "future engines": this rule disables all 10 engine nodes, while the
    prefix rule misses `avd`.
  - WirePlumber's own matcher (`pwlab/match_rules.c`) agrees with the model on
    27 names.
  - The merged configuration was opened with and without the rule. It used
    the system drop-ins plus the user's real drop-ins, bound read-only, with
    hashes only. The 9 other sections were identical, including
    `monitor.alsa.rules`, `monitor.bluez.rules` and
    `node.software-dsp.rules`.

## Limits

- An external device that reports exactly one of these eight names would also
  be disabled. Preflight and verify refuse or flag that case for capture
  devices.
- `readiness.py` 0.1.0 lists the AVD driver as `apple-avd`. The real platform
  driver is `avd`, so an AVD node would be classed "other", not "codec". It
  is still not a camera. The published 0.1.0 is unchanged, so fix this in
  the next version.
