# ane-devtools licenses and attribution

| Files | License | Origin |
|---|---|---|
| `bin/*`, `libexec/*.py`, `install.sh`, `verify.sh`, `remove.sh`, docs | MIT | eyelinux summit/ane, written for this board |
| `share/ane-devtools/uapi/ane_accel-58.h` | (GPL-2.0-only WITH Linux-syscall-note) OR MIT; Copyright 2022 Eileen Yoon | aurora-silicon/linux 84734bd09c79 `include/uapi/drm/ane_accel.h`, unmodified |
| `share/ane-devtools/uapi/ane_accel-main.h` | same as above | aurora-silicon/linux 072cb474d8de `include/uapi/drm/ane_accel.h`, unmodified |

The bundle ships no kernel driver code, no firmware, no Apple software and no
model data. The layouts in `ABI.md` were measured by compiling the headers above.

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
