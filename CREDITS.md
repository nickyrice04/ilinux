# Credits

Most of what makes Omarchy run on this Mac was written by other people. This repository adds settings, small fixes, tests and measurements on top. If a name or a licence is wrong or missing, please open an issue.

## The system itself

| Project | What it gives this Mac | Licence |
|---|---|---|
| [Aurora](https://github.com/aurora-silicon) | The kernel in daily use ([linux](https://github.com/aurora-silicon/linux)), the boot loader ([aura](https://github.com/aurora-silicon/aura)), the graphics drivers ([mesa](https://github.com/aurora-silicon/mesa)), the Arch packages ([alarm-aurora](https://github.com/aurora-silicon/alarm-aurora)) and speaker protection ([speakerguardd](https://github.com/aurora-silicon/speakerguardd)) | GPL-2.0 for the kernel, MIT for the packages and speakerguardd, others per file |
| [Asahi Linux](https://asahilinux.org) | [m1n1](https://github.com/AsahiLinux/m1n1) and the [kernel tree](https://github.com/AsahiLinux/linux) that Aurora's boot loader, its first graphics driver and our first boots in October build on | per file, see each project |
| [Omarchy](https://github.com/omacom/omarchy) by David Heinemeier Hansson and contributors | The desktop and its tools | MIT |
| [omarchy-m5](https://github.com/betizzel/omarchy-m5) by betizzel and contributors | Omarchy on M5 Macs: installer, packages and board notes | MIT |
| [Arch Linux ARM](https://archlinuxarm.org) and [Hyprland](https://github.com/hyprwm/Hyprland) | The distribution and the compositor | per package; BSD-3-Clause |

## Work by others inside this repository

| Where | Whose work |
|---|---|
| [j716c/palm](j716c/palm/README.md) | Backport of two Aurora changes by Erik Bourget: [fd4732dc6](https://github.com/aurora-silicon/linux/commit/fd4732dc6) (the palm limits for this model) and [22d10b60c](https://github.com/aurora-silicon/linux/commit/22d10b60c) |
| [j716c/sleepkernel/patches](j716c/sleepkernel/patches) | Fixes for Aurora's kernel, combined for one build: Ryan Murray ([#7555](https://github.com/aurora-silicon/linux/pull/7555)), DjDeveloperr ([#8120](https://github.com/aurora-silicon/linux/pull/8120)) and BL3IP ([#8054](https://github.com/aurora-silicon/linux/pull/8054)). [#8834](https://github.com/aurora-silicon/linux/pull/8834) is ours. The files say `eyelinux` as sender because they were made again for this build. GPL-2.0 |
| [j716c/earlier/sleep/external](j716c/earlier/sleep/external) | Backport of Aurora changes by Erik Bourget (164e76d6e) and Ryan Murray (77dcdb878) |
| [j716c/earlier/sleep/wlan](j716c/earlier/sleep/wlan) | Port of a Wi-Fi power saving change in Aurora by Erik Bourget, [95fa57581](https://github.com/aurora-silicon/linux/commit/95fa57581) |
| [j716c/neural](j716c/neural/README.md) | Built around [Vane](https://github.com/aurora-silicon/vane), the Neural Engine compiler. MIT, Copyright (c) 2026 Bartosz Nitka |
| `ane_accel.h` layouts in j716c/neural and j716c/earlier/ane | Kernel interface, Copyright 2022 Eileen Yoon, GPL-2.0-only WITH Linux-syscall-note OR MIT |
| Wayland protocol files in j716c/light, j716c/idle and j716c/earlier/graphics | Their authors are named in each file header |
| Patches for Linux, Mesa, QEMU, virglrenderer and Hyprland | Changes to those projects, under the licence of each. See [NOTICE](NOTICE) |

## Others who worked on the same Macs

These projects published findings we read and compared with:

- [m5-max-linux](https://github.com/BL3IP/m5-max-linux) by BL3IP: the 14-inch M5 Max
- [omarchy-j716c](https://github.com/vadim-su/omarchy-j716c) by vadim-su: this same model
- [omarchy-M5-pro](https://github.com/MikaVohl/omarchy-M5-pro) by MikaVohl: the 16-inch M5 Pro
- [omarchy-ane](https://github.com/joshuaswarren/omarchy-ane) and [omarchy-mlx](https://github.com/joshuaswarren/omarchy-mlx) by joshuaswarren, the first based on [Eileen Yoon's driver](https://github.com/eiln/ane)
- Apple's [published sources](https://github.com/apple-oss-distributions), read as a reference and not copied here

## Tools the measurements use

[FFmpeg](https://ffmpeg.org), [mpv](https://mpv.io), [PipeWire](https://pipewire.org), [Blender](https://www.blender.org), [Godot](https://godotengine.org), [box64](https://github.com/ptitSeb/box64), [vkd3d-proton](https://github.com/HansKristian-Work/vkd3d-proton), [llama.cpp](https://github.com/ggml-org/llama.cpp), [MLX](https://github.com/ml-explore/mlx) and [mlx-lm](https://github.com/ml-explore/mlx-lm).

## How this was made

Nicky Rice owns the Mac, decides and tests. Most code and text here was written with AI coding agents (Claude and Codex). None of the projects above is affiliated with this one or responsible for its mistakes.
