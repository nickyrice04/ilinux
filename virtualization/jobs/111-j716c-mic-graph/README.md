# Job 111: the J716 microphone graph and the desktop add-ons' installer

Checks `tools/usb1-omarchy/desktop/` as far as a VM can: the installer, the WirePlumber rule and
the microphone graph `mic-j716.json`. It runs in the network-isolated ARM64 build VM, inside the kit
v9 root, as the desktop account, with PipeWire 1.6.11 and WirePlumber instances of its own and no
sound card. The method follows job 106.

```bash
python3 -I -B virtualization/jobs/111-j716c-mic-graph/run-host.py j716c-mic-vm-<n>
```

## Inputs

| Share or file | What |
|---|---|
| `v9root` | job 104's `omarchy-v9.cpio.zst` (pinned by its recorded digest) |
| `job/install-desktop`, `ilinux-displays`, `mic-j716.json`, `60-ilinux-j716-mic.conf` | the add-ons, copied at launch |
| `job/mic_graph_check.py` | the check |

## What it checks

0. **The installer.** `install-desktop`, loaded as it is, installs into a fresh home. Only its
   sound-card check points at a stand-in; its limiter check is the real one, against this root.
1. **The exact files.** PipeWire carries a three-channel stand-in named and tagged like this Mac's
   capture device (`alsa_input.platform-sound.RawMics`, `api.alsa.path = hw:AppleJ716HPAI,0`).
   WirePlumber, reading the installed rule:
   - builds the filter from `mic-j716.json`: its output source `effect_output.j716-mic` and its
     capture stream exist;
   - makes the output the default source;
   - hides the raw device from applications;
   - logs no graph error.
2. **The gain.** PipeWire loads the same graph (its `filter.graph` unchanged), with the capture
   aimed at a stand-in the check can feed. WirePlumber hides the raw device itself, so it can't
   be fed in step 1.
   - A 1 kHz tone at −60 dBFS on all three channels must come out 36.1 dB louder (the average of
     the three, then two 8x boosts), less the output's own volume.
   - A tone at −20 dBFS must stop at the limiter's threshold, 0.891 of full scale, times that
     volume.

What a VM cannot show: the real microphones' level and noise, and whether equal weights suit
the J716's three microphones. The sitting's `ilinux-sitting-check mic` measures that on the Mac.
