"""Make the synthetic room: public speech recordings, noise made here, and invented echo paths. Nothing recorded on this machine."""
import json, sys, wave
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly, lfilter, butter
H = Path(__file__).resolve().parent; O = H/'room'; S = H.parent/'dl/speech'; F = 48000; rng = np.random.default_rng(7)
def clip(v, ids):
    out = []
    for i in ids:
        w = wave.open(str(S/f'{v}-{i:02d}.wav')); x = np.frombuffer(w.readframes(w.getnframes()), '<i2')/32768; out.append(resample_poly(x, 3, 1)); out.append(np.zeros(F//5))
    return np.concatenate(out)
def rms(x): return np.sqrt(np.mean(x**2))
def active(x):  # level while talking: loudest 60 % of 20 ms blocks
    b = np.sort(np.mean(x[:len(x)//960*960].reshape(-1, 960)**2, 1))[::-1]; return np.sqrt(b[:int(len(b)*.6)].mean())
def db(v): return 10**(v/20)
# start, end, near talker, far talker, fan noise, key clicks, background talker
PLAN = dict(echo=(0, 14), near=(16, 26), both=(26, 36), fan_talk=(38, 48), fan=(48, 54), keys=(56, 62), other=(64, 72), quiet=(74, 84))
END = 86
def fill(x, src, a, b, lvl):
    n = int((b-a)*F); s = np.resize(src, n).copy(); r = F//50; s[:r] *= np.linspace(0, 1, r); s[-r:] *= np.linspace(1, 0, r); x[int(a*F):int(a*F)+n] += s/active(src)*db(lvl)
def fan(n):
    b, a = butter(1, 500/(F/2)); x = lfilter(b, a, rng.standard_normal(n)); return x/rms(x)
def keys(n):
    x = np.zeros(n); t = 0
    while t < n-F//4:
        k = int(.03*F); e = np.exp(-np.arange(k)/(.004*F)); x[t:t+k] += e*rng.standard_normal(k); t += int(rng.uniform(.12, .22)*F)
    return x/np.abs(x).max()
if __name__ == '__main__':
    # Levels are at the raw array, chosen so speech leaves the real microphone chain near the level seen in the owner's saved check (-32 dBFS).
    SP = float(sys.argv[1]) if len(sys.argv) > 1 else -54.; O.mkdir(exist_ok=True); n = END*F
    me, far, other = clip('slt', range(1, 9)), clip('bdl', range(1, 9)), clip('bdl', (5, 7, 3, 8))
    near = np.zeros(n); fill(near, me, *PLAN['near'], SP); fill(near, me[3*F:], *PLAN['both'], SP); fill(near, me[7*F:], *PLAN['fan_talk'], SP); fill(near, me, *PLAN['quiet'], SP-15)
    bg = np.zeros(n); fill(bg, other, *PLAN['other'], SP-12)
    a, b = int(PLAN['fan_talk'][0]*F), int(PLAN['fan'][1]*F); nz = np.zeros(n); nz[a:b] = fan(b-a)*db(SP-12); a, b = (int(v*F) for v in PLAN['keys']); nz[a:b] += keys(b-a)*db(SP+6)
    raw = np.stack([near+bg+nz+rng.standard_normal(n)*db(-96) for _ in range(3)], 1)
    raw.astype('<f4').tofile(O/'near.f32'); near.astype('<f4').tofile(O/'near-ref.f32')
    f = np.zeros(n); fill(f, far, *PLAN['echo'], -20); fill(f, far[5*F:], *PLAN['both'], -20)
    for name, x in dict(far=f).items():
        w = wave.open(str(O/f'{name}.wav'), 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(F); w.writeframes((x*32767).astype('<i2').tobytes()); w.close()
    # Echo paths, two speakers to three microphones: 30 ms for the speaker chain, a direct sound, and a room tail fading over 0.3 s.
    ir = []
    for sp in range(2):
        for mic in range(3):
            h = np.zeros(int(.35*F)); d = int(.030*F)+20+7*mic+11*sp; h[d] = 1; t = np.arange(len(h)-d-100); h[d+100:] += rng.standard_normal(len(t))*np.exp(-6.9*t/(.3*F))*.03; ir.append(h)
    ir = np.stack(ir, 1); g = float(sys.argv[2]) if len(sys.argv) > 2 else -34.; ir *= db(g)
    w = wave.open(str(O/'echo.wav'), 'wb'); w.setnchannels(6); w.setsampwidth(4); w.setframerate(F); w.writeframes((ir*(2**31-1)).astype('<i4').tobytes()); w.close()
    print(json.dumps(dict(speech_raw_db=SP, echo_gain_db=g, plan=PLAN)))
