# device-readiness licenses and attribution

| Files | License | Origin |
|---|---|---|
| `bin/*`, `libexec/device-readiness/**` (Python, shell, C, PipeWire/WirePlumber/D-Bus lab configs, the WirePlumber rule), `install.sh`, `verify.sh`, `remove.sh`, docs | MIT | eyelinux summit/ane, written for this board |
| Omarchy default `chromium-flags.conf`, embedded as a test fixture string in `libexec/device-readiness/optin/test_optin.py` | MIT; Copyright (c) David Heinemeier Hansson | omacom/omarchy, branch quattro, `config/chromium-flags.conf`, unmodified |

The bundle ships no kernel code, no firmware, no Apple software, no camera or
audio data and no hardware identifiers. The lab compiles `lab_client.c` against
the system's libpipewire at run time and runs the system's own PipeWire,
WirePlumber, dbus-daemon and xdg-permission-store inside bubblewrap; none of
those are redistributed.

MIT License text (for the MIT-licensed files):

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN
AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
