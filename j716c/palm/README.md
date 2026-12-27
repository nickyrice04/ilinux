# Palms on the trackpad

**Installed December 24, 2026, 18:35. In force after the next normal restart.** One driver file, no newer kernel needed.

**What the owner will notice.** Probably little on most days. Large palms, and palms that land while typing, are ignored
today already. A *light* palm is not: it counts as a finger. With the new driver it no longer does. On made-up touches,
through this Mac's kernel, libinput and touchpad settings (one repeatable run each):

| A light palm on the pad and... | Today | New driver |
|---|---|---|
| a finger clicks 30 mm away | **right** click | left click |
| the same hand's finger points | scrolls | pointer moves |
| two fingers scroll, the hand moves along | three-finger gesture | scrolls |
| it drifts 8 mm, also right after typing | pointer moves 4 to 6 mm | nothing |

**Why.** The pad's own controller says "this is a hand" for each contact. Today's driver drops that on this Mac because
the board file has no rule for it. The patch adds upstream's measured limit for this model (hand, and wider than 1200, in
two reports in a row: fingers reached 1144, palms began at 1378) for this Mac only. That is 72 bytes more code in 2 of 55
functions. Upstream's complete driver gave the same desktop result in every palm scene.

**Normal use is unchanged.** Pointing, scrolling, taps, clicks, dragging, thumbs, pinch and swipes (18 scenes, before and
after palms) and 1,500 random hands: every kernel event identical to today's driver.

**Not tested**
- The real trackpad, and the owner's hands. How often light palms bother them is unknown. Nothing was recorded.
- The limits come from one person's recording upstream. Finger, thumb and resting palm contact sizes in my scenes are assumed.
- Sleep, and days of use.

**What can go wrong**
- A finger the pad takes for a hand, wider than 1200 twice in a row, stops moving the pointer until it lifts. If strokes die
  halfway, undo. Upstream's driver has the same limit.
- The file is missing or does not load: the original driver loads instead (four kinds of broken file tried). The same
  happens with any other kernel. `check.sh` says so.
- It loads but misbehaves: the trackpad may be dead after the restart. **The keyboard has its own driver and keeps working:**
  SUPER+RETURN, run `undo.sh`, then `systemctl reboot`. By hand: `sudo rm /etc/modprobe.d/eyelinux-palm.conf`, restart.

**Simpler ways, not as good.** Hyprland has no palm setting beyond the typing one, which is on. A lower size limit in
libinput misses the palm brush upstream published (smaller than my assumed fingertip) and stops a flat thumb from pointing.

**Use**
- `./apply.sh` (sudo) adds two files: the driver in `/usr/local/lib/eyelinux-palm/` and a rule in `/etc/modprobe.d/` that
  tries it first. It loads nothing now. The original driver and the module index stay untouched, unlike the camera fix,
  so the two cannot get in each other's way.
- `./check.sh` reads only. `./undo.sh` removes both files; the original is back at the next restart, or at once if no
  trackpad driver is running.
- After moving to kernel 71 or newer, undo it: the rule is built in there.
- `kmod/build.sh palm` rebuilds the same file. Tests: `tests/all.sh`, `tests/cases.sh`, `tests/rehearse.sh`, results in `tests/out/`.
