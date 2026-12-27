# Our own parts and kernel 100

**Nothing has to be rebuilt for the visit.** Three things are lost until 58 is back: video on the chip, the full list of camera sizes until the camera was opened once, and tools that are tied to 58.

| Part | On 100 | For daily use later |
|---|---|---|
| Clock controller (`../clock`) | The installed one runs. It allows 102 °C while the kernel limits at 100 °C, which can cost 4 to 7% in long Performance runs (model, not measured) | Version that knows 100 is ready in `clock/`, tested, not installed: `clock/switch.sh check` |
| Camera (`apple_isp.ko` in `updates/`) | Not used, 100 has its own driver. One size until first opened | Our patch fits 100's source unchanged. Not built |
| Encoder driver (`../export`) | Not loaded, not needed for the visit | Tied to 58, needs a new look |
| Palm rejection (`../palm`) | Already in 100. Our rule falls back to the kernel's own driver | Can go |
| Start time (`../clocktime`), memory protection (`../memory`), locked start (`../startlock`), hourly copies of `/home` | Not tied to a kernel, stay as they are | No work |
| `ilinux-*` services: battery, heat, clock ceiling, loading Touch ID | Not tied to 58, stay as they are | No work |
| `ilinux-touchid`, `eyelinux-boost`, `eyelinux-vulkan`, `eyelinux-status --verify` | Refuse on 100, on purpose | Need a new list of checked files |
| Speaker protection | Runs. May do its silent self-check once for the new kernel | No work |
| Lid pause (`../rest`) and sleep block (`AllowSuspend=no`) | Stay. The sleep test does not go through them | Daily sleep is in `../next79/sleep/daily`. It reads a list of allowed kernels and needs no change |

**Fans may be heard more often.** 100 has its own fan curve, from 65 °C. Our heat service still has the last word.
