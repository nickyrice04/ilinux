"""Parse FFmpeg quality output and compare decoded frames. Pure functions, tested offline."""
import hashlib
import math
import re

SSIM = re.compile(r'\bSSIM Y:([0-9.]+).*?All:([0-9.]+)')
PSNR = re.compile(r'\bPSNR y:([0-9.inf]+).*?average:([0-9.inf]+).*?min:([0-9.inf]+)')


def _num(text):
    return math.inf if text == 'inf' else float(text)


def quality(stderr):
    """{'ssim_all', 'ssim_y', 'psnr_avg', 'psnr_y', 'psnr_min'} from one ssim+psnr filter run."""
    s, p = SSIM.findall(stderr), PSNR.findall(stderr)
    if len(s) != 1 or len(p) != 1:
        raise ValueError(f'expected one SSIM and one PSNR summary, got {len(s)} and {len(p)}')
    return {'ssim_y': float(s[0][0]), 'ssim_all': float(s[0][1]), 'psnr_y': _num(p[0][0]),
            'psnr_avg': _num(p[0][1]), 'psnr_min': _num(p[0][2])}


def quality_filter(pix_fmt=None):
    """Reference is input 0, test is input 1. Optional common pixel format, timestamps rebased."""
    norm = f'format={pix_fmt},setpts=PTS-STARTPTS' if pix_fmt else 'setpts=PTS-STARTPTS'
    return (f'[0:v]{norm},split[a0][a1];[1:v]{norm},split[b0][b1];'
            '[a0][b0]ssim;[a1][b1]psnr')


INTERRUPTS = re.compile(r'^\s*\d+:\s+((?:\d+\s+)+)(.*)$')


def interrupts(text, suffix):
    """Total count over CPUs of the /proc/interrupts lines whose name ends with `.suffix`.

    None when no line matches, so a renamed interrupt can never pass as 'engine was used'."""
    total, hit = 0, False
    for line in text.splitlines():
        m = INTERRUPTS.match(line)
        if m and m.group(2).split() and m.group(2).split()[-1].endswith('.' + suffix):
            total += sum(int(x) for x in m.group(1).split())
            hit = True
    return total if hit else None


def framemd5(text):
    """[(pts, size, md5)] for stream 0 from ffmpeg -f framemd5 output."""
    out = []
    for line in text.splitlines():
        if line.startswith('#') or not line.strip():
            continue
        parts = [x.strip() for x in line.split(',')]
        if len(parts) == 6 and parts[0] == '0':
            out.append((int(parts[2]), int(parts[4]), parts[5]))
    return out


def same_frames(a, b):
    """Bit-exact comparison of two raw frame files of equal frame size. Returns (equal, first_bad)."""
    if len(a) != len(b):
        return False, -1
    return (a == b), (None if a == b else next(i for i, (x, y) in enumerate(zip(a, b)) if x != y))


def raw_frames(blob, frame_bytes):
    if frame_bytes <= 0 or len(blob) % frame_bytes:
        raise ValueError('raw stream is not a whole number of frames')
    return [hashlib.sha256(blob[i:i + frame_bytes]).hexdigest()[:16] for i in range(0, len(blob), frame_bytes)]


def verdict(checks):
    return bool(checks) and all(c['ok'] is True for c in checks)


def check(name, ok, **detail):
    return {'name': name, 'ok': bool(ok), **detail}
