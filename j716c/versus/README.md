# Linux against macOS on this Mac · December 24, 2026

macOS figures are the owner's saved runs of December 2 to 13 (High Power, on the charger). Linux on Balanced, on the charger, unless marked.
`one.py --disk` repeats the first block (about 2.5 minutes, needs the lab lock). Medians.

| Repeated today | macOS | Linux | |
|---|---:|---:|---|
| One busy core, same job | 3.135 s | 3.05 s (3 runs) | tie. It was 4.42 s before the new clock control |
| Same, whole Mac until 6 s after | 220 J | 107 J | desktops differ: about 19.5 W at rest there, 7.3 W here. The job's own part is about 41 J on both |
| Large file read, 1 and 4 readers | 10.3, 12.3 GB/s | 10.1, 13.0 GB/s | tie |
| Large file write | 8.5 GB/s | 6.6 GB/s | macOS |
| Small random reads, 1 and 8 readers | 69, 521 MB/s | 51, 468 MB/s | macOS |
| Small save that must survive a power cut | 3.9 ms | 6.9 ms | macOS |

| From earlier runs | macOS | Linux | |
|---|---:|---:|---|
| 18 busy cores | 1,705 GFLOP/s, 76 W | 1,690 at 77 W on Performance, 1,517 on Balanced | tie, macOS |
| Steady 120 Hz work beside a busy core and GPU (30 min, before the clock change) | 132,941 of 162,000 on time | 162,000 | Linux |
| One busy core, temperature | 56 °C | 72 to 78 °C | macOS |
| GPU memory copy | within 1% of each other | | tie |
| Four questions about a document, local model | 1.75 s | 1.57 s | tie |
| Long local model output | 31.8 s | 35.7 s | macOS |
| H.264 export on the video chip | 2.9 s | 9.8 s | macOS chip against Linux chip. **The Linux processor does the same job in 1.6 s at better quality**, for the same energy (145 J). [All export numbers](../export/README.md) |
| Cyberpunk, 2560x1600 High (someone else's Mac and newer Linux drivers) | 73.8 fps | 70.4 fps | close |
| Blender Cycles, public median, this chip | 8,141 on the GPU | 311 on the CPU (before the clock change), no GPU rendering | macOS |

**Why, found on December 24**

- **Small reads:** each one waits for a sleeping processor group. With one core of the group kept awake the same reads take 52 µs instead of 78 (74 to 76 MB/s, above macOS). Asking for full clock or a short
  wake time changes nothing (`reads.sh`, `wake.sh`, `lat.py`). Program starts and hand-overs between programs pay the same price (`awake.py`: 25 → 4 µs, Python 7.1 → 5.3 ms). [Two cures were built, neither is worth it](../wake/README.md): one costs 0.11 W at rest without a visible gain, the other puts a risky module into every idle core.
- **Small safe saves:** the drive is told to empty its cache twice per save, 3.2 ms each (`flush.sh`, `flush.txt`). Btrfs needs both to survive a power cut, macOS needs one. Left alone on purpose.

**Unknown:** battery life side by side (the saved macOS run, 16.6 W, had a much busier desktop), speaker and camera quality, app starts.
