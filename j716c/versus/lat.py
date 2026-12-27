"""Do small reads get faster when the kernel is asked for a short wake time? Holds /dev/cpu_dma_latency for each run, nothing else. Root. Idle power with and without."""
import glob, json, os, statistics as st, struct, subprocess as sp, time
from pathlib import Path
P = next(Path(f) for f in glob.glob('/sys/class/hwmon/hwmon*/power*_label') if 'Total System' in Path(f).read_text()); P = Path(str(P).replace('_label', '_input'))
def hold(us):
    if us is None: return None
    fd = os.open('/dev/cpu_dma_latency', os.O_RDWR); os.write(fd, struct.pack('i', us)); return fd
def read(cpu): d = json.loads(sp.run(['taskset', '-c', cpu, './storbench', 'randread', 'scratch.bin', '-b', '4', '-s', '1'], capture_output=True, text=True).stdout.splitlines()[0]); return d['MB_per_s'], d['lat_us_p50']
sp.run(['./storbench', 'seqwrite', 'scratch.bin', '-m', '1024', '-b', '8192'], stdout=sp.DEVNULL)
try:
    for n in range(2):
        for us in (None, 100, 20, 1, 0):
            fd = hold(us); a = read('13'); b = read('0-17'); time.sleep(1.5); w = []
            for _ in range(25): w.append(int(P.read_text()) / 1e6); time.sleep(.1)
            if fd is not None: os.close(fd)
            print(f'limit {us!s:>4} us: cpu 13 {a[0]:5.1f} MB/s {a[1]:5.1f} us | any cpu {b[0]:5.1f} MB/s {b[1]:5.1f} us | resting {st.median(w):.2f} W', flush=True)
finally: os.unlink('scratch.bin')
