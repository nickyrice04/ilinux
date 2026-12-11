# SPDX-License-Identifier: MIT
"""The speaker parity test's signals and cases, shared by both sides (standard library only).

macOS renders them through Apple's own speaker chain (render_apple.py, the voicing study's offline
host); Linux renders them through speakerguardd's voicing plugin with this Mac's parameters, in an
isolated PipeWire with no sound device (ilinux-speaker-parity). compare_parity.py then compares the
six lanes. Both sides generate the signals here, from Python's own seeded generator, so they are
bit-identical without carrying a file across.

The pink noise is the staged speaker test's generator (Kellet filter, RMS-normalised, peaks held to
four times the RMS, 50 ms fades, 16-bit steps), with independent channels so the chain's crosstalk
stage sees a stereo image.
"""
import math
import random
import struct

RATE = 48000
SECONDS = 6.0
SETTLE = 0.5            # seconds both sides leave out at the start (the chains' smoothing settles)
VOLUMES = (0.125, 0.25, 0.5, 0.75, 1.0)   # macOS volume scalars: the desktop's percentage on Linux
LEVELS = (-20.0, -12.0)                   # dBFS RMS of each channel
SEEDS = (11, 12)                          # left, right
LANES = ("LW1", "RW1", "LW2", "RW2", "LT", "RT")   # AID41's unit lanes, in the chain's output order


def law_db(s):
    """macOS's volume law for this Mac's speakers (Config/AID41.plist: -63.5 to 0 dB, sqrt)."""
    return -63.5 + 63.5 * math.sqrt(s)


def pink(seconds, rms_dbfs, seed, rate=RATE):
    count = int(seconds * rate)
    source = random.Random(seed)
    b0 = b1 = b2 = b3 = b4 = b5 = b6 = 0.0
    values = []
    for _ in range(count):
        white = source.uniform(-1.0, 1.0)
        b0 = 0.99886 * b0 + white * 0.0555179
        b1 = 0.99332 * b1 + white * 0.0750759
        b2 = 0.96900 * b2 + white * 0.1538520
        b3 = 0.86650 * b3 + white * 0.3104856
        b4 = 0.55000 * b4 + white * 0.5329522
        b5 = -0.7616 * b5 - white * 0.0168980
        values.append(b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362)
        b6 = white * 0.115926
    rms = math.sqrt(sum(v * v for v in values) / count)
    target = 10 ** (rms_dbfs / 20)
    ceiling = min(1.0, target * 4)
    fade = min(count // 2, int(0.05 * rate))
    out = []
    for i, v in enumerate(values):
        v = max(-ceiling, min(ceiling, v * target / rms))
        if i < fade:
            v *= i / fade
        elif i >= count - fade:
            v *= (count - i - 1) / fade
        out.append(round(v * 32767) / 32768.0)
    return out


def stereo(level):
    """[(left, right), ...] for one level."""
    left, right = (pink(SECONDS, level, seed) for seed in SEEDS)
    return list(zip(left, right))


def case_name(level, volume):
    return f"pink{int(level)}_s{volume:.3f}"


def cases():
    return [(level, volume, case_name(level, volume)) for level in LEVELS for volume in VOLUMES]


def write_f32(path, frames):
    """Interleaved little-endian float32 (the offline host's format)."""
    with open(path, "wb") as handle:
        for frame in frames:
            handle.write(struct.pack("<%df" % len(frame), *frame))


def write_wav(path, frames, channels, rate=RATE):
    data = b"".join(struct.pack("<%df" % channels, *frame) for frame in frames)
    header = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE" + b"fmt " +
              struct.pack("<IHHIIHH", 16, 3, channels, rate, rate * 4 * channels, 4 * channels, 32) +
              b"data" + struct.pack("<I", len(data)))
    with open(path, "wb") as handle:
        handle.write(header + data)


def read_wav(path):
    """([channel samples, ...], rate) of a float32 WAV (pw-cat's format with --format f32)."""
    data = open(path, "rb").read()
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError(f"{path}: not a WAV file")
    i, fmt, body = 12, None, None
    while i + 8 <= len(data):
        chunk, size = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
        if chunk == b"fmt ":
            fmt = struct.unpack("<HHIIHH", data[i + 8:i + 24])
        elif chunk == b"data":
            body = data[i + 8:i + 8 + size]
        i += 8 + size + (size & 1)
    tag, channels, rate, _, _, bits = fmt
    if tag == 0xFFFE:
        tag = 3
    if tag != 3 or bits != 32:
        raise ValueError(f"{path}: not float32 ({tag}, {bits} bits)")
    count = len(body) // (4 * channels)
    flat = struct.unpack("<%df" % (count * channels), body[:count * channels * 4])
    return [list(flat[c::channels]) for c in range(channels)], rate
