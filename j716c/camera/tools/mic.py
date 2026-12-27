"""Records in memory, prints numbers, keeps nothing. Started by ../live-mic.sh; read its header first."""
import json, resource, subprocess as sp, sys, threading, time, wave
from pathlib import Path
import numpy as np
from scipy.linalg import solve_toeplitz
from scipy.signal import fftconvolve, resample_poly, welch
H = Path(__file__).resolve().parent.parent; F = 48000; SECS = 8; REAL = sys.argv[1] == '--go'; SPK = 'sgv2.voicing.j716'
resource.setrlimit(resource.RLIMIT_CORE, (0, 0)); kids = []
db = lambda v: round(20*np.log10(max(float(v), 1e-9)), 1); rms = lambda x: np.sqrt(np.mean((x-x.mean(0))**2, 0))
def active(x): b = np.sort(np.mean(x[:len(x)//960*960].reshape(-1, 960)**2, 1))[::-1]; return np.sqrt(b[:int(len(b)*.6)].mean())
def out(*c): return sp.run(c, capture_output=True, text=True, timeout=5).stdout
def kernel(): return [l for l in out('journalctl', '-k', '-b', '-p', '3', '-o', 'cat', '--no-pager').splitlines()]
def say(t):
    print(t, flush=True)
    if '--notify' in sys.argv and REAL: sp.run(['notify-send', '-t', '7000', 'Microphone check', t], timeout=3)
def voice():
    x = np.concatenate([np.frombuffer(wave.open(str(H/f'dl/speech/bdl-0{i}.wav')).readframes(10**7), '<i2') for i in (1, 2, 4)])/32768; return np.resize(resample_poly(x, 3, 1), SECS*F)*.35
class Take:
    """One recorder writing into a pipe; read into memory until enough has arrived."""
    def __init__(s, node, ch):
        s.ch, s.b = ch, bytearray(); s.p = sp.Popen(['pw-record', '--raw', '--target', node, '--rate', str(F), '--channels', str(ch), '--channel-map', 'AUX0,AUX1,AUX2' if ch == 3 else 'MONO', '--format', 'f32', '-'], stdout=sp.PIPE, stderr=sp.DEVNULL, stdin=sp.DEVNULL); kids.append(s.p); s.t = threading.Thread(target=s.pull, daemon=True); s.t.start()
    def pull(s):
        while len(s.b) < (SECS+3)*F*4*s.ch and (d := s.p.stdout.read1(65536)): s.b += d
    def end(s):
        s.p.terminate(); s.p.wait(3); s.t.join(3); x = np.frombuffer(bytes(s.b), '<f4').reshape(-1, s.ch).astype(float); s.b.clear(); return x[F//2:]
def part(name):
    if not REAL:
        r = np.random.default_rng(3); n = SECS*F; raw = r.standard_normal((n, 3))*1e-5; v = voice()
        if name == 'talk': raw += v[:, None]*.01
        if name == 'speaker': raw += np.roll(v, 2400)[:, None]*.012
        return raw, raw.sum(1)*7
    a, b = Take('sgv2.mic.raw.j716', 3), Take('sgv2.mic.j716', 1); time.sleep(.7); p = None
    if name == 'speaker': p = sp.Popen(['pw-play', '--raw', '--target', SPK, '--rate', str(F), '--channels', '1', '--format', 'f32', '-'], stdin=sp.PIPE, stderr=sp.DEVNULL); kids.append(p); threading.Thread(target=lambda: (p.stdin.write(voice().astype('<f4').tobytes()), p.stdin.close()), daemon=True).start()
    time.sleep(SECS-.8); raw, app = a.end(), b.end()[:, 0]
    if p: p.terminate(); p.wait(3)
    if len(raw) < 5*F or len(app) < 5*F: raise SystemExit(f'STOP: the recorder delivered only {len(raw)/F:.1f} and {len(app)/F:.1f} s')
    return raw, app
def removable(app, v, taps=6400):
    """Fit one fixed 0.4 s filter from what was played to what the microphone source gave; how far below the sound is what is left?"""
    a, v = resample_poly(app, 1, 3), resample_poly(v, 1, 3); n = 2**20; c = np.fft.irfft(np.fft.rfft(a, n)*np.fft.rfft(v, n).conj(), n); k = int(np.argmax(np.abs(c))); k = (k-n if k > n//2 else k)-400
    a, v = a[max(k, 0):], v[max(-k, 0):]; m = min(len(a), len(v)); a, v = a[:m], v[:m]; V = np.fft.rfft(v, n)
    r = np.fft.irfft(V*V.conj(), n)[:taps]; r[0] *= 1+1e-5; h = solve_toeplitz(r, np.fft.irfft(np.fft.rfft(a, n)*V.conj(), n)[:taps]); e = a-fftconvolve(v, h)[:m]; q = slice(taps, m-taps)
    return round(float(20*np.log10(np.std(a[q])/np.std(e[q]))), 1)
def numbers(name, raw, app):
    if not raw.any(0).all(): raise SystemExit('STOP: a microphone delivered only zeros')
    o = dict(raw_rms_db=[db(v) for v in rms(raw)], raw_peak_db=[db(v) for v in np.abs(raw).max(0)], raw_offset=[round(float(v), 6) for v in raw.mean(0)], app_rms_db=db(rms(app)), app_talking_db=db(active(app)), app_peak_db=db(np.abs(app).max()), app_clipped=int((np.abs(app) >= .999).sum()))
    f, p = welch(app, F, nperseg=8192); o['app_band_db'] = {f'{a}-{b}': round(float(10*np.log10(p[(f >= a) & (f < b)].sum()*(f[1]-f[0])+1e-18)), 1) for a, b in ((20, 100), (100, 300), (300, 1000), (1000, 3000), (3000, 8000), (8000, 16000))}
    if name != 'quiet':
        o['mic_vs_first_db_300_3000'] = []; k = lambda c: welch(raw[:, c], F, nperseg=8192); q = lambda c: (lambda f, p: p[(f >= 300) & (f < 3000)].sum())(*k(c)); o['mic_vs_first_db_300_3000'] = [round(float(10*np.log10(q(c)/q(0))), 1) for c in range(3)]
    if name == 'speaker':  # what a perfect linear canceller could remove: the part of the sound at the microphone that follows what was played
        o['echo_removable_db'] = removable(app, voice())
    return o
res = dict(real=REAL, seconds_recorded=0, started=time.strftime('%F %T')); path = H/f"results/mic-{'live' if REAL else 'rehearsal'}-{time.strftime('%H%M%S')}.json"
try:
    parts = ['quiet', 'talk'] + ([] if '--no-speaker' in sys.argv else ['speaker'])
    if REAL:
        before = kernel(); names = {(i.get('info') or {}).get('props', {}).get('node.name') for i in json.loads(out('pw-dump') or '[]')}
        if not {'sgv2.mic.raw.j716', 'sgv2.mic.j716'} <= names: raise SystemExit('STOP: the built-in microphone is not there')
        res['mic_volume'], res['speaker_volume'] = out('wpctl', 'get-volume', '@DEFAULT_AUDIO_SOURCE@').strip(), out('wpctl', 'get-volume', '@DEFAULT_AUDIO_SINK@').strip()
        sink = out('wpctl', 'inspect', '@DEFAULT_AUDIO_SINK@')
        if 'speaker' in parts and (SPK not in sink or 'MUTED' in res['speaker_volume']): parts.remove('speaker'); res['skipped'] = 'speaker: output is muted or not the built-in speakers'
    say(f"The microphone will record for {SECS*len(parts)} seconds, in {len(parts)} parts, starting in 5 seconds. Nothing is kept but numbers.")
    if REAL: time.sleep(5)
    for name in parts:
        say({'quiet': f'RECORDING {SECS} s: please stay quiet.', 'talk': f'RECORDING {SECS} s: please talk as in a call.', 'speaker': f'RECORDING {SECS} s: please stay quiet, a voice will play.'}[name])
        raw, app = part(name); res[name] = numbers(name, raw, app); res['seconds_recorded'] += SECS; raw[:] = 0; app[:] = 0; del raw, app
        if REAL and (new := kernel()[len(before):]): res['kernel'] = new[:5]; raise SystemExit('STOP: new kernel error: '+new[0])
    say('Done. The microphone is closed and the sound is gone.')
    if 'speaker' in res: res['echo_over_talker_db'] = round(res['speaker']['app_talking_db']-res['talk']['app_talking_db'], 1)
    res['talker_over_noise_db'] = round(res['talk']['app_talking_db']-res['quiet']['app_rms_db'], 1)
except SystemExit as e: res['stopped'] = str(e); print(e, file=sys.stderr)
finally:
    for p in kids:
        if p.poll() is None: p.kill()
    path.write_text(json.dumps(res, indent=1)+'\n'); print(json.dumps(res, indent=1)); print('numbers in', path)
sys.exit('stopped' in res)
