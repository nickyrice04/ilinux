# The right time at startup, also without a network · December 24, 2026

Linux took the time at startup from a clock called rtc0. On this Mac that one never starts, the working one is rtc1. So the time began at the moment of the last
shutdown (20 minutes behind on December 24) until the network corrected it. After a night switched off and without Wi-Fi it would have stayed wrong.

`eyelinux-time.service` reads the Mac's clock at startup and only ever moves the time forward. It never writes that clock, macOS uses it too.
`apply.sh`, `check.sh`, `undo.sh`, `test.sh` (8 cases with a pretend clock, all pass). **Moving the real time forward is first seen at the next restart**:
`journalctl -b -u eyelinux-time`. The clock itself was 7 s behind.
