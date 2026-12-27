"""Quality of what Chromium's encoders sent, against the exact source frames (matched by the barcode). First 6 s dropped (start-up)."""
import json, struct, subprocess as sp, sys
from pathlib import Path
H = Path(__file__).resolve().parent; W = H/'work'; N = 240; B = 16; SKIP = 180
def order(n): return n if n < N else 2*(N-1)-n
def read_bar(y, w):
    v = [y[(B//2)*w + i*B + B//2] > 125 for i in range(12)]
    if v[0] != 1 or v[1] != 0 or v[11] != 1: return None
    n = sum(b << i for i, b in enumerate(v[2:10])); return n if n < N and bin(n).count('1') & 1 == v[10] else None
def one(spec):
    codec, clip, kbit = spec.split(':'); raw = (W/(spec.replace(':', '_')+'.frames')).read_bytes(); p = 0; fr = []
    while p < len(raw): t, k, w, h, n = struct.unpack_from('<5I', raw, p); p += 20; fr.append((t, k, w, h, raw[p:p+n])); p += n
    w, h = (int(x[1:]) for x in (H/f'src/{clip}.y4m').open('rb').readline().split()[1:3]); size = w*h*3//2
    if codec == 'H264': enc = W/'x.h264'; enc.write_bytes(b''.join(f[4] for f in fr))
    else:
        cc = {'VP8': b'VP80', 'VP9': b'VP90', 'AV1': b'AV01'}[codec]; enc = W/'x.ivf'
        enc.write_bytes(struct.pack('<4sHH4sHHIIII', b'DKIF', 0, 32, cc, w, h, 30, 1, len(fr), 0) + b''.join(struct.pack('<IQ', len(f[4]), i) + f[4] for i, f in enumerate(fr)))
    d = sp.Popen(['ffmpeg', '-v', 'error', '-i', enc, '-vf', f'scale={w}:{h}', '-fps_mode', 'passthrough', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], stdout=sp.PIPE)
    src = (H/f'src/{clip}.y4m').open('rb'); head = len(src.readline()); hdr = f'YUV4MPEG2 W{w} H{h} F30:1 Ip A1:1 C420\n'.encode()
    a, b = (W/'ref.y4m').open('wb'), (W/'dis.y4m').open('wb'); a.write(hdr); b.write(hdr); i = used = lost = 0
    while len(f := d.stdout.read(size)) == size:
        i += 1
        if i <= SKIP: continue
        n = read_bar(f, w)
        if n is None: lost += 1; continue
        src.seek(head + n*(size+6)+6); a.write(b'FRAME\n'+src.read(size)); b.write(b'FRAME\n'+f); used += 1
    a.close(); b.close(); d.wait()
    sp.run(['vmaf', '-q', '-r', W/'ref.y4m', '-d', W/'dis.y4m', '--threads', '2', '--feature', 'float_ssim', '--feature', 'psnr', '--json', '-o', W/'v.json', '-m', 'path=/usr/share/model/vmaf_v0.6.1.json'], check=True, stdout=sp.DEVNULL)
    v = json.loads((W/'v.json').read_text()); m = v['pooled_metrics']; per = sorted(x['metrics']['vmaf'] for x in v['frames'])
    s = [f for f in fr[SKIP:]]; secs = len(s)/30
    r = dict(case=spec, frames=used, unreadable=lost, sent_kbit=round(sum(len(f[4]) for f in s)*8/secs/1e3), sizes=sorted({(f[2], f[3]) for f in fr if f[2]}), vmaf=round(m['vmaf']['mean'], 1), vmaf_worst_5pct=round(per[len(per)//20], 1), ssim=round(m['float_ssim']['mean'], 4), psnr_y=round(m['psnr_y']['mean'], 2))
    for x in ('ref.y4m', 'dis.y4m', 'v.json', enc.name): (W/x).unlink()
    return r
out = []
for s in sys.argv[2:]: out.append(one(s)); print(json.dumps(out[-1]), flush=True); Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+'\n')
