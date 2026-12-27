"""What the installed microphone chain does, measured with synthetic signals through the real plugin (offline, no audio device)."""
import json, subprocess as sp, sys
from pathlib import Path
import numpy as np
from scipy import signal as S
H = Path(__file__).resolve().parent; FS = 48000; rng = np.random.default_rng(1); R = {}
db = lambda x: 10*np.log10(np.maximum(x, 1e-30))
def run(x, block=1024):
    p = sp.run([H/'work/micrun', str(block)], input=x.astype('<f4').tobytes(), stdout=sp.PIPE, stderr=sp.PIPE, check=True); return np.frombuffer(p.stdout, '<f4'), json.loads(p.stderr)
def noise(n, dbfs): return rng.normal(0, 10**(dbfs/20), n)
bands = [100, 200, 500, 1000, 2000, 3000, 4000, 6000, 8000, 12000, 16000]
# 1. weights: loud noise on one microphone at a time
W = []
for m in range(3):
    x = np.zeros((FS*20, 3)); x[:, m] = noise(len(x), -45); y, info = run(x); a = x[:, m][FS*2:-1439]; b = y[FS*2+1439:]
    f, Pxy = S.csd(a, b, FS, nperseg=4800); _, Pxx = S.welch(a, FS, nperseg=4800); _, C = S.coherence(a, b, FS, nperseg=4800); W.append(Pxy/Pxx)
W = np.array(W); i = [np.argmin(abs(f-b)) for b in bands]; med = lambda v, k: np.median(v[max(0, k-3):k+4])
ref = np.angle(W[0]); R['delay_frames'] = info['delay_frames']
R['weights'] = [dict(hz=b, gain_db=[round(float(db(med(abs(W[m])**2, k))), 1) for m in range(3)], phase_deg_vs_first=[round(float(np.degrees(np.angle(np.sum(W[m][max(0,k-3):k+4]*np.conj(W[0][max(0,k-3):k+4])))))) for m in range(3)],
    all_three_together_db=round(float(db(abs(W.sum(0)[k])**2)), 1), self_noise_gain_db=round(float(db(abs(W.sum(0)[k])**2/np.sum(abs(W[:, k])**2))), 1)) for b, k in zip(bands, i)]
# 2. same signal on all three, by level: is there a noise gate, a compressor?
R['by_level'] = []
for L in (-110, -100, -95, -90, -85, -80, -75, -70, -60, -50, -40, -35, -30):
    s = noise(FS*8, L); y, _ = run(np.column_stack([s]*3)); ind = np.column_stack([noise(FS*8, L) for _ in range(3)]); z, _ = run(ind)
    r = lambda v: float(db(np.mean(v[FS*4:]**2))); R['by_level'].append(dict(raw_dbfs=L, out_dbfs_same=round(r(y), 1), gain_same=round(r(y)-L, 1), gain_independent=round(r(z)-L, 1), peak=round(float(np.abs(y[FS*4:]).max()), 2)))
# 3. gain over time: 20 s quiet speech-level noise, then 20 s 20 dB louder
s = np.concatenate([noise(FS*20, -70), noise(FS*20, -50)]); y, _ = run(np.column_stack([s]*3)); R['gain_over_time_db'] = [round(float(db(np.mean(y[FS*t:FS*(t+1)]**2)))-(-70 if t < 20 else -50), 1) for t in (2, 5, 10, 19, 21, 25, 30, 38)]
# 4. cost by block size
R['cost'] = [run(np.column_stack([noise(FS*20, -60)]*3), b)[1] for b in (256, 512, 1024, 2048)]
(H/'results/chain.json').write_text(json.dumps(R, indent=1)+'\n')
for r in R['weights']: print(r)
for r in R['by_level']: print(r)
print(R['gain_over_time_db']); [print(c) for c in R['cost']]
