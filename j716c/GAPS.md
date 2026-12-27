# Every part of the machine, and what is left · December 25, 2026, 00:30

The loop ends when nothing in the last column is work Claude can still do. Numbers are from this Mac unless marked.

| Part | State now | Left to do | Who |
|---|---|---|---|
| CPU speed and heat | Full clocks, steered by heat. 18-core maths 1,517 GFLOP/s Balanced, 1,690 Performance against 1,705 on macOS High Power | On battery long builds run slower on purpose (a quarter less energy per file); confirm once on real battery, and in a hot room | owner unplugs |
| Short tasks | Start at full speed; shell, Python, Node about 25–35 ms | – | done |
| Heavy load beside the desktop | No late frames while building (was 31% this morning, 3% this evening) | Battery, days of use | watch |
| Battery, idle | 6.95 W, 13.5 h with the keyboard lit; about 0.6 W less since 21:07, when unused keys go dark (adds up to about 14.8 h, not yet run on battery) | Newer kernel lets the PCIe links sleep: −0.8 W reported upstream on this model. **Largest gain left** | supervised kernel day |
| Battery, in use | 7.7 W everyday tasks; 1080p call about 2 W cheaper than this afternoon | Video on the chip in mpv since December 26 (4K 18.7 → 9.9 W measured before). The browser stays in software: Chromium 159 has no protected way on Linux | done for mpv |
| Sleep | Lid closed on battery: [apps rest, or keep working for the phone](https://github.com/nickyrice04/eyelinux/blob/main/desktop/lid/README.md), one switch | Real sleep: an owner of the same model slept and woke on kernel 93 (upstream #8050, #8053; 1 of 1). Better goal than 79: the newest 7.3 build with Mesa 27 and our Blender patch, see NEEDS-YOU | owner lifts the hold |
| Screen | 120 Hz, 210 of 600 | Automatic brightness is [ready](light/README.md), tested with a made-up sensor only. It needs one file from macOS | owner |
| GPU | Desktop, Vulkan, OpenGL work. New driver tested: no gain, breaks Blender | Desktop stays smooth beside heavy GPU work (0–3% late; only full-screen draws of 50 ms hurt), because the compositor already runs at high GPU priority. [Results](gpu/README.md). Look again at the driver when the Blender crash is fixed | wait |
| Video playback | All ordinary clips exact on the chip in player and browser (21:04, nothing wrong) | Damaged files: [passed and installed for mpv](video/README.md) on December 26. Browser: not until its graphics process is filtered | done for mpv |
| Video export | H.264 on the processor beats macOS (1.6 s against 2.9 s). HEVC copies on the chip: [`eyelinux-hevc`](export/README.md). Faster encoder driver running since 23:15: 1080p 159 → 273 frames/s, 4K HEVC 49 → 69; a whole export only 8.1 → 6.5 s | – | done |
| Neural engine | Runs any suitable ONNX model; 93,294 runs without an error | Loses to the CPU for calls and text. Kept as a tool | parked |
| Copying text from the screen | New reader installed, SUPER+SHIFT+T: 0.1–0.2% wrong characters against 2–8%, about twice as fast | Other languages still use Tesseract | done |
| Camera | 1080p30 good. Fixed driver running since December 24 | First-use check | owner's word |
| Microphone | Browser calls on a par with Chrome on macOS (made-up sound) | Real echo, 24 s recording | owner's yes |
| Speakers | Protected, Apple's tuning | – | leave |
| Bluetooth headset | Works; sound may jump to the speakers when a call starts | One-minute check | owner |
| Wi-Fi | 6 GHz, 160 MHz, about 1.9 Gbit/s link | Steadier roaming in newer kernels | kernel day |
| Storage | Fast; scheduler, write limits and [quicker wake-ups](wake/README.md) tested, nothing worth installing | – | done |
| Memory safety | Largest program closes before a freeze; `/dev/shm` limited | – | done |
| Keyboard | Repeat 250 ms, 40 a second; light off after 60 s without input | Light off in daylight, with automatic brightness | owner, then Claude |
| Trackpad | Works; [light palms ignored](palm/README.md) since the restart, owner says it is fixed. The hard-press fault of upstream #7824 cannot happen here: the pad's own firmware decides clicks (`haptic_press=N`) | – | done |
| Mouse pointer | Drawn by the graphics chip into every frame, so it also lands in every screenshot | Kernels after December 18 give it a layer of its own (#5668), as macOS does | kernel day |
| Startup | 3.6 s from kernel to desktop | – | done |
| Everyday actions | Seven fixes installed: files open in the right app (45 → 106 of 110 from downloads and terminals), screen recording, F11 after Alt+Tab, copies survive closing the app, undo key, F3/F4/F6, battery warnings at 5% and 3%. [All actions](https://github.com/nickyrice04/eyelinux/blob/main/desktop/walls/WALLS.md) | Phone JPEGs open sideways: one small package | owner's yes |
| System version | Omarchy 4.6 since December 25, bar, full screen, Chromium and shortcuts kept; later updates copy first and go back by themselves ([result](update/README.md)) | None known | done |
| Touch ID | On since December 26: reader ready, one finger, lock screen accepts it, updates carry its state along | The Mac [begins locked](https://github.com/nickyrice04/eyelinux/blob/main/desktop/startlock/README.md) from the next start on, finger or password. First real touch is the owner's to try. Admin prompts and the greeter after signing out ask for the password. Never `omarchy setup security fingerprint`: it would replace the Mac's own fingerprint library | owner tries it |
| Files | [Every file checked](disk/README.md) monthly; [hourly copies of the home folder](https://github.com/nickyrice04/eyelinux/blob/main/desktop/snapshots/README.md) since December 26, 24 hours and 7 days | No backup on another drive. macOS has Time Machine for that | an external drive |
| Battery ageing | 95% of design after 79 cycles, kept at 100% on the charger | A limit at 80%: `charge_control_end_threshold` exists, not tried | owner's choice |
| Time at startup | [Taken from the Mac's own clock](clocktime/README.md) instead of the last shutdown | See it work at the next restart | done |
| Screen HDR, HDMI port | Not in kernel 58 | HDR checked upstream on this model December 25 (#8249, kernel 7.4) | later kernel |
| External screens, docks | Untested | Needs the hardware | owner |

Side by side with macOS: [measured comparison](versus/README.md).

**What would change the most from here:** automatic brightness, and the newer kernel with its graphics driver
(real sleep, idle power, roaming, the pointer layer).
