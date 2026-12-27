# Newer kernel and graphics driver: leave both alone for now

Checked December 23, 2026 against the newest signed release, `testing-20261223.12` (kernel build 94, Mesa 27). **Nothing is installed or staged on the system, and no restart is needed today.**

**Graphics.** The new driver works on the current kernel, but you wouldn't notice it, and the normal Blender launcher would crash.
**Kernel.** Build 94 has real gains for this model. It also has open reports of sudden resets and missing windows on its closest relatives. Build 79 is the next one to try, on a day you can be here for it.

## Graphics, measured here on kernel 58

Same work on both drivers, order alternated, nothing shown on screen. Ranges are single runs.

| | Installed | New | What you'd feel |
|---|---|---|---|
| Desktop: workspace switching, GPU time | 19.8–20.3 ms/s | 18.7–19.9 ms/s | Nothing. Same picture and CPU use |
| Blender through OpenGL (the normal launcher) | 4 of 4 renders | **0 of 4, crashes** | Blender stops working |
| Blender through Vulkan, moving the view | 252–340 fps | 221–297 fps | Nothing clear either way |
| 3D scene, Vulkan | 1275–1327 fps | 1302–1334 fps | Nothing |
| 3D scene, OpenGL | 586–594 fps | 559–563, once 423 fps | Slightly slower in this scene |
| 3D scene, OpenGL run through Vulkan | 418–461 fps | 880–914 fps | Faster, but nothing you use daily takes this path |

There were no GPU errors. Pictures matched exactly or nearly so. Blender's viewport differed most: 507 pixels by more than 2 of 255 levels.

## What a newer kernel would bring

| You'd notice | Build | Tried on this model by Aurora? |
|---|---|---|
| Idle battery drain down 0.82–0.89 W | 80+ | Yes |
| Steadier Wi-Fi where several access points share one name | 79+ | Yes |
| Fewer accidental palm touches | 79+ | Yes |
| Fans that follow the power mode under heavy GPU load | 94 | Yes |

These are Aurora's results. I measured none of them. The battery change is already built separately in `summit/clk79`, without the rest of build 94. Aurora's faster Wi-Fi ping (57 → 2.75 ms) won't help here, because Wi-Fi power saving is already off.

## What can go wrong

- **Installing only the two Mesa packages breaks Vulkan.** They need a newer display library that pacman doesn't ask for. `apply.sh` moves all four packages together.
- **The package freeze blocks this update and its undo.** Lifting it is your decision. The scripts stop while it is on.
- **On 79 and later, the installed audio tools can't find the microphone.** The matching audio packages go in first, while still on 58.

## Files

- `./check.sh` looks and changes nothing.
- `sudo ./apply.sh --graphics-anyway` installs the new driver. **Needs root and a logout.** Without the flag it only prints this advice.
- `sudo ./undo.sh` puts the old driver back. **Needs root and a logout.** In a rehearsal on a private copy, every file and the package list came back identical.
- `kernel-trial.txt` has the matched kernel sets, the one-time start, the checklist and recovery.
- Raw results: `lab/runs/`, `work/blocks-summary.txt`, `work/rehearsal.txt`.

**Look again when** the Blender crash is fixed upstream, and Aurora issues [#7199](https://github.com/aurora-silicon/linux/issues/7199) and [#7929](https://github.com/aurora-silicon/linux/issues/7929) are closed.

**Not tested:** the real screen, sleep, docks, camera, video decoding, browsers, games, or any kernel other than 58.
