"""Numbers from one run: levels in each part of the script, for the raw microphone source and for what the app sent or got.
"over speech" compares a sound with the talker's own level in the same recording, so a gain change does not look like suppression."""
import json, sys
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly, fftconvolve
from signals import PLAN, F, active
H = Path(__file__).resolve().parent; L = lambda v: round(20*np.log10(max(v, 1e-9)), 1)
ref = np.fromfile(H/'room/near-ref.f32', '<f4')
def align(x):
    a, b = resample_poly(x, 1, 6), resample_poly(ref, 1, 6); c = fftconvolve(a, b[::-1]); k = int(np.argmax(np.abs(c))) - len(b) + 1; return k*6
def part(x, k, name, skip=.5, first=None):
    a, b = PLAN[name]; b = a+first if first else b-.2; return x[max(0, int(k+(a+skip)*F)):int(k+b*F)]
def talker(x, k, name):
    """Share of a recording that is a filtered copy of the talker (a fitted 64 ms filter at 16 kHz), and the rest."""
    a, b = PLAN[name]; y = resample_poly(x[int(k+(a+.5)*F)-480:int(k+(b-.2)*F)], 1, 3).astype(float); r = resample_poly(ref[int((a+.5)*F)-480:int((b-.2)*F)], 1, 3).astype(float); n = min(len(y), len(r)); y, r = y[:n], r[:n]
    T = 1024; N = 2**int(np.ceil(np.log2(2*n))); R, Y = np.fft.rfft(r, N), np.fft.rfft(np.roll(y, T//4), N); ac = np.fft.irfft(R*R.conj(), N)[:T]; cc = np.fft.irfft(Y*R.conj(), N)[:T]
    from scipy.linalg import solve_toeplitz
    ac[0] *= 1+1e-4; h = solve_toeplitz(ac, cc); s = np.convolve(r, h)[:n]; e = np.roll(y, T//4)-s; q = slice(T, n-T); return L(np.std(s[q])), L(np.std(e[q]))
def table(f):
    x = np.fromfile(f, '<f4'); k = align(x); sp = L(active(part(x, k, 'near'))); o = dict(offset_s=round(k/F, 3), speech_db=sp)
    for n in ('fan', 'keys'): v = part(x, k, n, 1.5); o[n+'_over_speech_db'] = round(L(np.std(v))-sp, 1)
    for n in ('echo', 'other'): o[n+'_over_speech_db'] = round(L(active(part(x, k, n, 6 if n == 'echo' else 2)))-sp, 1)
    if k >= 0: o['echo_first_2s_over_speech_db'] = round(L(active(part(x, k, 'echo', 0, 2)))-sp, 1)
    o['keys_peak_over_speech_db'] = round(L(np.abs(part(x, k, 'keys', 1.5)).max())-sp, 1); o['quiet_talk_over_speech_db'] = round(L(active(part(x, k, 'quiet', 3)))-sp, 1); o['peak_db'] = L(np.abs(x).max())
    for n in ('near', 'both', 'fan_talk'): o[n+'_talker_and_rest_db'] = talker(x, k, n)
    return o
if __name__ == '__main__':
    out = {}
    for d in map(Path, sys.argv[1:]):
        out[d.name] = {f.stem: table(f) for f in sorted(d.glob('*.f32'))}
        for k, v in out[d.name].items(): print(d.name, k, json.dumps(v, default=float))
    p = H/'results/room.json'; old = json.loads(p.read_text()) if p.exists() else {}; old.update(out); p.write_text(json.dumps(old, indent=1, default=float)+'\n')
