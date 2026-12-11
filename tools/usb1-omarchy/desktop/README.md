# iLinux desktop add-ons: a Displays menu and the built-in microphones

For the system on the J716c's internal SSD running v10. December 11, 2026.

Everything installs in the desktop account's home, without sudo. Omarchy updates neither replace
nor touch it, and one command takes it out again.

## Install

In a terminal in Omarchy, paste the line in [`install-command.txt`](install-command.txt). It
downloads `install-desktop` from a pinned commit and checks its SHA-256. The installer then fetches
its three files from the same commit, each checked against its pin. To take it all out:

```bash
python3 -I -B ~/.local/share/ilinux/install-desktop --undo
```

## Displays (Omarchy menu, Super + Space: Setup > Displays)

| Row | What it does |
|---|---|
| Extend to the right / left / above / below | Every external display goes on that side of the built-in one, whichever port (HDMI or USB-C) it is plugged into. A display that is on keeps its mode and scale. |
| Mirror the built-in display | The external display shows the built-in one. This is Omarchy's own Mirror Display (Trigger > Hardware). |
| External display only | The built-in display turns off while an external one is on. This is Omarchy's own Laptop Display toggle, whose watcher turns the built-in display back on when the external one is unplugged. |
| Built-in display only | Every external display turns off. |
| Automatic | Omarchy's default: each new display goes to the right. |

The current choice has a check mark. A choice applies at once and stays after a restart.

How it works:
- `ilinux-displays` writes one file, `~/.local/state/omarchy/toggles/hypr/ilinux-displays.lua`. It
  holds one `hl.monitor()` rule per external connector, `HDMI-A-1` and `DP-1` to `DP-9`, using
  Hyprland's `auto-left`, `auto-right`, `auto-up` and `auto-down` positions.
- Omarchy loads every file in that folder after `~/.config/hypr/monitors.lua`, the same mechanism
  its own Mirror Display uses.
- The menu rows are a marked block in Omarchy's extension file,
  `~/.config/omarchy/extensions/omarchy-menu.jsonc`. The installer adds the block only if the file,
  with it, still reads the way Omarchy's menu reads it (`MenuModel.js`: whole-line comments and
  trailing commas dropped, then JSON) and keeps every row it had. Otherwise it leaves the file alone
  and says so.

For a fixed layout of your own, edit `~/.config/hypr/monitors.lua` (Setup > Monitors). Choose
Automatic first: the add-on's file loads after `monitors.lua`.

## Microphones

asahi-audio has a microphone graph for every MacBook up to the J616 (16-inch, M4 Pro) and the
J714 (14-inch, M5 Pro and Max), but none for the J716. So this Mac's three microphones reached the
desktop only as the raw `RawMics` source. In the December 11 sitting it measured −59 dBFS peaks
while the owner talked: near silence.

`mic-j716.json` follows asahi-audio's J616 graph, the closest model:
- the three microphones averaged;
- two 8x boosts, +36.1 dB;
- a 120 Hz high-pass;
- the J714's output limiter (LSP `limiter_mono` at 0.891 of full scale).

`60-ilinux-j716-mic.conf` adds the J716's entry to asahi-audio's WirePlumber software-DSP rules,
matching `hw:AppleJ716HPAI,0`. The result is the "MacBook Pro Microphone" source, made the default.
The installer refuses on another Mac, and without the LSP plugins: WirePlumber hides the raw
device even when a graph fails to load.

What is not known yet:
- the J716 microphones' real level and noise, and whether equal weights suit them. The J714
  weights its third microphone at 0.22. `ilinux-sitting-check mic` measures this on the Mac;
- whether a beamformer, as on the older models, would help.

Sources: asahi-audio's graphs and rules, MIT-licensed, as installed in the kit's root
(`/usr/share/asahi-audio/j616/mic.json`, `j714/mic.json`,
`/usr/share/wireplumber/wireplumber.conf.d/99-asahi.conf`).

## Tests

- `test_desktop.py`, offline:
  - `ilinux-displays` against a stub `hyprctl` and Omarchy commands;
  - the installer on a fake home;
  - the pins and the graph.
- VM job 111 (`virtualization/jobs/111-j716c-mic-graph/`), run 1 on December 11 passed 8 of 8 in
  isolated PipeWire 1.6.11:
  - the installer, and the WirePlumber rule building the filter;
  - the filter as the default source, with the raw device hidden;
  - the gain: +26.83 dB measured and expected, +36.1 dB less the 0.343 default volume;
  - the limiter: a loud tone peaks at exactly 0.891 x 0.343.
