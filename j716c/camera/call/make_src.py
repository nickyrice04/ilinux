"""Two 30 fps call clips from public conference sequences: people talking, at 720p as recorded and at 1080p scaled up with
the frame-to-frame grain measured on this laptop's camera (1.8 levels). Each frame carries its number as a barcode in the
top left, so decoded frames can be matched. Played forward then backward, so the loop has no scene cut."""
import math, subprocess as sp, sys
from pathlib import Path
H = Path(__file__).resolve().parent; D = H.parent/'dl/clips'; N = 240; B = 16
def bar(a, w, n):
    bits = [1, 0] + [(n >> i) & 1 for i in range(8)] + [bin(n).count('1') & 1, 1]
    row = b''.join(bytes([235 if b else 16])*B for b in bits)
    for y in range(B): a[y*w:y*w+len(row)] = row
def grain(f, w, h):
    """As camstat's noise_time: lower quartile over blocks of the mean frame difference, as a standard deviation."""
    v = []
    for by in range(64, h-32, 96):
        for bx in range(256, w-32, 96):
            s = 0
            for y in range(by, by+32, 2):
                p, q = f[0][y*w+bx:y*w+bx+32], f[1][y*w+bx:y*w+bx+32]; s += sum(abs(i-j) for i, j in zip(p, q))
            v.append(s/512)
    v.sort(); return round(math.sqrt(math.pi)/2*v[len(v)//4], 2)
def make(clip, w, h, noise, out):
    vf = f'select=not(mod(n\\,2)),scale={w}:{h}:flags=lanczos' + (f',noise=c0s={noise}:c0f=t:all_seed=1' if noise else '')
    p = sp.Popen(['ffmpeg', '-v', 'error', '-i', D/clip, '-vf', vf, '-fps_mode', 'passthrough', '-frames:v', str(N),
                  '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], stdout=sp.PIPE); size = w*h*3//2; frames = []
    for n in range(N):
        a = bytearray(p.stdout.read(size)); assert len(a) == size
        bar(a, w, n); frames.append(bytes(a))
    p.wait(); print(out.name, 'grain', grain(frames[100:102], w, h), flush=True)
    with open(out, 'wb') as f:
        f.write(f'YUV4MPEG2 W{w} H{h} F30:1 Ip A1:1 C420\n'.encode())
        for n in [*range(N), *range(N-2, 0, -1)]: f.write(b'FRAME\n'); f.write(frames[n])
for name, clip in (('four', 'FourPeople_1280x720_60.part.y4m'), ('johnny', 'Johnny_1280x720_60.part.y4m')):
    make(clip, 1280, 720, 0, H/f'src/{name}-720.y4m')
    make(clip, 1920, 1080, int(sys.argv[1]), H/f'src/{name}-1080.y4m')
